"""docs/securite.md : chaque menace M1 à M11 a une preuve qui existe vraiment."""

import logging
import re
from pathlib import Path

from app import config
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "securite.md"
TEST_REF = re.compile(r"`(tests/[\w/]+\.py)::(\w+)`")
EXTRACT_REF = re.compile(r"`([^`]+)` contient `([^`]+)`")


def threat_rows() -> dict[str, str]:
    lines = DOC.read_text(encoding="utf-8").splitlines()
    return {m[1]: line for line in lines if (m := re.match(r"\| (M\d+) \|", line))}


def test_every_threat_has_a_proof():
    rows = threat_rows()
    assert list(rows) == [f"M{n}" for n in range(1, 12)]
    for threat, row in rows.items():
        assert TEST_REF.search(row) or EXTRACT_REF.search(row), threat


def test_cited_proofs_exist():
    text = DOC.read_text(encoding="utf-8")
    for path, name in TEST_REF.findall(text):
        source = (ROOT / path).read_text(encoding="utf-8")
        assert re.search(rf"^(async )?def {name}\(", source, re.M), f"{path}::{name}"
    for path, extract in EXTRACT_REF.findall(text):
        assert extract in (ROOT / path).read_text(encoding="utf-8"), f"{path} : {extract}"


async def test_startup_warns_without_password(monkeypatch, caplog):
    monkeypatch.setattr("app.main.setup_logging", lambda: None)
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "FDE_FAKE_LLM", "")
    for password, expected in (("", True), ("secret", False)):
        monkeypatch.setattr(config, "ACCESS_PASSWORD", password)
        caplog.clear()
        app = create_app()
        with caplog.at_level(logging.WARNING):
            async with app.router.lifespan_context(app):
                pass
        assert ("app.no_password" in caplog.messages) is expected
