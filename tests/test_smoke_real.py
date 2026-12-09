"""Essai réel : contrôles et décompte des tokens, au faux client."""

import sys
from pathlib import Path

import pytest

from app import llm
from app.fake_llm import FakeClient, FakeMessage, FakeUsage, msg, text, tool

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

import smoke_real  # noqa: E402

REPLY = "Qui lira la synthèse ? À quelle heure ?\n\n*Découverte · niveau poc · 2/10*"


def reply(content: str, cache_read: int = 0) -> FakeMessage:
    message = msg(text(content))
    message.usage = FakeUsage(cache_read_input_tokens=cache_read)
    return message


async def run(tmp_path, script) -> tuple[int, int]:
    llm.set_client(FakeClient(script))
    code = await smoke_real.run(tmp_path / "reports")
    (tokens_file,) = (tmp_path / "reports").glob("smoke-*.tokens")
    return code, int(tokens_file.read_text())


async def test_success_counts_every_token(tmp_path, capsys):
    level = msg(tool("set_level", {"level": "poc", "raison": "essai"}))
    code, tokens = await run(tmp_path, [level, reply(REPLY, 900), reply(REPLY, 900)])
    assert code == 0, capsys.readouterr().out
    assert tokens == 3 * 150 + 2 * 900


@pytest.mark.parametrize(
    ("first", "cache_read", "failed"),
    [
        ("Quel niveau : POC ?\n*Découverte*", 0, "cache_read_input_tokens"),
        ("Niveau POC ? Qui ? Quand ?\n*Découverte*", 9, "au plus 2 questions"),
        ("Quel niveau : POC ?", 9, "ligne d'avancement"),
        ("Qui lira la synthèse ?\n*Découverte · niveau à déterminer*", 9, "niveau fixé ou demandé"),
    ],
)
async def test_failed_check(tmp_path, capsys, first, cache_read, failed):
    second = reply("Entendu, c'est noté.\n*Découverte*", cache_read)
    code, _ = await run(tmp_path, [reply(first), second])
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("ÉCHEC")]
    assert code == 1
    assert len(lines) == 1 and failed in lines[0]


async def test_api_error_fails(tmp_path):
    llm.set_client(FakeClient([RuntimeError("panne")]))
    assert await smoke_real.run(tmp_path) == 1


async def test_token_cap_stops_the_calls(tmp_path, monkeypatch):
    monkeypatch.setattr(smoke_real, "MAX_TOKENS_TOTAL", 100)
    client = FakeClient([reply(REPLY), reply(REPLY)])
    llm.set_client(client)
    assert await smoke_real.run(tmp_path) == 1
    assert len(client.calls) == 1


def test_answer_ask_gives_one_line_per_question():
    questions = [
        {"text": "Outil", "type": "single", "options": ["Gmail", "Outlook"]},
        {"text": "Volume", "type": "scale", "min": 10, "max": 90},
    ]
    assert smoke_real.answer_ask(questions) == "Outil : Gmail\nVolume : 10"


async def test_structured_question_is_answered_automatically(tmp_path, capsys):
    ask = {"questions": [{"id": "q", "text": "Outil", "type": "yesno"}]}
    script = [
        msg(text("Un instant.\n\n*Découverte*"), tool("ask_user", ask)),
        reply(REPLY, 900),
        reply(REPLY, 900),
    ]
    llm.set_client(FakeClient(script))
    await smoke_real.run(tmp_path / "reports")
    assert "Questions structurées posées : 1" in capsys.readouterr().out
