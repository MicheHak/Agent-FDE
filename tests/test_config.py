import json
import logging
from pathlib import Path

import pytest

from app import config, logging_setup

PRICES = (
    "PRICE_INPUT_PER_MTOK",
    "PRICE_OUTPUT_PER_MTOK",
    "PRICE_CACHE_READ_PER_MTOK",
    "PRICE_CACHE_WRITE_PER_MTOK",
)


@pytest.fixture
def restore_logging():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def test_defaults(monkeypatch):
    expected = {
        "ANTHROPIC_API_KEY": "",
        "ACCESS_PASSWORD": "",
        "MODEL_DISCOVERY": "claude-sonnet-5-5",
        "MODEL_BUILD": "claude-sonnet-5-6",
        "MODEL_REVIEW": "claude-opus-5-6",
        "DISCOVERY_MAX_TOKENS": 8000,
        "BUILD_MAX_TOKENS": 16000,
        "MAX_BUILD_TURNS": 90,
        "MAX_BUILD_TOKENS_TOTAL": 2_000_000,
        "MAX_CONCURRENT_BUILDS": 2,
        "MAX_FILES": 150,
        "MAX_FILE_BYTES": 250_000,
        "COMPACT_CHARS": 350_000,
        "RETENTION_DAYS": 0,
        "LOG_LEVEL": "INFO",
        "DATA_DIR": Path("/data"),
        "FRONTEND_DIR": Path("/srv/frontend"),
        "FDE_FAKE_LLM": "",
    }
    for name in [*expected, *PRICES]:
        monkeypatch.delenv(name, raising=False)
    config.reload()
    assert {name: getattr(config, name) for name in expected} == expected
    assert config.prices() is None


def test_invalid_int_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("MAX_FILES", "beaucoup")
    monkeypatch.setenv("MAX_BUILD_TURNS", "12")
    config.reload()
    assert config.MAX_FILES == 150
    assert config.MAX_BUILD_TURNS == 12


def test_prices_need_four_numbers(monkeypatch):
    for value, name in enumerate(PRICES, start=1):
        monkeypatch.setenv(name, str(value))
    config.reload()
    assert config.prices() == {"input": 1.0, "output": 2.0, "cache_read": 3.0, "cache_write": 4.0}
    for bad in ("", "abc", "nan"):
        monkeypatch.setenv(PRICES[2], bad)
        config.reload()
        assert config.prices() is None


def test_log_line_is_json(capsys, restore_logging):
    logging_setup.setup_logging()
    logging_setup.log(logging.getLogger("t"), "session.created", session_id="abc")
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["msg"] == "session.created"
    assert line["level"] == "INFO"
    assert line["logger"] == "t"
    assert line["session_id"] == "abc"
    assert line["ts"].endswith("+00:00")


def test_invalid_int_is_logged_as_warning(monkeypatch, capsys, restore_logging):
    monkeypatch.setenv("MAX_FILES", "beaucoup")
    config.reload()
    logging_setup.setup_logging()
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert (line["level"], line["variable"]) == ("WARNING", "MAX_FILES")


def test_log_level_and_exception(monkeypatch, capsys, restore_logging):
    monkeypatch.setattr(config, "LOG_LEVEL", "ERROR")
    logging_setup.setup_logging()
    logger = logging.getLogger("t")
    logging_setup.log(logger, "ignoré")
    try:
        raise KeyError("x")
    except KeyError:
        logging_setup.log(logger, "build.error", level=logging.ERROR, exc_info=True)
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    assert "KeyError" in json.loads(lines[0])["trace"]
