"""Phase de construction : tâche de fond, boucle d'outils, compaction de l'historique."""

import asyncio
import itertools
import json
import logging
import time
from typing import Any

from app import blueprints, config, llm, prompts, review, storage, tools
from app.logging_setup import log

logger = logging.getLogger(__name__)

KEPT_RECENT = 8
MAX_KEPT_INPUT_CHARS = 400
MAX_KEPT_RESULT_CHARS = 2000
MAX_NOTE_CHARS = 200
EMPTY_REPLY = "(réponse vide)"
TRUNCATED_NOTE = (
    "Ta dernière réponse a atteint la limite de tokens : l'appel d'outil en cours est perdu, "
    "rien n'a été écrit pour lui. Réécris ce fichier en morceaux d'environ 200 lignes au plus : "
    "write_file, puis write_file avec append=true."
)
CONTINUE_NOTE = "Continue : utilise les outils pour écrire les fichiers restants, puis appelle finalize."
BUDGET_ERROR = (
    "Budget de tokens de la construction atteint. "
    "Cliquez sur « Reprendre » pour continuer, ou augmentez MAX_BUILD_TOKENS_TOTAL."
)
TURNS_ERROR = "Nombre maximal de tours atteint. Cliquez sur « Reprendre » pour continuer."
COMPACTED_RESULT = "[compacté] résultat long retiré — relis le fichier si besoin."

# Références fortes aux tâches en cours, par session.
tasks: dict[str, asyncio.Task] = {}
# Fichier en cours d'écriture par le modèle, par session (en mémoire seulement, jamais journalisé).
live: dict[str, dict] = {}
_dropped: dict[str, dict[int, str]] = {}  # écritures en direct abandonnées : id -> chemin
_live_ids = itertools.count(1)
MAX_LIVE_CHARS = 4000  # texte envoyé au plus par trame du flux
_semaphore: tuple[asyncio.AbstractEventLoop, asyncio.Semaphore] | None = None


class BuildConflict(Exception):
    """Une construction est déjà en cours sur la session."""


def start(session_id: str, instruction: str | None = None) -> None:
    """Lance la construction en tâche de fond."""
    current = tasks.get(session_id)
    if current and not current.done():
        raise BuildConflict("Une construction est déjà en cours sur cette session.")
    task = asyncio.create_task(_guarded(session_id, instruction))
    tasks[session_id] = task
    task.add_done_callback(lambda done: _forget(session_id, done))


def _forget(session_id: str, task: asyncio.Task) -> None:
    # Une nouvelle tâche a pu remplacer celle-ci avant l'appel du rappel.
    if tasks.get(session_id) is task:
        del tasks[session_id]


async def cancel(session_id: str) -> None:
    """Annule la construction en cours, s'il y en a une, et attend sa fin."""
    task = tasks.get(session_id)
    if task:
        task.cancel()
        # wait() ne relève pas l'annulation de la tâche, mais laisse passer celle de l'appelant.
        await asyncio.wait([task])


def _get_semaphore() -> asyncio.Semaphore:
    """Sémaphore de la boucle d'événements courante, créé à la première utilisation."""
    global _semaphore
    loop = asyncio.get_running_loop()
    if _semaphore is None or _semaphore[0] is not loop:
        _semaphore = (loop, asyncio.Semaphore(config.MAX_CONCURRENT_BUILDS))
    return _semaphore[1]


async def _guarded(session_id: str, instruction: str | None) -> None:
    semaphore = _get_semaphore()
    if semaphore.locked() and (session := storage.load(session_id)):
        limit = config.MAX_CONCURRENT_BUILDS
        storage.add_event(session, "build", f"En file d'attente (constructions simultanées : {limit})")
        storage.save(session)
    try:
        async with semaphore:
            await run_build(session_id, instruction)
    finally:
        live.pop(session_id, None)
        _dropped.pop(session_id, None)


