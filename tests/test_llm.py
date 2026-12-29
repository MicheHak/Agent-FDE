import copy
import json
import logging
import os

import anthropic
import httpx
import pytest

from app import config, fake_llm, llm, prompts, storage
from app.fake_llm import FakeBlock, FakeClient, FakeUsage, msg, text, tool

EPHEMERAL = {"type": "ephemeral"}


def test_with_cache_string_content_does_not_touch_original():
    messages = [{"role": "user", "content": "bonjour"}]
    original = copy.deepcopy(messages)
    cached = llm.with_cache(messages)
    assert cached[-1]["content"] == [{"type": "text", "text": "bonjour", "cache_control": EPHEMERAL}]
    assert messages == original


def test_with_cache_list_content_marks_last_block_of_last_message_only():
    messages = [
        {"role": "user", "content": [{"type": "text", "text": "a"}]},
        {"role": "user", "content": [{"type": "text", "text": "b"}, {"type": "text", "text": "c"}]},
    ]
    original = copy.deepcopy(messages)
    cached = llm.with_cache(messages)
    assert cached[0] == original[0]
    assert "cache_control" not in cached[1]["content"][0]
    assert cached[1]["content"][1]["cache_control"] == EPHEMERAL
    assert messages == original
    assert llm.with_cache([]) == []


def test_to_dicts_keeps_only_text_and_tool_use():
    blocks = [text("salut"), FakeBlock(type="thinking", text="x"), tool("set_level", {"level": "poc"}, "t1")]
    assert llm.to_dicts(blocks) == [
        {"type": "text", "text": "salut"},
        {"type": "tool_use", "id": "t1", "name": "set_level", "input": {"level": "poc"}},
    ]


def test_system_block():
    assert llm.system_block("s") == [{"type": "text", "text": "s", "cache_control": EPHEMERAL}]


def test_add_usage_accumulates_and_treats_missing_as_zero():
    class Partial:
        input_tokens = 5
        output_tokens = None

    session = storage.new_session()
    llm.add_usage(session, FakeUsage(10, 20, 30, 40))
    llm.add_usage(session, Partial())
    llm.add_usage(session, None)
    assert session["usage"] == {
        "input_tokens": 15,
        "output_tokens": 20,
        "cache_read_input_tokens": 30,
        "cache_creation_input_tokens": 40,
    }


def test_cost_usd(monkeypatch):
    usage = {
        "input_tokens": 1_000_000,
        "output_tokens": 200_000,
        "cache_read_input_tokens": 3_000_000,
        "cache_creation_input_tokens": 100_000,
    }
    for name, price in [("INPUT", 3.0), ("OUTPUT", 15.0), ("CACHE_READ", 0.3), ("CACHE_WRITE", 3.75)]:
        monkeypatch.setattr(config, f"PRICE_{name}_PER_MTOK", price)
    # 3 + 3 + 0,9 + 0,375 = 7,275
    assert llm.cost_usd(usage) == round(7.275, 2)
    monkeypatch.setattr(config, "PRICE_CACHE_READ_PER_MTOK", None)
    assert llm.cost_usd(usage) is None


def _api_error(cls, status, message="détail interne"):
    response = httpx.Response(status, request=httpx.Request("POST", "http://localhost"))
    return cls(message, response=response, body=None)


SPEND_LIMIT = (
    "Limite de dépenses atteinte ou crédit épuisé sur le compte Anthropic : "
    "vérifiez la facturation dans la Console Anthropic."
)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (
            _api_error(anthropic.AuthenticationError, 401),
            "Clé API Anthropic invalide : vérifiez ANTHROPIC_API_KEY.",
        ),
        (_api_error(anthropic.NotFoundError, 404), "Modèle introuvable : vérifiez MODEL_BUILD."),
        (
            _api_error(anthropic.RateLimitError, 429),
            "L'API Anthropic est saturée, réessayez dans un instant.",
        ),
        (
            _api_error(anthropic.APIStatusError, 529),
            "L'API Anthropic est saturée, réessayez dans un instant.",
        ),
        (
            _api_error(
                anthropic.BadRequestError, 400, "You have reached your specified API usage limits. You will"
            ),
            SPEND_LIMIT,
        ),
        (
            _api_error(
                anthropic.BadRequestError, 400, "You have reached your specified workspace API usage limits."
            ),
            SPEND_LIMIT,
        ),
        (
            _api_error(anthropic.RateLimitError, 429, "You have reached your API usage limits: your"),
            SPEND_LIMIT,
        ),
        (
            _api_error(anthropic.BadRequestError, 400, "Your credit balance is too low to access the"),
            SPEND_LIMIT,
        ),
        (_api_error(anthropic.BadRequestError, 400), "Erreur pendant la réponse. Réessayez."),
        (_api_error(anthropic.APIStatusError, 500), "Erreur pendant la réponse. Réessayez."),
        (RuntimeError("x"), "Erreur pendant la réponse. Réessayez."),
    ],
)
def test_user_message(exc, expected):
    assert llm.user_message(exc, "MODEL_BUILD") == expected


