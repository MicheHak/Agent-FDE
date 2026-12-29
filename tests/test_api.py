import asyncio
import io
import json
import logging
import time
import zipfile

import pytest
from api_helpers import BRIEF, api, build_script, interview_script, new_id, script, send, wait_build

from app import build, config, llm, storage
from app.fake_llm import DemoClient, FakeClient
from app.main import create_app

PRICES = ("INPUT", "OUTPUT", "CACHE_READ", "CACHE_WRITE")


@pytest.fixture(autouse=True)
def defaults(monkeypatch):
    for name, value in {"ACCESS_PASSWORD": "", "FDE_FAKE_LLM": "", "ANTHROPIC_API_KEY": ""}.items():
        monkeypatch.setattr(config, name, value)


@pytest.fixture
def root_logging():
    """Le lifespan remplace les gestionnaires de logs : on les restaure."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def saved(**fields) -> dict:
    session = storage.new_session()
    session.update(fields)
    storage.save(session)
    return session


async def test_auth(monkeypatch):
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "sésame")
    async with api() as client:
        assert (await client.get("/api/sessions")).status_code == 401
        assert (await client.post("/api/sessions", headers={"X-Access-Token": "faux"})).status_code == 401
        assert (await client.get("/api/health")).json() == {"status": "ok", "version": "1.1.0"}
        assert (await client.get("/api/config")).json()["auth_required"] is True
        assert (await client.post("/api/login", json={"password": "sésame"})).json() == {"ok": True}
        # Le navigateur envoie les en-têtes en latin-1.
        token = {"X-Access-Token": "sésame".encode("latin-1")}
        assert (await client.get("/api/sessions", headers=token)).status_code == 200


async def test_login_rate_limit(monkeypatch):
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "secret")
    async with api() as client:
        codes = [(await client.post("/api/login", json={"password": "x"})).status_code for _ in range(6)]
        assert codes == [401] * 5 + [429]
        assert (await client.post("/api/login", json={"password": "secret"})).status_code == 429
        later = time.monotonic() + 61
        monkeypatch.setattr(time, "monotonic", lambda: later)
        assert (await client.post("/api/login", json={"password": "secret"})).status_code == 200


async def test_token_header_shares_login_rate_limit(monkeypatch):
    """Menace M1 : l'en-tête X-Access-Token ne permet pas d'essayer sans limite."""
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "secret")
    async with api() as client:
        wrong = {"X-Access-Token": "x"}
        codes = [(await client.get("/api/sessions", headers=wrong)).status_code for _ in range(6)]
        assert codes == [401] * 5 + [429]
        # Le blocage vaut aussi pour la bonne valeur, sur l'en-tête comme sur /api/login.
        good = {"X-Access-Token": "secret"}
        assert (await client.get("/api/sessions", headers=good)).status_code == 429
        assert (await client.post("/api/login", json={"password": "secret"})).status_code == 429
        assert (await client.get("/api/health")).status_code == 200  # route publique
        later = time.monotonic() + 61
        monkeypatch.setattr(time, "monotonic", lambda: later)
        assert (await client.get("/api/sessions", headers=good)).status_code == 200


async def test_missing_token_and_login_failures_add_up(monkeypatch):
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "secret")
    app = create_app()
    async with api(app) as client:
        for _ in range(10):  # le navigateur avant connexion : pas de blocage
            assert (await client.get("/api/sessions")).status_code == 401
        for _ in range(3):
            await client.post("/api/login", json={"password": "x"})
        for _ in range(2):
            await client.get("/api/sessions", headers={"X-Access-Token": "y"})
        assert (await client.get("/api/sessions")).status_code == 429
        assert len(app.state.login_failures["127.0.0.1"]) == 5


async def test_failure_memory_forgets_idle_addresses(monkeypatch):
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "secret")
    app = create_app()
    async with api(app) as client:
        await client.post("/api/login", json={"password": "x"})
        later = time.monotonic() + 61
        monkeypatch.setattr(time, "monotonic", lambda: later)
        assert (await client.post("/api/login", json={"password": "secret"})).status_code == 200
        assert app.state.login_failures == {}


async def test_config_fields_and_demo_mode(monkeypatch):
    async with api() as client:
        assert (await client.get("/api/sessions")).status_code == 200  # sans mot de passe
        data = (await client.get("/api/config")).json()
        assert data == {
            "version": "1.1.0",
            "auth_required": False,
            "models": {
                "discovery": config.MODEL_DISCOVERY,
                "build": config.MODEL_BUILD,
                "review": config.MODEL_REVIEW,
            },
            "models_ok": None,
            "retention_days": 0,
            "demo_mode": False,
        }
        monkeypatch.setattr(config, "FDE_FAKE_LLM", "1")
        assert (await client.get("/api/config")).json()["demo_mode"] is True
        monkeypatch.setattr(config, "ACCESS_PASSWORD", "secret")
        assert (await client.get("/api/config")).json()["demo_mode"] is False


async def test_full_journey():
    script(*interview_script())
    async with api() as client:
        created = await client.post("/api/sessions")
        assert created.status_code == 201
        sid = created.json()["id"]
        first = await send(client, sid)
        assert first.headers["content-type"].startswith("text/event-stream")
        assert first.headers["cache-control"] == "no-cache"
        assert first.headers["x-accel-buffering"] == "no"
        assert first.text.endswith('data: {"type": "done"}\n\n')
        second = await send(client, sid, "Je valide")
        assert '"build_started"' in second.text
        await wait_build(sid)
        data = (await client.get(f"/api/sessions/{sid}")).json()
        assert data["phase"] == "done"
        assert not {"messages", "build_messages", "brief"} & set(data)
        assert [e["role"] for e in data["chat"]] == ["user", "assistant", "user", "system", "assistant"]
        assert data["cost_usd"] is None
        listed = (await client.get("/api/sessions")).json()
        assert set(listed[0]) == {"id", "title", "phase", "level", "updated_at"}
        file = await client.get(f"/api/sessions/{sid}/files", params={"path": "README.md"})
        assert file.headers["content-type"] == "text/plain; charset=utf-8"
        assert "docker compose up -d" in file.text
        response = await client.get(f"/api/sessions/{sid}/download")
        name = BRIEF["project_name"]
        assert response.headers["content-disposition"] == f'attachment; filename="{name}.zip"'
        archive = zipfile.ZipFile(io.BytesIO(response.content))
        assert all(n.startswith(f"{name}/") for n in archive.namelist())
        assert f"{name}/docs/brief-valide.json" in archive.namelist()
        manifest = json.loads(archive.read(f"{name}/FDE-MANIFEST.json"))
        assert manifest["level"] == "poc"
        assert set(manifest["prompt_versions"]) == {"discovery", "build"}
        assert manifest["file_count"] == len(archive.namelist()) - 1


async def test_cost_when_prices_are_set(monkeypatch):
    usage = {"input_tokens": 1_000_000, "output_tokens": 0}
    session = saved(usage={**storage.new_session()["usage"], **usage})
    for name in PRICES:
        monkeypatch.setattr(config, f"PRICE_{name}_PER_MTOK", 2.0)
    async with api() as client:
        assert (await client.get(f"/api/sessions/{session['id']}")).json()["cost_usd"] == 2.0


async def test_conflicts():
    discovery_s, building = saved(), saved(phase="building")
    done = saved(phase="done", brief=BRIEF, level="poc")
    async with api() as client:
        base = "/api/sessions"
        assert (await send(client, building["id"])).status_code == 409
        assert (await send(client, saved(phase="error")["id"])).status_code == 409
        assert (await client.get(f"{base}/{discovery_s['id']}/download")).status_code == 409
        assert (await client.post(f"{base}/{done['id']}/resume")).status_code == 409
        assert (await client.post(f"{base}/{discovery_s['id']}/reopen")).status_code == 409
        no_brief = saved(phase="error")
        assert (await client.post(f"{base}/{no_brief['id']}/resume")).status_code == 409


async def test_bad_input_and_not_found():
    async with api() as client:
        sid = await new_id(client)
        for content in ("   ", "a" * 20_001):
            assert (await send(client, sid, content)).status_code == 400
        assert (await client.post(f"/api/sessions/{sid}/messages", json={})).status_code == 400
        files = f"/api/sessions/{sid}/files"
        assert (await client.get(files, params={"path": "../x"})).status_code == 400
        assert (await client.get(files, params={"path": "absent.md"})).status_code == 404
        for unknown in ("000000000000", "pas-un-id"):
            assert (await client.get(f"/api/sessions/{unknown}")).status_code == 404
            assert (await client.delete(f"/api/sessions/{unknown}")).status_code == 404
        assert (await send(client, "000000000000")).status_code == 404


async def test_internal_error_is_generic(monkeypatch):
    def boom():
        raise RuntimeError("détail secret")

    monkeypatch.setattr(storage, "list_sessions", boom)
    async with api() as client:
        response = await client.get("/api/sessions")
    assert response.status_code == 500
    assert response.json() == {"detail": "Erreur interne"}


async def test_modification_and_resume_are_building_even_when_queued(monkeypatch):
    monkeypatch.setattr(config, "MAX_CONCURRENT_BUILDS", 0)  # tout reste en file d'attente
    done = saved(phase="done", brief=BRIEF, level="poc")
    failed = saved(phase="error", error="x", brief=BRIEF, level="poc")
    async with api() as client:
        modified = await send(client, done["id"], "Ajoute un export")
        resumed = await client.post(f"/api/sessions/{failed['id']}/resume")
        for response in (modified, resumed):
            assert response.status_code == 202
            assert response.json()["phase"] == "building"
            assert response.json()["error"] is None
        assert (await client.post(f"/api/sessions/{failed['id']}/resume")).status_code == 409
        for sid in (done["id"], failed["id"]):
            await build.cancel(sid)


async def test_resume_builds_to_the_end():
    failed = saved(phase="error", error="x", brief=BRIEF, level="poc")
    target = storage.out_dir(failed["id"]) / "docs/brief-valide.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(BRIEF), encoding="utf-8")
    script(*build_script())
    async with api() as client:
        assert (await client.post(f"/api/sessions/{failed['id']}/resume")).status_code == 202
        await wait_build(failed["id"])
        assert (await client.get(f"/api/sessions/{failed['id']}")).json()["phase"] == "done"


async def test_reopen_keeps_files():
    done = saved(phase="done", brief=BRIEF, level="poc", files=[{"path": "README.md", "bytes": 1}])
    async with api() as client:
        data = (await client.post(f"/api/sessions/{done['id']}/reopen")).json()
    assert data["phase"] == "discovery"
    assert data["chat"][-1] == {"role": "system", "text": "Entretien rouvert. Dites ce qui doit changer."}
    assert data["files"] == [{"path": "README.md", "bytes": 1}]


class _Hanging(FakeClient):
    """Modèle qui ne répond jamais."""

    def __init__(self):
        super().__init__([])
        self.messages = self

    def stream(self, **kwargs):
        class Context:
            async def __aenter__(self):
                await asyncio.Event().wait()

            async def __aexit__(self, *exc):
                return False

        return Context()


async def test_delete_during_build():
    done = saved(phase="done", brief=BRIEF, level="poc")
    llm.set_client(_Hanging())
    async with api() as client:
        assert (await send(client, done["id"], "Change")).status_code == 202
        await asyncio.sleep(0.01)
        assert (await client.delete(f"/api/sessions/{done['id']}")).status_code == 204
    await asyncio.sleep(0)
    assert done["id"] not in build.tasks
    assert not storage.out_dir(done["id"]).parent.exists()


async def test_second_message_and_delete_during_a_turn():
    llm.set_client(_Hanging())
    app = create_app()
    async with api(app) as client:
        sid = await new_id(client)
        first = asyncio.create_task(send(client, sid))
        while sid not in app.state.turns:
            await asyncio.sleep(0.01)
        second = await send(client, sid)
        assert second.status_code == 409
        assert second.json() == {"detail": "Un message est déjà en cours de traitement."}
        assert (await client.delete(f"/api/sessions/{sid}")).status_code == 204
        assert (await asyncio.wait_for(first, 2)).status_code == 200  # le flux se termine
    assert not app.state.turns
    assert not storage.out_dir(sid).parent.exists()


async def test_lifespan_recovers_purges_and_checks_models(monkeypatch, root_logging):
    interrupted, old = saved(phase="building"), saved()
    path = storage.out_dir(old["id"]).parent / "session.json"
    path.write_text(json.dumps({**old, "updated_at": 0}), encoding="utf-8")
    monkeypatch.setattr(config, "RETENTION_DAYS", 1)
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "sk-test")
    script()
    app = create_app()
    async with app.router.lifespan_context(app):
        await asyncio.sleep(0.01)
        assert app.state.models_ok is True
        assert storage.load(interrupted["id"])["phase"] == "error"
        assert storage.load(old["id"]) is None


async def test_lifespan_without_key_and_in_demo_mode(monkeypatch, root_logging):
    app = create_app()
    async with app.router.lifespan_context(app):
        assert app.state.models_ok is False
    monkeypatch.setattr(config, "FDE_FAKE_LLM", "1")
    async with app.router.lifespan_context(app):
        assert app.state.models_ok is None
        assert isinstance(llm.get_client(), DemoClient)


async def test_static_files_do_not_hide_api(monkeypatch, tmp_path):
    front = tmp_path / "front"
    front.mkdir()
    (front / "index.html").write_text("<h1>FDE</h1>", encoding="utf-8")
    monkeypatch.setattr(config, "FRONTEND_DIR", front)
    async with api() as client:
        page = await client.get("/")
        assert page.text == "<h1>FDE</h1>"
        assert page.headers["cache-control"] == "no-cache"
        assert (await client.get("/api/health")).json()["status"] == "ok"


async def test_session_view_exposes_build_progress():
    session = storage.new_session()
    session.update(brief=BRIEF, level="poc", phase="building")
    storage.save(session)
    async with api() as client:
        before = (await client.get(f"/api/sessions/{session['id']}")).json()
        assert before["progress"] is None
        build._prepare(session, None)
        shown = (await client.get(f"/api/sessions/{session['id']}")).json()["progress"]
    assert shown["state"] == "running"
    assert shown["turn"] == 0
    assert shown["files_expected"] > 0
    assert shown["idle_seconds"] >= 0


async def test_modification_in_queue_resets_stale_progress(monkeypatch):
    """Une modification en file d'attente n'expose pas l'ancienne progression."""
    monkeypatch.setattr(config, "MAX_CONCURRENT_BUILDS", 1)
    old = time.time() - 3000
    session = storage.new_session()
    session.update(brief=BRIEF, level="poc", phase="done")
    session["build_progress"] = {
        "turn": 40,
        "last_file": "vieux.md",
        "started_at": old,
        "last_activity_at": old,
    }
    storage.save(session)
    async with api() as client:
        await build._get_semaphore().acquire()  # sémaphore saturé : la construction reste en file
        try:
            res = await client.post(f"/api/sessions/{session['id']}/messages", json={"text": "Change"})
            assert res.status_code == 202
            shown = (await client.get(f"/api/sessions/{session['id']}")).json()["progress"]
            await build.cancel(session["id"])
        finally:
            build._get_semaphore().release()
    assert shown["state"] == "running"
    assert shown["turn"] == 0
    assert shown["last_file"] is None
    assert shown["idle_seconds"] < 60
    assert shown["elapsed_seconds"] < 60


async def test_build_events_stream_progress_without_message_content():
    session = storage.new_session()
    session.update(brief=BRIEF, level="poc", phase="building")
    build.init_progress(session)
    session["chat_log"].append({"role": "user", "text": "SECRET-MESSAGE"})
    storage.save(session)
    app = create_app(ping_seconds=0.05)

    async def finish() -> None:
        await asyncio.sleep(0.3)
        storage.save({**storage.load(session["id"]), "phase": "done"})

    finisher = asyncio.create_task(finish())
    async with api(app) as client:
        res = await asyncio.wait_for(client.get(f"/api/sessions/{session['id']}/build/events"), 10)
    await finisher
    assert res.headers["content-type"].startswith("text/event-stream")
    frames = [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]
    assert len(frames) >= 2
    assert frames[0]["type"] == "progress"
    assert frames[0]["state"] == "running"
    assert frames[0]["max_turns"] == config.MAX_BUILD_TURNS
    assert frames[-1]["state"] == "ready"
    assert "SECRET-MESSAGE" not in json.dumps(frames)
    async with api() as client:
        assert (await client.get("/api/sessions/inconnu/build/events")).status_code == 404
