import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from api_helpers import api, new_id, script, send
from jsonschema import Draft202012Validator

from app import config, llm, prompts, storage
from app.fake_llm import FakeClient, FakeMessages, msg, text
from app.main import create_app

SSE = Draft202012Validator(
    json.loads((prompts.RESOURCES_DIR / "sse-events.schema.json").read_text(encoding="utf-8"))
)


@pytest.fixture(autouse=True)
def no_password(monkeypatch):
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "")


def slow_client(wait) -> None:
    """Faux modèle qui attend `wait()` avant de répondre."""
    client = FakeClient([msg(text("Réponse tardive"))])

    class Slow(FakeMessages):
        @asynccontextmanager
        async def stream(self, **kwargs):
            await wait()
            async with FakeMessages.stream(self, **kwargs) as stream:
                yield stream

    client.messages = Slow(client)
    llm.set_client(client)


def frames(body: str) -> list[str]:
    assert body.endswith("\n\n")
    return body[:-2].split("\n\n")


async def test_frames():
    script(msg(text("Bonjour, quel est le besoin ?")))
    async with api() as client:
        body = (await send(client, await new_id(client))).text
    data = []
    for frame in frames(body):
        assert frame.startswith("data: ")
        data.append(json.loads(frame.removeprefix("data: ")))
        SSE.validate(data[-1])
    assert data[-1] == {"type": "done"}


async def test_ping_while_the_model_waits():
    slow_client(lambda: asyncio.sleep(0.1))
    async with api(create_app(ping_seconds=0.02)) as client:
        body = (await send(client, await new_id(client))).text
    parts = frames(body)
    assert parts[0] == ": ping"
    assert all(p == ": ping" or p.startswith("data: ") for p in parts)
    assert parts[-1] == 'data: {"type": "done"}'


async def test_turn_survives_client_disconnect():
    gate = asyncio.Event()
    slow_client(gate.wait)
    app = create_app(ping_seconds=0.01)
    session = storage.new_session()
    storage.save(session)
    first_chunk = asyncio.Event()
    requests = [{"type": "http.request", "body": b'{"text": "Bonjour"}', "more_body": False}]

    async def receive():
        if requests:
            return requests.pop(0)
        await first_chunk.wait()
        return {"type": "http.disconnect"}

    async def send_asgi(message):
        if message["type"] == "http.response.body":
            first_chunk.set()

    path = f"/api/sessions/{session['id']}/messages"
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
    }
    await asyncio.wait_for(app(scope, receive, send_asgi), 2)
    turn = app.state.turns[session["id"]]  # toujours en cours après la déconnexion
    assert not turn.done()
    gate.set()
    await asyncio.wait_for(turn, 2)
    assert storage.load(session["id"])["chat_log"][-1] == {"role": "assistant", "text": "Réponse tardive"}
