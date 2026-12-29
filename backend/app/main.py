"""API REST et SSE de l'Agent FDE (un seul worker : verrous et tâches en mémoire)."""

import asyncio
import hmac
import io
import json
import logging
import time
import zipfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import __version__, build, config, discovery, llm, storage, tools
from app.logging_setup import log, setup_logging

logger = logging.getLogger(__name__)

PING_SECONDS = 15.0
BUILD_EVENTS_SECONDS = 2.0
LIVE_SECONDS = 0.15  # cadence des trames `writing` de l'atelier
PURGE_INTERVAL_SECONDS = 86_400
MAX_MESSAGE_CHARS = 20_000
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 60.0
MANIFEST_NAME = "FDE-MANIFEST.json"

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


class LoginIn(BaseModel):
    password: str


class MessageIn(BaseModel):
    text: str


# --- Démarrage et arrêt ---


def demo_mode() -> bool:
    """Le mode démo est ignoré dès qu'un mot de passe est défini."""
    return config.FDE_FAKE_LLM == "1" and not config.ACCESS_PASSWORD


async def _check_models(app: FastAPI) -> None:
    ok = await llm.check_models()
    app.state.models_ok = ok
    log(
        logger,
        "app.models_check",
        level=logging.INFO if ok else logging.ERROR,
        model=[config.MODEL_DISCOVERY, config.MODEL_BUILD, config.MODEL_REVIEW],
        result=ok,
    )


def _setup_models(app: FastAPI) -> asyncio.Task | None:
    """Installe le faux client ou lance la vérification des modèles en tâche de fond."""
    app.state.models_ok = None
    if demo_mode():
        from app import fake_llm

        llm.set_client(fake_llm.DemoClient())
        return None
    if config.FDE_FAKE_LLM == "1":
        log(logger, "app.demo_ignored", level=logging.WARNING)
    if config.ANTHROPIC_API_KEY in ("", "CHANGE_ME"):
        log(logger, "app.api_key_missing", level=logging.ERROR)
        app.state.models_ok = False
        return None
    return asyncio.create_task(_check_models(app))


async def _purge_loop() -> None:
    while True:
        if config.RETENTION_DAYS > 0:
            try:
                count = storage.purge_older_than(config.RETENTION_DAYS)
                log(logger, "purge.done", count=count)
            except OSError as exc:
                log(logger, "purge.error", level=logging.ERROR, error=type(exc).__name__)
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)


async def _stop(tasks: list[asyncio.Task]) -> None:
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    log(
        logger,
        "app.start",
        version=__version__,
        models=[config.MODEL_DISCOVERY, config.MODEL_BUILD, config.MODEL_REVIEW],
        auth_enabled=bool(config.ACCESS_PASSWORD),
        demo_mode=demo_mode(),
        retention_days=config.RETENTION_DAYS,
    )
    (Path(config.DATA_DIR) / "sessions").mkdir(parents=True, exist_ok=True)
    storage.recover_interrupted()
    check = _setup_models(app)
    if not config.ACCESS_PASSWORD:
        log(logger, "app.no_password", level=logging.WARNING)
    background = [t for t in (check, asyncio.create_task(_purge_loop())) if t]
    try:
        yield
    finally:
        await _stop(background + list(app.state.turns.values()))
        for session_id in list(build.tasks):
            await build.cancel(session_id)


# --- Authentification ---


def _same_secret(given: str) -> bool:
    return hmac.compare_digest(given.encode("utf-8"), config.ACCESS_PASSWORD.encode("utf-8"))


TOO_MANY_FAILURES = "Trop de tentatives de connexion. Réessayez dans une minute."


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _recent_failures(request: Request, ip: str) -> list[float]:
    """Échecs de cette adresse dans la fenêtre ; une adresse sans échec récent est oubliée."""
    failures: dict[str, list[float]] = request.app.state.login_failures
    now = time.monotonic()
    recent = [t for t in failures.get(ip, []) if now - t < LOGIN_WINDOW_SECONDS]
    if recent:
        failures[ip] = recent
    else:
        failures.pop(ip, None)
    return recent


def _check_not_blocked(request: Request, ip: str) -> None:
    if len(_recent_failures(request, ip)) >= LOGIN_MAX_FAILURES:
        raise HTTPException(429, TOO_MANY_FAILURES)


def _record_failure(request: Request, ip: str, route: str) -> None:
    request.app.state.login_failures.setdefault(ip, []).append(time.monotonic())
    log(logger, "auth.failed", level=logging.WARNING, ip=ip, route=route)


def require_auth(request: Request) -> None:
    """Mot de passe de chaque requête privée, sous la même limite que `/api/login`.

    Un mot de passe faux compte comme une tentative : sans cela, l'en-tête
    X-Access-Token permettrait d'essayer des mots de passe sans limite (menace M1).
    Un en-tête absent ne compte pas : le navigateur appelle avant la connexion.
    """
    if not config.ACCESS_PASSWORD:
        return
    ip = _client_ip(request)
    _check_not_blocked(request, ip)
    given = request.headers.get("X-Access-Token", "")
    if not _same_secret(given):
        if given:
            _record_failure(request, ip, request.url.path)
        raise HTTPException(401, "Mot de passe requis ou incorrect.")


