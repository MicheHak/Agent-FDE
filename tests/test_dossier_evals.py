"""Évaluation de dossier (X1 à X6) avec le faux client : aucun appel à l'API ni à Docker."""

import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

from app import config, llm
from app.fake_llm import FakeClient, demo_dossier_files, msg, text, tool

ROOT = Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location("dossier_evals", ROOT / "evals/run_dossier_evals.py")
evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evals)

SUMMARY = {"resume": "ok", "a_completer_par_le_client": [], "commandes_deploiement": []}


def _build_script(level: str) -> list:
    """Un finalize prématuré (rejeté), puis tous les fichiers et un finalize accepté."""
    writes = [tool("write_file", {"path": p, "content": c}) for p, c in demo_dossier_files(level).items()]
    return [msg(tool("finalize", SUMMARY)), msg(*writes, tool("finalize", SUMMARY))]


def _judge(note: int = 4):
    return msg(text(json.dumps({"notes": dict.fromkeys(evals.CRITERIA, note)})))


class FakeDocker:
    def __init__(self, state: str = "running", tests: tuple[int, str] = (0, "1 passed"), mermaid: int = 0):
        self.state, self.tests, self.mermaid = state, tests, mermaid
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], cwd: Path) -> tuple[int, str]:
        self.commands.append(command)
        if command[:2] == ["docker", "run"]:
            return self.mermaid, ""
        if "ps" in command:
            return 0, json.dumps({"State": self.state, "ExitCode": 0})
        if "pytest" in command:
            return self.tests
        if "build" in command:
            assert (cwd / ".env").read_bytes() == (cwd / ".env.example").read_bytes()
        return 0, ""

    def ran(self, *words: str) -> bool:
        return any(all(w in c for w in words) for c in self.commands)


@pytest.fixture
def docker(monkeypatch):
    fake = FakeDocker()
    monkeypatch.setattr(evals, "run_command", fake)
    monkeypatch.setattr(evals, "STARTUP_WAIT", 0)
    return fake


async def test_run_counts_rejections_and_keeps_zip_and_report(tmp_path, docker):
    data_dir, stream = config.DATA_DIR, llm.stream_message
    llm.set_client(FakeClient([*_build_script("poc"), _judge()]))

    report = await evals.run(["poc"], tmp_path, skip_docker=True)

    [result] = report["levels"]
    assert result["checks"] == {"X1": True, "X2": 1, "X3": None, "X4": None, "X5": None}
    assert result["tokens"] == report["tokens"] == 3 * 150
    assert report["summary"]["notes"]["securite"] == 4
    assert report["summary"]["verdict"] == "ÉCHEC"  # X3 et X5 non vérifiés
    assert docker.commands == []
    assert "docs/brief-valide.json" in zipfile.ZipFile(tmp_path / "poc.zip").namelist()
    assert "non exécuté" in (tmp_path / "report.md").read_text(encoding="utf-8")
    assert (config.DATA_DIR, llm.stream_message) == (data_dir, stream)


async def test_full_run_passes_when_docker_checks_pass(tmp_path, docker):
    llm.set_client(FakeClient([*_build_script("equipe"), _judge()]))

    report = await evals.run(["equipe"], tmp_path)

    checks = report["levels"][0]["checks"]
    assert (checks["X3"], checks["X4"], checks["X5"]) == (True, True, True)
    assert report["summary"]["verdict"] == "RÉUSSI"
    assert docker.ran("down", "-v")
    assert docker.ran("run", evals.MERMAID_IMAGE, "/data/1.mmd")


async def test_restarting_container_and_bad_diagram_fail(tmp_path, docker):
    docker.state, docker.mermaid = "restarting", 1
    llm.set_client(FakeClient([*_build_script("equipe"), _judge()]))

    report = await evals.run(["equipe"], tmp_path)

    result = report["levels"][0]
    assert (result["checks"]["X3"], result["checks"]["X5"]) == (False, False)
    assert result["failed_diagrams"][0] == "docs/02-process-mapping.md, diagramme 1"
    assert docker.ran("down", "-v")
    assert not docker.ran("pytest")
    assert report["summary"]["verdict"] == "ÉCHEC"


async def test_missing_pytest_is_not_a_failure_and_low_note_is(tmp_path, docker):
    docker.tests = (1, "/usr/bin/python: No module named pytest")
    llm.set_client(FakeClient([*_build_script("equipe"), _judge(3)]))

    report = await evals.run(["equipe"], tmp_path)

    assert report["levels"][0]["checks"]["X4"] is None
    assert report["summary"]["verdict"] == "ÉCHEC"


async def test_token_budget_stops_the_build_with_a_partial_report(tmp_path, docker):
    client = FakeClient([*_build_script("poc"), _judge()])
    llm.set_client(client)

    report = await evals.run(["poc", "equipe"], tmp_path, max_tokens_total=100)

    assert len(client.calls) == 1
    assert report["summary"] == {
        "verdict": "ÉCHEC",
        "complete": False,
        "notes": dict.fromkeys(evals.CRITERIA),
    }
    assert report["levels"] == []


def test_judge_material_truncates_and_follows_priority(tmp_path, monkeypatch):
    for name in ("zzz.txt", "README.md", "app/main.py", "docs/a.md"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("x" * 7000, encoding="utf-8")

    tree, content = evals.judge_material(tmp_path)

    assert "zzz.txt  7000" in tree
    order = [content.index(f'chemin="{n}"') for n in ("docs/a.md", "app/main.py", "README.md", "zzz.txt")]
    assert order == sorted(order)
    assert content.count("x" * 6000) == 4 and "x" * 6001 not in content
    monkeypatch.setattr(evals, "MAX_TOTAL_CHARS", 8000)
    assert len(evals.judge_material(tmp_path)[1]) == 8000


def test_main_refuses_to_run_without_key_or_with_unknown_level(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    assert evals.main([]) == 2
    with pytest.raises(SystemExit):
        evals.main(["--levels", "geant"])
