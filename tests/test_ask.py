"""Questions structurées (évolution F1) : outil ask_user, événement SSE ask, persistance."""

import json

import pytest
from api_helpers import api, new_id, script, send
from jsonschema import Draft202012Validator

from app import build, config, discovery, llm, prompts, storage
from app.fake_llm import FakeClient, msg, text, tool

ASK = Draft202012Validator(
    json.loads((prompts.RESOURCES_DIR / "sse-ask.schema.json").read_text(encoding="utf-8"))
)
SINGLE = {"id": "q1", "text": "Fréquence ?", "type": "single", "options": ["Jour", "Semaine"]}
SCALE = {"id": "q2", "text": "Volume ?", "type": "scale", "min": 1, "max": 10, "unit": "dossiers"}


@pytest.fixture(autouse=True)
def defaults(monkeypatch):
    monkeypatch.setattr(build, "start", lambda sid, instruction=None: None)
    for name, value in {"ACCESS_PASSWORD": "", "FDE_FAKE_LLM": "", "ANTHROPIC_API_KEY": ""}.items():
        monkeypatch.setattr(config, name, value)


async def turn(session, items, user_text="Bonjour"):
    client = FakeClient(items)
    llm.set_client(client)
    events = []
    await discovery.discovery_turn(session, user_text, events.append)
    return client, events


def test_tool_defined_in_own_resource():
    assert [t["name"] for t in prompts.tools("ask")] == ["ask_user"]
    assert "ask_user" not in [t["name"] for t in prompts.tools("discovery")]


async def test_valid_ask_ends_turn_and_is_stored():
    session = storage.new_session()
    call = msg(text("Voyons."), tool("ask_user", {"questions": [SINGLE, SCALE]}))
    client, events = await turn(session, [call])
    ask = [e for e in events if e["type"] == "ask"]
    assert len(ask) == 1 and events[-1]["type"] == "done"
    ASK.validate(ask[0])
    first, second = ask[0]["questions"]
    assert first["allow_other"] is True and second["step"] == 1
    assert len(client.calls) == 1  # le tour s'arrête, pas de second appel
    assert "ask_user" in [t["name"] for t in client.calls[0]["tools"]]
    assert session["messages"][-1]["content"][0]["type"] == "tool_result"
    assert storage.load(session["id"])["pending_ask"] == ask[0]["questions"]
    # La réponse suivante efface les questions et ne crée pas deux messages user consécutifs.
    await turn(session, [msg(text("Merci."))], "Semaine")
    assert session["pending_ask"] is None
    roles = [m["role"] for m in session["messages"]]
    assert all(a != b for a, b in zip(roles, roles[1:], strict=False))


@pytest.mark.parametrize(
    "args",
    [
        {"questions": []},
        {"questions": [SINGLE, SCALE, {**SINGLE, "id": "q3"}]},
        {"questions": [{**SINGLE, "options": ["seule"]}]},
        {"questions": [{**SCALE, "min": 5, "max": 5}]},
        {"questions": [{**SINGLE, "type": "texte"}]},
        {"questions": [SINGLE, {**SCALE, "id": "q1"}]},
    ],
)
async def test_invalid_ask_returns_error_result(args):
    session = storage.new_session()
    _, events = await turn(session, [msg(tool("ask_user", args)), msg(text("Reformulons."))])
    assert not [e for e in events if e["type"] == "ask"]
    result = session["messages"][2]["content"][0]
    assert result["is_error"] is True and session["pending_ask"] is None


async def test_ask_survives_reload_via_api():
    async with api() as client:
        sid = await new_id(client)
        script(msg(tool("ask_user", {"questions": [{"id": "a", "text": "Prêt ?", "type": "yesno"}]})))
        response = await send(client, sid)
        assert '"type": "ask"' in response.text or '"type":"ask"' in response.text
        view = (await client.get(f"/api/sessions/{sid}")).json()
        assert view["ask"][0]["id"] == "a" and view["ask"][0]["allow_other"] is True


async def test_progress_line_added_when_missing():
    session = storage.new_session()
    call = msg(text("Voyons."), tool("ask_user", {"questions": [SINGLE]}))
    _, events = await turn(session, [call])
    stored = session["messages"][-2]["content"][0]["text"]
    assert discovery.PROGRESS_LINE.match(stored.splitlines()[-1])
    assert stored.splitlines()[-1] == "*Découverte · niveau à déterminer*"
    streamed = "".join(e["text"] for e in events if e["type"] == "text")
    assert streamed.endswith("*Découverte · niveau à déterminer*")
    assert session["chat_log"][-1]["text"].endswith("*Découverte · niveau à déterminer*")


async def test_progress_line_kept_when_present_and_uses_level():
    session = storage.new_session()
    ok = "Voyons.\n\n*Découverte · niveau poc · thèmes couverts 2/10*"
    _, events = await turn(session, [msg(text(ok), tool("ask_user", {"questions": [SINGLE]}))])
    assert session["messages"][-2]["content"][0]["text"] == ok
    session2 = storage.new_session()
    session2["level"] = "equipe"
    await turn(session2, [msg(text("Voyons."), tool("ask_user", {"questions": [SINGLE]}))])
    assert session2["messages"][-2]["content"][0]["text"].endswith(
        "*Découverte · niveau equipe · thèmes couverts 1/10*"
    )


async def test_progress_counter_counts_answers_after_ask():
    session = storage.new_session()
    await turn(session, [msg(text("Un."), tool("ask_user", {"questions": [SINGLE]}))])
    await turn(session, [msg(text("Deux."), tool("ask_user", {"questions": [SINGLE]}))], "Jour")
    session["level"] = "poc"
    assert discovery.progress_line(session).endswith("thèmes couverts 2/10*")
    await turn(session, [msg(text("Trois."), tool("ask_user", {"questions": [SINGLE]}))], "Semaine")
    assert session["messages"][-2]["content"][0]["text"].endswith("thèmes couverts 3/10*")


async def test_no_second_progress_line_in_multi_call_turn():
    session = storage.new_session()
    line = "*Découverte · niveau poc · thèmes couverts 1/10*"
    first = msg(text(f"Je note.\n\n{line}"), tool("set_level", {"level": "poc"}))
    second = msg(tool("ask_user", {"questions": [SINGLE]}))
    _, events = await turn(session, [first, second])
    full = session["chat_log"][-1]["text"]
    assert full.count("thèmes couverts") == 1
    streamed = "".join(e["text"] for e in events if e["type"] == "text")
    assert streamed.count("thèmes couverts") == 1
