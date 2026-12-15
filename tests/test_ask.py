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
    first = msg(text("Une précision."), tool("ask_user", args))
    _, events = await turn(session, [first, msg(text("Reformulons."))])
    assert not [e for e in events if e["type"] == "ask"]
    result = session["messages"][2]["content"][0]
    assert result["is_error"] is True and session["pending_ask"] is None


async def test_ask_survives_reload_via_api():
    async with api() as client:
        sid = await new_id(client)
        ask = {"questions": [{"id": "a", "text": "Prêt ?", "type": "yesno"}]}
        script(msg(text("Une dernière vérification."), tool("ask_user", ask)))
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


# --- Garde-fou « tour vide » : jamais de questions sans une phrase pour l'utilisateur ---


async def test_silent_ask_is_refused_then_asked_with_a_sentence():
    session = storage.new_session()
    session["level"] = "poc"
    line = "*Découverte · niveau poc · thèmes couverts 1/10*"
    silent = msg(text(line), tool("ask_user", {"questions": [SINGLE]}))
    spoken = msg(text(f"Merci, je note.\n\n{line}"), tool("ask_user", {"questions": [SINGLE]}))
    client, events = await turn(session, [silent, spoken])
    assert len(client.calls) == 2
    assert "tool_choice" not in client.calls[0]
    assert client.calls[1]["tool_choice"] == {"type": "none"}  # la phrase d'abord, sans outils
    refused = session["messages"][2]["content"][0]
    assert refused["is_error"] is True and refused["content"] == discovery.SILENT_ASK_ERROR
    assert len([e for e in events if e["type"] == "ask"]) == 1
    assert session["pending_ask"] == [{**SINGLE, "allow_other": True}]
    reply = session["chat_log"][-1]["text"]
    assert reply.startswith("Merci, je note.") and reply.count("thèmes couverts") == 1


async def test_refused_ask_forces_a_sentence_then_asks_again():
    """Cas vu en direct : le modèle renvoyait la même question muette jusqu'au dernier appel."""
    session = storage.new_session()
    session["level"] = "poc"
    line = "*Découverte · niveau poc · thèmes couverts 1/10*"
    silent = msg(tool("ask_user", {"questions": [SINGLE]}))
    sentence = msg(text(f"Merci, c'est noté. Reste à savoir qui valide.\n\n{line}"))
    asked = msg(tool("ask_user", {"questions": [SINGLE]}))
    client, events = await turn(session, [silent, sentence, asked])
    assert len(client.calls) == 3
    assert [c.get("tool_choice") for c in client.calls] == [None, {"type": "none"}, None]
    assert session["messages"][4]["content"] == [{"type": "text", "text": discovery.ASK_AGAIN_NOTE}]
    assert len([e for e in events if e["type"] == "ask"]) == 1
    assert session["pending_ask"] == [{**SINGLE, "allow_other": True}]
    reply = session["chat_log"][-1]["text"]
    assert reply.startswith("Merci, c'est noté.") and reply.count("thèmes couverts") == 1


async def test_forced_sentence_without_follow_up_ask_ends_the_turn_once_asked_again():
    session = storage.new_session()
    silent = msg(tool("ask_user", {"questions": [SINGLE]}))
    sentence = msg(text("Bien reçu. Combien de personnes utiliseront l'outil ?"))
    plain = msg(text("Je vous écoute."))
    client, _ = await turn(session, [silent, sentence, plain])
    assert len(client.calls) == 3  # la note de relance n'est envoyée qu'une fois
    assert client.calls[2].get("tool_choice") is None
    assert session["pending_ask"] is None


async def test_ask_without_any_text_is_refused_without_adding_progress_line():
    session = storage.new_session()
    silent = msg(tool("ask_user", {"questions": [SINGLE]}))
    spoken = msg(text("Une précision."), tool("ask_user", {"questions": [SINGLE]}))
    _, events = await turn(session, [silent, spoken])
    assert session["messages"][1]["content"][0]["type"] == "tool_use"  # rien d'inséré
    streamed = "".join(e["text"] for e in events if e["type"] == "text")
    assert streamed.count("Découverte") == 1
    assert session["chat_log"][-1]["text"].startswith("Une précision.")


async def test_reply_reduced_to_progress_line_is_sent_back():
    session = storage.new_session()
    line = "*Découverte · niveau à déterminer*"
    client, _ = await turn(session, [msg(text(line)), msg(text(f"Compris : deux personnes.\n\n{line}"))])
    assert len(client.calls) == 2
    assert session["messages"][2]["content"][0]["text"] == discovery.SILENT_REPLY_NOTE
    assert session["chat_log"][-1]["text"] == f"Compris : deux personnes.\n\n{line}"


async def test_silent_ask_accepted_on_last_allowed_call():
    session = storage.new_session()
    silent = msg(tool("ask_user", {"questions": [SINGLE]}))
    client, events = await turn(session, [silent] * discovery.MAX_MODEL_CALLS)
    assert len(client.calls) == discovery.MAX_MODEL_CALLS
    assert len([e for e in events if e["type"] == "ask"]) == 1
    assert session["pending_ask"] is not None


def test_has_sentence():
    assert not discovery.has_sentence(["*Découverte · niveau poc · thèmes couverts 2/10*", "  "])
    assert not discovery.has_sentence([discovery.EMPTY_REPLY])
    assert discovery.has_sentence(["Bien noté.\n\n*Découverte · niveau à déterminer*"])
