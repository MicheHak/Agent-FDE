"""Checklist de specs/13 dans PROGRESS.md : chaque ligne a sa preuve ou son écart."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ITEM = re.compile(r"^- \[([ x])\] (.+)$", re.M)
TEST_REF = re.compile(r"`(tests/[\w/]+\.py)(?:::(\w+))?`")


def checklist() -> list[tuple[str, str]]:
    progress = (ROOT / "PROGRESS.md").read_text(encoding="utf-8")
    match = re.search(r"^## Définition de fini$(.*?)(?=^## |\Z)", progress, re.M | re.S)
    assert match, "section « Définition de fini » absente"
    return ITEM.findall(match[1])


def test_every_line_of_the_spec_has_a_proof_or_a_gap():
    spec = (ROOT / "specs" / "13-definition-of-done.md").read_text(encoding="utf-8")
    items = checklist()
    labels = [re.split(r" — (?:Preuve|Écart) : ", text)[0] for _, text in items]
    assert labels == [text for _, text in ITEM.findall(spec)]
    for mark, text in items:
        expected = " — Preuve : " if mark == "x" else " — Écart : "
        assert expected in text, text


def test_cited_tests_exist():
    for _, text in checklist():
        for path, name in TEST_REF.findall(text):
            source = (ROOT / path).read_text(encoding="utf-8")
            if name:
                assert re.search(rf"^(async )?def {name}\(", source, re.M), f"{path}::{name}"


def test_log_events_of_spec_09_are_emitted():
    spec = (ROOT / "specs" / "09-observabilite-journalisation.md").read_text(encoding="utf-8")
    table = spec.split("### Événements à logger")[1].split("\n## ")[0]
    cells = [line.split("|")[1] for line in table.splitlines() if line.startswith("| `")]
    events = [name for cell in cells for name in re.findall(r"`([\w.]+)`", cell) if name != "msg"]
    assert len(events) == 18
    app = (ROOT / "backend" / "app").glob("*.py")
    source = "".join(path.read_text(encoding="utf-8") for path in app)
    assert [name for name in events if f'"{name}"' not in source] == []


def test_no_gap_blames_docker_once_step_9_is_done():
    progress = (ROOT / "PROGRESS.md").read_text(encoding="utf-8")
    assert re.search(r"^\| 9 \|.*\| \[x\] \|", progress, re.M)
    stale = re.compile(r"\(Docker\)|accès à Docker|jamais démarré|Caddy observée|faux `docker`")
    assert [text for mark, text in checklist() if mark == " " and stale.search(text)] == []
