import json
import logging
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from app import build, discovery, llm, prompts, storage
from app.fake_llm import FakeClient, msg, text, tool

BRIEF = json.loads((Path(__file__).parents[1] / "specs/examples/brief-poc.json").read_text(encoding="utf-8"))
LEVEL_ARGS = {"level": "equipe", "raison": "Une équipe de 5 personnes"}
SSE = Draft202012Validator(
    json.loads((prompts.RESOURCES_DIR / "sse-events.schema.json").read_text(encoding="utf-8"))
)


@pytest.fixture(autouse=True)
def build_calls(monkeypatch):
    """Espion : la construction n'est jamais lancée ici."""
    calls = []
    monkeypatch.setattr(build, "start", lambda sid, instruction=None: calls.append(sid))
    return calls


@pytest.fixture
def session():
    return storage.new_session()


async def turn(session, script, user_text="Bonjour"):
    client = FakeClient(script)
    llm.set_client(client)
    events = []
    await discovery.discovery_turn(session, user_text, events.append)
    for event in events:
        SSE.validate(event)
    return client, events


def roles(messages):
    return [m["role"] for m in messages]


def streamed(events):
    return "".join(e["text"] for e in events if e["type"] == "text")


async def test_simple_reply(session):
    client, events = await turn(session, [msg(text("Bonjour, quel est le besoin ?"))], "Un\nagent")
    kinds = [e["type"] for e in events]
    assert kinds[-1] == "done" and set(kinds[:-1]) == {"text"}
    assert streamed(events) == "Bonjour, quel est le besoin ?"
    assert roles(session["messages"]) == ["user", "assistant"]
    assert roles(session["chat_log"]) == ["user", "assistant"]
    assert session["title"] == "Un agent"
    assert session["usage"]["input_tokens"] == 100
    assert session["prompt_versions"]["discovery"] == prompts.version("discovery-system")
    assert storage.load(session["id"])["chat_log"] == session["chat_log"]
    call = client.calls[0]
    assert [t["name"] for t in call["tools"]] == ["set_level", "start_build", "ask_user"]
    assert call["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert session["messages"][0]["content"] == "Un\nagent"


async def test_set_level(session):
    script = [msg(text("A"), tool("set_level", LEVEL_ARGS, id="t1")), msg(text("B"))]
    _, events = await turn(session, script)
    assert {"type": "level", "level": "equipe", "reason": LEVEL_ARGS["raison"]} in events
    assert streamed(events) == "A\n\nB"
    assert {"type": "text", "text": "\n\n"} in events
    assert (session["level"], session["level_reason"]) == ("equipe", LEVEL_ARGS["raison"])
    assert session["messages"][2]["content"] == [
        {"type": "tool_result", "tool_use_id": "t1", "content": "Niveau enregistré : equipe."}
    ]
    assert session["chat_log"][-1] == {"role": "assistant", "text": "A\n\nB"}
    assert session["events"][-1]["type"] == "level"


async def test_unknown_tool_and_invalid_level(session):
    script = [
        msg(tool("autre", {}, id="t1"), tool("set_level", {"level": "x"}, id="t2")),
        msg(text("ok")),
    ]
    _, events = await turn(session, script)
    results = session["messages"][2]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert all(r["is_error"] for r in results)
    assert results[0]["content"] == "Outil inconnu : autre"
    assert session["level"] is None and "level" not in [e["type"] for e in events]


async def test_start_build_invalid_then_valid(session, build_calls):
    action = {"action": "Payer", "type": "irreversible", "validation_humaine": False}
    invalid = {**BRIEF, "actions_et_autonomie": [action]}
    valid = {**BRIEF, "project_name": "Veille Concurrentielle !"}
    script = [
        msg(tool("start_build", invalid, id="t1")),
        msg(text("Je lance."), tool("start_build", valid, id="t2")),
    ]
    client, events = await turn(session, script)
    first = session["messages"][2]["content"][0]
    assert first["is_error"] is True
    assert "L'action « Payer » est irréversible" in first["content"]
    assert session["phase"] == "building"
    assert session["brief"]["project_name"] == "veille-concurrentielle"
    assert (session["level"], session["title"]) == ("poc", BRIEF["titre"])
    written = storage.out_dir(session["id"]) / "docs/brief-valide.json"
    assert json.loads(written.read_text(encoding="utf-8")) == session["brief"]
    assert session["files"] == [{"path": "docs/brief-valide.json", "bytes": written.stat().st_size}]
    assert roles(session["chat_log"]) == ["user", "assistant", "system"]
    assert session["chat_log"][-1]["text"] == discovery.BUILD_NOTE
    assert build_calls == [session["id"]]
    assert [e["type"] for e in events][-2:] == ["build_started", "done"]
    assert len(client.calls) == 2
    assert storage.load(session["id"])["phase"] == "building"


async def test_exception_restores_history(session, caplog):
    await turn(session, [msg(text("Un"))])
    before = (list(session["messages"]), list(session["chat_log"]))
    script = [msg(text("A"), tool("set_level", LEVEL_ARGS)), RuntimeError("boom")]
    with caplog.at_level(logging.ERROR):
        _, events = await turn(session, script, "Deux")
    assert (session["messages"], session["chat_log"]) == before
    assert storage.load(session["id"])["messages"] == before[0]
    assert events[-2:] == [
        {"type": "error", "message": "Erreur pendant la réponse. Réessayez."},
        {"type": "done"},
    ]
    assert "discovery.error" in caplog.messages


async def test_truncated_tool_use(session):
    script = [
        msg(text("A"), tool("start_build", {}), stop_reason="max_tokens"),
        msg(text("B")),
    ]
    client, _ = await turn(session, script)
    assert len(client.calls) == 2
    assert session["messages"][1]["content"] == [{"type": "text", "text": "A"}]
    sent = client.calls[1]["messages"][-1]
    assert sent["role"] == "user"
    assert sent["content"][0]["text"] == discovery.TRUNCATED_NOTE


async def test_truncation_note_follows_tool_results(session):
    script = [
        msg(tool("set_level", LEVEL_ARGS), tool("start_build", {}), stop_reason="max_tokens"),
        msg(text("B")),
    ]
    await turn(session, script)
    assert [b["type"] for b in session["messages"][2]["content"]] == ["tool_result", "text"]


async def test_at_most_six_calls(session):
    script = [msg(tool("set_level", LEVEL_ARGS)) for _ in range(7)]
    client, events = await turn(session, script)
    assert len(client.calls) == 6
    assert events[-1] == {"type": "done"}
    assert "error" not in [e["type"] for e in events]


async def test_reopen_then_message(session, monkeypatch):
    cancelled = []

    async def fake_cancel(session_id):
        cancelled.append(session_id)

    monkeypatch.setattr(build, "cancel", fake_cancel)
    await turn(session, [msg(tool("start_build", BRIEF))])
    await discovery.reopen(session)
    assert cancelled == [session["id"]]
    assert (session["phase"], session["error"]) == ("discovery", None)
    assert session["chat_log"][-1] == {"role": "system", "text": discovery.REOPEN_NOTE}
    before = json.loads(json.dumps(session["messages"]))

    # Un échec ne doit pas laisser le texte accroché au dernier message.
    await turn(session, [RuntimeError("boom")], "Perdu")
    assert session["messages"] == before

    await turn(session, [msg(text("D'accord."))], "Change le canal")
    sequence = roles(session["messages"])
    assert all(a != b for a, b in zip(sequence, sequence[1:], strict=False))
    assert session["messages"][-2]["content"][-1] == {"type": "text", "text": "Change le canal"}


def test_add_user_message_after_unanswered_string():
    messages = [{"role": "user", "content": "a"}]
    discovery.add_user_message(messages, "b")
    assert messages == [
        {"role": "user", "content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}
    ]