def launch_message(session: dict) -> str:
    """Premier message de la construction : brief et consigne."""
    brief = json.dumps(session["brief"], ensure_ascii=False, indent=2)
    lines = [
        "# Brief validé",
        "",
        "```json",
        brief,
        "```",
        "",
        f"Niveau : **{session['level']}**. Le fichier {tools.SERVER_MANAGED} est déjà écrit.",
    ]
    existing = [f for f in session["files"] if f["path"] != tools.SERVER_MANAGED]
    if existing:
        lines += [
            "Un dossier existe déjà pour une version précédente du brief. Fichiers présents :",
            *[f"{f['path']}  {f['bytes']}" for f in existing],
            "Relis ce qui est nécessaire avec read_file, mets à jour tous les fichiers touchés "
            "par le nouveau brief, supprime ceux devenus inutiles, puis appelle finalize.",
        ]
    else:
        lines.append(
            "Construis maintenant le dossier complet en suivant le plan du niveau, puis appelle finalize."
        )
    return "\n".join(lines)


def end_message(summary: dict) -> str:
    parts = ["**Dossier prêt.**", str(summary.get("resume") or "")]
    todo = summary.get("a_completer_par_le_client") or []
    if todo:
        parts.append("\n".join(["**À compléter par vous :**", *[f"- {item}" for item in todo]]))
    commands = summary.get("commandes_deploiement") or []
    if commands:
        parts.append("\n".join(["**Pour déployer :**", "```bash", *map(str, commands), "```"]))
    return "\n\n".join(parts)


def _touch(session: dict, **changes: Any) -> None:
    """Met à jour l'indicateur de progression (sans contenu de message ni secret)."""
    progress = session.get("build_progress") or {}
    progress.update(changes, last_activity_at=time.time())
    session["build_progress"] = progress


def init_progress(session: dict) -> None:
    """Remet la progression à zéro dès le passage en `building` (même en file d'attente)."""
    now = time.time()
    session["build_progress"] = {"turn": 0, "last_file": None, "started_at": now, "last_activity_at": now}


def progress_view(session: dict) -> dict | None:
    """Progression publique de la construction ; None tant qu'aucune n'a démarré."""
    progress = session.get("build_progress")
    if not progress:
        return None
    level = session.get("level")
    expected = blueprints.expected_files(level) if level else 0
    state = {"building": "running", "done": "ready", "error": "error"}.get(session["phase"], "idle")
    now = time.time()
    return {
        **progress,
        "state": state,
        "elapsed_seconds": int(now - progress["started_at"]),
        "idle_seconds": int(now - progress["last_activity_at"]),
        "max_turns": config.MAX_BUILD_TURNS,
        "files_written": len(session["files"]),
        "files_expected": expected,
    }


def _compact_block(block: dict) -> bool:
    if block["type"] == "tool_use" and block["name"] == "write_file":
        content = block["input"].get("content")
        if isinstance(content, str) and len(content) > MAX_KEPT_INPUT_CHARS:
            path = block["input"].get("path")
            block["input"]["content"] = (
                f"[compacté] {len(content)} caractères écrits dans {path} — utilise read_file pour relire."
            )
            return True
    if block["type"] == "tool_result" and len(block["content"]) > MAX_KEPT_RESULT_CHARS:
        block["content"] = COMPACTED_RESULT
        return True
    return False


def compact(messages: list[dict]) -> bool:
    """Allège les anciens messages (sauf le premier et les 8 derniers) ; vrai si modifiés."""
    if len(json.dumps(messages)) <= config.COMPACT_CHARS:
        return False
    changed = [_compact_block(block) for m in messages[1:-KEPT_RECENT] for block in m["content"]]
    return any(changed)