def test_real_client_is_created_once_with_expected_settings(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "fausse-cle")
    client = llm.get_client()
    assert isinstance(client, anthropic.AsyncAnthropic)
    assert (client.api_key, client.max_retries, client.timeout) == ("fausse-cle", 4, 600)
    assert llm.get_client() is client


async def test_stream_message_streams_chunks_and_records_call():
    fake = FakeClient([msg(text("a" * 30), tool("list_files", {}))])
    llm.set_client(fake)
    chunks: list[str] = []
    messages = [{"role": "user", "content": "salut"}]
    final = await llm.stream_message("m", 10, llm.system_block("s"), messages, [], chunks.append)
    assert len(chunks) == 3 and "".join(chunks) == "a" * 30
    assert final.stop_reason == "tool_use"
    messages.append({"role": "assistant", "content": "après"})
    assert fake.calls == [
        {
            "model": "m",
            "max_tokens": 10,
            "system": llm.system_block("s"),
            "messages": [{"role": "user", "content": "salut"}],
            "tools": [],
        }
    ]


async def test_fake_client_raises_scripted_exception_and_calls_callables():
    llm.set_client(FakeClient([RuntimeError("panne"), lambda kw: msg(text(kw["model"]))]))
    with pytest.raises(RuntimeError, match="panne"):
        await llm.stream_message("m", 1, [], [], [])
    final = await llm.stream_message("m2", 1, [], [], [])
    assert (final.content[0].text, final.stop_reason) == ("m2", "end_turn")
    with pytest.raises(AssertionError, match="script du faux client épuisé"):
        await llm.stream_message("m", 1, [], [], [])


def test_fake_helpers():
    assert fake_llm.tool("a", {}).id != fake_llm.tool("a", {}).id
    assert fake_llm.tool("a", {}).id.startswith("toolu_")
    assert msg(text("x"), stop_reason="max_tokens").stop_reason == "max_tokens"


async def test_check_models(monkeypatch, caplog):
    llm.set_client(FakeClient([]))
    assert await llm.check_models() is True

    async def retrieve(model_id):
        if model_id != config.MODEL_DISCOVERY:
            raise RuntimeError("secret-detail")

    client = FakeClient([])
    monkeypatch.setattr(client.models, "retrieve", retrieve)
    llm.set_client(client)
    with caplog.at_level(logging.WARNING):
        assert await llm.check_models() is False
    assert [r.model for r in caplog.records] == [config.MODEL_BUILD, config.MODEL_REVIEW]
    assert "secret-detail" not in caplog.text


def test_prompts_load_and_version_follow_file_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, "PROMPTS_DIR", tmp_path)
    path = tmp_path / "demo.md"
    path.write_text("un", encoding="utf-8")
    os.utime(path, ns=(1, 1))
    assert prompts.load("demo") == "un"
    first = prompts.version("demo")
    assert len(first) == 8 and int(first, 16) >= 0
    path.write_text("deux", encoding="utf-8")
    os.utime(path, ns=(2, 2))
    assert prompts.load("demo") == "deux"
    assert prompts.version("demo") != first


def test_prompts_real_files():
    assert prompts.load("discovery-system") and prompts.load("build-system")
    names = [t["name"] for t in prompts.tools("discovery")]
    assert names == ["set_level", "start_build"]
    assert "finalize" in json.dumps(prompts.tools("build"))