public = APIRouter(prefix="/api")
private = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


def _models() -> dict:
    return {
        "discovery": config.MODEL_DISCOVERY,
        "build": config.MODEL_BUILD,
        "review": config.MODEL_REVIEW,
    }


@public.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": __version__}


@public.get("/config")
async def get_config(request: Request) -> dict:
    return {
        "version": __version__,
        "auth_required": bool(config.ACCESS_PASSWORD),
        "models": _models(),
        "models_ok": request.app.state.models_ok,
        "retention_days": config.RETENTION_DAYS,
        "demo_mode": demo_mode(),
    }


@public.post("/login")
async def login(body: LoginIn, request: Request) -> dict:
    ip = _client_ip(request)
    _check_not_blocked(request, ip)
    if config.ACCESS_PASSWORD and not _same_secret(body.password):
        _record_failure(request, ip, "/api/login")
        raise HTTPException(401, "Mot de passe requis ou incorrect.")
    return {"ok": True}


# --- Sessions ---


def view(session: dict) -> dict:
    """Vue publique : jamais `messages`, `build_messages` ni `brief`."""
    keys = ("id", "title", "phase", "level", "level_reason", "files", "events", "summary", "usage")
    return {
        **{key: session[key] for key in keys},
        "chat": session["chat_log"],
        "ask": session.get("pending_ask"),
        "progress": build.progress_view(session),
        "cost_usd": llm.cost_usd(session["usage"]),
        "error": session["error"],
        "updated_at": session["updated_at"],
    }


def _load(session_id: str) -> dict:
    session = storage.load(session_id)
    if session is None:
        raise HTTPException(404, "Session introuvable.")
    return session


@private.get("/sessions")
async def list_sessions() -> list[dict]:
    keys = ("id", "title", "phase", "level", "updated_at")
    return [{key: s[key] for key in keys} for s in storage.list_sessions()]


@private.post("/sessions", status_code=201)
async def create_session() -> dict:
    session = storage.new_session()
    storage.save(session)
    log(logger, "session.created", session_id=session["id"])
    return view(session)


@private.get("/sessions/{session_id}")
async def get_session(session_id: str) -> dict:
    return view(_load(session_id))


@private.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: str, request: Request) -> None:
    # Le tour d'abord : il peut lancer une construction.
    turn = request.app.state.turns.get(session_id)
    if turn:
        await _stop([turn])
    await build.cancel(session_id)
    if not storage.delete(session_id):
        raise HTTPException(404, "Session introuvable.")
    request.app.state.locks.pop(session_id, None)
    log(logger, "session.deleted", session_id=session_id)


# --- Messages et construction ---


def _start_build(session: dict, instruction: str | None = None) -> None:
    """Lance la construction ; la session est `building` même en file d'attente."""
    try:
        build.start(session["id"], instruction)
    except build.BuildConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    # Aucun `await` depuis start() : la tâche relira la session après cette écriture.
    session.update(phase="building", error=None)
    build.init_progress(session)
    storage.save(session)


async def _start_turn(app: FastAPI, session: dict, text: str, lock: asyncio.Lock) -> asyncio.Queue:
    """Lance le tour en tâche indépendante de la connexion ; renvoie sa file d'événements."""
    queue: asyncio.Queue = asyncio.Queue()
    session_id = session["id"]
    await lock.acquire()

    def finished(_: asyncio.Task) -> None:
        lock.release()
        app.state.turns.pop(session_id, None)
        queue.put_nowait(None)  # débloque le flux si le tour a été annulé

    task = asyncio.create_task(discovery.discovery_turn(session, text, queue.put_nowait))
    app.state.turns[session_id] = task
    task.add_done_callback(finished)
    return queue


async def _sse(queue: asyncio.Queue, ping_seconds: float) -> AsyncIterator[str]:
    while True:
        try:
            event = await asyncio.wait_for(queue.get(), ping_seconds)
        except TimeoutError:
            yield ": ping\n\n"
            continue
        if event is None:
            return
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        if event["type"] == "done":
            return


@private.post("/sessions/{session_id}/messages")
async def post_message(session_id: str, body: MessageIn, request: Request) -> Response:
    text = body.text.strip()
    if not 1 <= len(text) <= MAX_MESSAGE_CHARS:
        raise HTTPException(400, "Le message doit contenir de 1 à 20 000 caractères.")
    session = _load(session_id)
    state = request.app.state
    lock = state.locks.setdefault(session_id, asyncio.Lock())
    if lock.locked():
        raise HTTPException(409, "Un message est déjà en cours de traitement.")
    if session["phase"] == "done":
        _start_build(session, text)
        return JSONResponse(view(session), status_code=202)
    if session["phase"] != "discovery":
        raise HTTPException(409, "Impossible d'envoyer un message dans la phase actuelle.")
    queue = await _start_turn(request.app, session, text, lock)
    return StreamingResponse(
        _sse(queue, state.ping_seconds), media_type="text/event-stream", headers=SSE_HEADERS
    )