def _prepare(session: dict, instruction: str | None) -> None:
    """Met la session en construction et complète l'historique."""
    session.update(phase="building", error=None, build_tokens=0)
    init_progress(session)
    session["build_count"] += 1
    session["prompt_versions"]["build"] = prompts.version("build-system")
    messages = session["build_messages"]
    if not messages:
        first = {"type": "text", "text": launch_message(session)}
        messages.append({"role": "user", "content": [first]})
    if messages[-1]["role"] == "assistant":
        messages.pop()  # reprise après une coupure au milieu d'un tour
    if instruction:
        request = (
            f"Demande de modification du client : {instruction}\n"
            "Mets à jour les fichiers concernés (docs, code et configuration doivent rester "
            "cohérents), ajoute une entrée dans CHANGELOG.md s'il existe, puis rappelle finalize."
        )
        block = {"type": "text", "text": request}
        if messages and messages[-1]["role"] == "user":
            messages[-1]["content"].append(block)
        else:
            messages.append({"role": "user", "content": [block]})
        session["chat_log"].append({"role": "user", "text": instruction})
        storage.add_event(session, "build", "Modification demandée")
    storage.save(session)


def _compact_history(session: dict) -> None:
    before = len(json.dumps(session["build_messages"]))
    if compact(session["build_messages"]):
        after = len(json.dumps(session["build_messages"]))
        log(logger, "build.compacted", session_id=session["id"], before=before, after=after)


def _track_writing(session_id: str, step: str, tool: str, partial: dict) -> None:
    """Suit l'appel `write_file` en cours d'écriture, pour l'atelier du front."""
    if tool != "write_file":
        return
    if step == "start":
        live[session_id] = {"id": next(_live_ids), "path": None, "text": "", "append": False, "done": False}
        return
    entry = live.get(session_id)
    if entry is None:
        return
    if step == "stop":
        entry["done"] = True
        return
    path, content = partial.get("path"), partial.get("content")
    if isinstance(path, str):
        entry["path"] = path
    if isinstance(content, str):
        entry["text"] = content
    entry["append"] = partial.get("append") is True


def live_frame(session_id: str, sent: dict) -> dict | None:
    """Trame `writing` : le texte écrit depuis la dernière trame de cette connexion, ou None.

    `sent` est l'état propre à une connexion : une nouvelle connexion repart du début du fichier.
    """
    dropped = _dropped.get(session_id, {})
    if sent.get("id") in dropped and not sent.get("dropped"):
        sent["dropped"] = True  # l'atelier doit oublier ce texte : le fichier n'a pas été écrit
        return {"type": "writing", "id": sent["id"], "path": dropped[sent["id"]], "dropped": True}
    entry = live.get(session_id)
    if not entry or not entry["path"] or entry["id"] in dropped:
        return None
    if sent.get("id") != entry["id"]:
        sent.update(id=entry["id"], offset=0, done=False, dropped=False)
    text, start = entry["text"], sent["offset"]
    if start > len(text):
        start = 0  # entrée réécrite : on renvoie tout
    chunk = text[start : start + MAX_LIVE_CHARS]
    done = entry["done"] and start + len(chunk) >= len(text)
    if not chunk and done == sent["done"]:
        return None
    sent.update(offset=start + len(chunk), done=done)
    return {
        "type": "writing",
        "id": entry["id"],
        "path": entry["path"],
        "start": start,
        "text": chunk,
        "append": entry["append"],
        "done": done,
    }


async def _call_model(session: dict, turn: int) -> Any:
    started = time.monotonic()
    system = prompts.load("build-system") + "\n\n" + blueprints.render(session["level"])
    sid = session["id"]
    final = await llm.stream_message(
        model=config.MODEL_BUILD,
        max_tokens=config.BUILD_MAX_TOKENS,
        system=llm.system_block(system),
        messages=llm.with_cache(session["build_messages"]),
        tools=prompts.tools("build"),
        on_tool_input=lambda step, tool, partial: _track_writing(sid, step, tool, partial),
    )
    usage = final.usage
    llm.add_usage(session, usage)
    session["build_tokens"] += sum(
        getattr(usage, key, None) or 0
        for key in ("input_tokens", "cache_creation_input_tokens", "output_tokens")
    )
    log(
        logger,
        "build.turn",
        session_id=session["id"],
        turn=turn,
        tokens_in=usage.input_tokens,
        tokens_out=usage.output_tokens,
        cache_read=getattr(usage, "cache_read_input_tokens", None) or 0,
        duration_ms=int((time.monotonic() - started) * 1000),
        stop_reason=final.stop_reason,
    )
    return final


def _drop_live_write(session_id: str, live_before: int | None) -> None:
    """L'écriture en direct de cette réponse a été perdue : l'atelier doit l'oublier."""
    entry = live.get(session_id)
    if entry and entry["path"] and entry["id"] != live_before:
        _dropped.setdefault(session_id, {})[entry["id"]] = entry["path"]


def _store_reply(session: dict, final: Any, live_before: int | None = None) -> tuple[list[dict], str | None]:
    """Ajoute la réponse à l'historique ; renvoie (appels d'outils, note de troncature).

    Coupée par la limite de tokens, une réponse perd son dernier appel d'outil, ou tous ses
    appels quand le SDK n'en rend aucun : le modèle est prévenu, pas seulement relancé.
    """
    content, note = llm.to_dicts(final.content), None
    if final.stop_reason == "max_tokens":
        lost = None
        if content and content[-1]["type"] == "tool_use":
            lost = content.pop()["name"]
        elif not any(b["type"] == "tool_use" for b in content):
            lost = "write_file"  # appel perdu en entier : le seul qui ait pu écrire en direct
        if lost:
            note = TRUNCATED_NOTE
        if lost == "write_file":
            _drop_live_write(session["id"], live_before)
    content = content or [{"type": "text", "text": EMPTY_REPLY}]
    session["build_messages"].append({"role": "assistant", "content": content})
    for block in content:
        if block["type"] == "text" and block["text"].strip() and block["text"] != EMPTY_REPLY:
            storage.add_event(session, "note", " ".join(block["text"].split())[:MAX_NOTE_CHARS])
    return [b for b in content if b["type"] == "tool_use"], note


def _run_tools(session: dict, tool_uses: list[dict]) -> tuple[list[dict], dict | None]:
    """Un tool_result par tool_use, dans l'ordre ; renvoie aussi le finalize accepté."""
    results, summary = [], None
    for use in tool_uses:
        output, is_error, finished = tools.execute(session, use["name"], use["input"])
        results.append(
            {"type": "tool_result", "tool_use_id": use["id"], "content": output, "is_error": is_error}
        )
        if finished:
            summary = use["input"]
        path = use["input"].get("path")
        if use["name"] == "write_file" and not is_error and isinstance(path, str):
            _touch(session, last_file=path)
        size = next((f["bytes"] for f in session["files"] if f["path"] == path), None)
        log(
            logger,
            "build.tool",
            level=logging.DEBUG,
            session_id=session["id"],
            tool=use["name"],
            path=path,
            bytes=size,
            is_error=is_error,
        )
    return results, summary


async def _turn(session: dict, turn: int) -> dict | None:
    """Un tour de modèle ; renvoie le résumé quand le dossier est validé."""
    _compact_history(session)
    _touch(session, turn=turn)
    live_before = live.get(session["id"], {}).get("id")
    tool_uses, note = _store_reply(session, await _call_model(session, turn), live_before)
    results, summary = _run_tools(session, tool_uses)
    if not tool_uses:
        results = [{"type": "text", "text": note or CONTINUE_NOTE}]
    elif note:
        results.append({"type": "text", "text": note})
    session["build_messages"].append({"role": "user", "content": results})
    _touch(session)
    storage.save(session)
    return summary


def _fail(session: dict, message: str, error: str, exc_info: bool = False) -> None:
    session["phase"] = "error"
    session["error"] = message
    storage.add_event(session, "error", message)
    log(
        logger,
        "build.error",
        level=logging.ERROR,
        exc_info=exc_info,
        session_id=session["id"],
        error=error,
    )
    storage.save(session)