def _frame(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


async def _progress_sse(session_id: str, interval: float) -> AsyncIterator[str]:
    """Flux de la construction jusqu'à sa fin.

    Trames `progress` (état public, toutes les `interval` secondes) et `writing` (texte du
    fichier que le modèle est en train d'écrire, pour l'atelier ; jamais journalisé).
    """
    sent: dict = {}
    tick = min(LIVE_SECONDS, interval)
    next_progress = 0.0
    while True:
        if time.monotonic() >= next_progress:
            session = storage.load(session_id)
            if session is None:
                return
            progress = build.progress_view(session)
            if progress:
                yield _frame({"type": "progress", "phase": session["phase"], **progress})
            else:
                yield ": ping\n\n"
            if session["phase"] != "building":
                return
            next_progress = time.monotonic() + interval
        while frame := build.live_frame(session_id, sent):
            yield _frame(frame)
        await asyncio.sleep(tick)


@private.get("/sessions/{session_id}/build/events")
async def build_events(session_id: str, request: Request) -> Response:
    _load(session_id)
    interval = min(BUILD_EVENTS_SECONDS, request.app.state.ping_seconds)
    return StreamingResponse(
        _progress_sse(session_id, interval), media_type="text/event-stream", headers=SSE_HEADERS
    )


@private.post("/sessions/{session_id}/resume", status_code=202)
async def resume(session_id: str) -> dict:
    session = _load(session_id)
    if session["phase"] != "error" or not session["brief"]:
        raise HTTPException(409, "Aucune construction à reprendre.")
    _start_build(session)
    return view(session)


@private.post("/sessions/{session_id}/reopen")
async def reopen(session_id: str) -> dict:
    session = _load(session_id)
    if session["phase"] not in ("done", "error"):
        raise HTTPException(409, "L'entretien ne peut pas être rouvert dans la phase actuelle.")
    await discovery.reopen(session)
    return view(session)


# --- Fichiers ---


@private.get("/sessions/{session_id}/files")
async def get_file(session_id: str, path: str = "") -> PlainTextResponse:
    output_dir = storage.out_dir(_load(session_id)["id"])
    try:
        target = output_dir / tools.safe_rel_path(path, output_dir)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not target.is_file():
        raise HTTPException(404, "Fichier introuvable.")
    return PlainTextResponse(target.read_bytes().decode("utf-8", errors="replace"))


def _manifest(session: dict, file_count: int) -> dict:
    return {
        "generator": "Agent FDE",
        "generator_version": __version__,
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project_name": session["brief"]["project_name"],
        "level": session["level"],
        "models": _models(),
        "prompt_versions": session["prompt_versions"],
        "build_count": session["build_count"],
        "file_count": file_count,
        "usage": session["usage"],
    }


def _zip(session: dict) -> bytes:
    """Zip en mémoire : `<project_name>/…` et le manifeste généré à la volée."""
    root = session["brief"]["project_name"]
    output_dir = storage.out_dir(session["id"])
    files = [
        (rel, path)
        for path in sorted(output_dir.rglob("*"))
        if path.is_file()
        and path.resolve().is_relative_to(output_dir.resolve())
        and not path.is_symlink()
        and (rel := path.relative_to(output_dir).as_posix()) != MANIFEST_NAME
    ]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel, path in files:
            archive.writestr(f"{root}/{rel}", path.read_bytes())
        manifest = json.dumps(_manifest(session, len(files)), ensure_ascii=False, indent=2)
        archive.writestr(f"{root}/{MANIFEST_NAME}", manifest)
    return buffer.getvalue()


@private.get("/sessions/{session_id}/download")
async def download(session_id: str) -> Response:
    session = _load(session_id)
    if session["phase"] != "done":
        raise HTTPException(409, "Le dossier n'est pas encore prêt.")
    data = _zip(session)
    log(logger, "download", session_id=session_id, bytes=len(data))
    name = discovery.normalize_project_name(session["brief"]["project_name"])
    headers = {"Content-Disposition": f'attachment; filename="{name}.zip"'}
    return Response(data, media_type="application/zip", headers=headers)


# --- Application ---


class NoCacheStaticFiles(StaticFiles):
    """Le front n'a pas de noms de fichiers versionnés."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


async def _invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Requête invalide."}, status_code=400)


async def _internal_error(request: Request, exc: Exception) -> JSONResponse:
    log(
        logger,
        "api.error",
        level=logging.ERROR,
        exc_info=True,
        path=request.url.path,
        error=type(exc).__name__,
    )
    return JSONResponse({"detail": "Erreur interne"}, status_code=500)


def create_app(ping_seconds: float = PING_SECONDS) -> FastAPI:
    app = FastAPI(
        title="Agent FDE",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.ping_seconds = ping_seconds
    app.state.models_ok = None
    app.state.login_failures = {}
    app.state.locks = {}
    app.state.turns = {}
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(Exception, _internal_error)
    app.include_router(public)
    app.include_router(private)
    # En dernier : les routes /api restent prioritaires.
    if Path(config.FRONTEND_DIR).is_dir():
        app.mount("/", NoCacheStaticFiles(directory=config.FRONTEND_DIR, html=True))
    return app


app = create_app()