def _finish(session: dict, summary: dict, turns: int, started: float) -> None:
    session["phase"] = "done"
    session["summary"] = summary
    session["chat_log"].append({"role": "assistant", "text": end_message(summary)})
    storage.add_event(session, "done", "Dossier validé")
    log(
        logger,
        "build.done",
        session_id=session["id"],
        files=len(session["files"]),
        turns=turns,
        tokens=session["build_tokens"],
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    storage.save(session)


async def _review_round(session: dict, rounds: list[list[dict] | None]) -> bool:
    """Revue adverse après un finalize accepté ; vrai si l'agent doit corriger avant de finaliser."""
    _touch(session, review=review.REVIEW_LABEL)
    storage.add_event(session, "build", review.REVIEW_LABEL)
    storage.save(session)
    try:
        findings = await review.review(session)
    finally:
        _touch(session, review=None)
    rounds.append(findings)
    blockers = review.blocking(findings or [])
    # La revue elle-même a pu épuiser le budget : plus de correction possible, on livre en le disant.
    broke = bool(blockers) and session["build_tokens"] > config.MAX_BUILD_TOKENS_TOTAL
    todo = bool(blockers) and not broke and len(rounds) <= review.max_corrections(session["level"])
    note = review.NOT_FIXED if broke else ""
    review.write_report(session, rounds, remaining=bool(blockers) and not todo, note=note)
    if findings is None:
        storage.add_event(session, "note", review.NOT_CONCLUDED)
    if note:
        storage.add_event(session, "note", note)
    if todo:
        # Le dernier message est le `user` des tool_result : le texte vient après, sans 2e message user.
        session["build_messages"][-1]["content"].append({"type": "text", "text": review.feedback(findings)})
        storage.add_event(session, "note", f"Relecture critique : {len(blockers)} point(s) bloquant(s)")
    elif blockers and not broke:
        text = f"Livré avec {len(blockers)} point(s) bloquant(s) à traiter : voir {review.REPORT_PATH}"
        storage.add_event(session, "note", text)
    storage.save(session)
    return todo


def _skip_review(session: dict, rounds: list[list[dict] | None]) -> None:
    """Budget épuisé : le dossier est livré, le rapport et les événements disent ce qui n'est pas relu."""
    note = review.FIX_NOT_REREAD if rounds else review.NO_BUDGET
    review.write_report(session, rounds, note=note)
    storage.add_event(session, "note", note)


def _deliver_unfinished(session: dict, pending: dict | None, rounds: list[list[dict] | None]) -> bool:
    """Corrections de la revue interrompues (budget ou tours) : livre si le dossier reste valide."""
    if pending is None or blueprints.validate(storage.out_dir(session["id"]), session["level"]):
        return False
    review.write_report(session, rounds, remaining=True, note=review.FIX_UNFINISHED)
    storage.add_event(session, "note", review.FIX_UNFINISHED)
    return True


async def _loop(session: dict) -> None:
    started = time.monotonic()
    rounds: list[list[dict] | None] = []
    pending: dict | None = None  # résumé du dernier finalize accepté, en attente de corrections
    for turn in range(1, config.MAX_BUILD_TURNS + 1):
        summary = await _turn(session, turn)
        if summary is not None and review.enabled():
            if session["build_tokens"] > config.MAX_BUILD_TOKENS_TOTAL:
                _skip_review(session, rounds)
            elif await _review_round(session, rounds):
                pending, summary = summary, None
        if summary is not None:
            _finish(session, summary, turn, started)
            return
        if session["build_tokens"] > config.MAX_BUILD_TOKENS_TOTAL:
            if _deliver_unfinished(session, pending, rounds):
                _finish(session, pending, turn, started)
            else:
                _fail(session, BUDGET_ERROR, "token_budget")
            return
    if _deliver_unfinished(session, pending, rounds):
        _finish(session, pending, config.MAX_BUILD_TURNS, started)
    else:
        _fail(session, TURNS_ERROR, "max_turns")


async def run_build(session_id: str, instruction: str | None = None) -> None:
    """Construit (ou modifie) le dossier ; une annulation ne sauvegarde rien."""
    session = storage.load(session_id)
    if session is None:
        return
    try:
        _prepare(session, instruction)
        await _loop(session)
    except Exception as exc:
        _fail(
            session, llm.user_message(exc, "MODEL_BUILD et MODEL_REVIEW"), type(exc).__name__, exc_info=True
        )
