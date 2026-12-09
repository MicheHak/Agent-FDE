"""Fichiers de déploiement : contrôles sans démon Docker."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml

from app import config

ROOT = Path(__file__).resolve().parents[1]


def _text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _code_lines(path: str) -> list[str]:
    lines = (line.rstrip() for line in _text(path).splitlines())
    return [line for line in lines if line and not line.lstrip().startswith("#")]


def test_dockerfile_matches_reference():
    assert _code_lines("backend/Dockerfile") == _code_lines("specs/reference/Dockerfile")


def test_compose_matches_reference():
    compose = yaml.safe_load(_text("docker-compose.yml"))
    assert compose == yaml.safe_load(_text("specs/reference/docker-compose.yml"))


def test_caddyfile_matches_reference():
    assert _code_lines("Caddyfile") == _code_lines("specs/reference/Caddyfile")


def test_env_example_lists_every_variable():
    pairs = dict(line.split("=", 1) for line in _code_lines(".env.example"))
    internal = {"DATA_DIR", "FRONTEND_DIR", "FDE_FAKE_LLM"}
    known = set(config._INT_DEFAULTS) | set(config._STR_DEFAULTS) | set(config._PRICE_VARS.values())
    assert set(pairs) == (known - internal) | {"DOMAIN"}
    assert {k for k, v in pairs.items() if v == "CHANGE_ME"} == {
        "ANTHROPIC_API_KEY",
        "ACCESS_PASSWORD",
        "DOMAIN",
    }
    for name, default in config._INT_DEFAULTS.items():
        assert pairs[name] == str(default), name


def test_local_env_files_are_ignored_by_git():
    def ignored(name: str) -> bool:
        cmd = ["git", "check-ignore", "-q", "--no-index", name]
        return subprocess.run(cmd, cwd=ROOT, check=False).returncode == 0

    assert ignored(".env") and ignored(".env.test") and ignored("backups/x.tgz")
    assert not ignored(".env.example")


def test_ci_workflow():
    workflow = yaml.safe_load(_text(".github/workflows/ci.yml"))
    # YAML 1.1 lit la clé « on » comme le booléen True.
    assert set(workflow[True]) == {"push", "pull_request"}
    jobs = workflow["jobs"]
    assert set(jobs) == {"test", "docker"}
    test_run = "\n".join(step.get("run", "") for step in jobs["test"]["steps"])
    for expected in ("backend/requirements.txt", "backend/requirements-dev.txt", "ruff check ."):
        assert expected in test_run
    assert re.search(r'pytest -m "not e2e" --cov --cov-fail-under=80', test_run)
    assert any(s.get("with", {}).get("python-version") == "3.12" for s in jobs["test"]["steps"])
    docker_run = "\n".join(step.get("run", "") for step in jobs["docker"]["steps"])
    assert "docker compose build" in docker_run
    assert "cp .env.example .env" in docker_run


def test_backup_script_archives_and_keeps_14(tmp_path):
    """Faux `docker` dans le PATH : seule la logique du script est exercée."""
    (tmp_path / "scripts").mkdir()
    script = tmp_path / "scripts" / "backup.sh"
    shutil.copy(ROOT / "scripts" / "backup.sh", script)
    assert os.access(ROOT / "scripts" / "backup.sh", os.X_OK)

    fake = tmp_path / "bin" / "docker"
    fake.parent.mkdir()
    fake.write_text(
        "#!/usr/bin/env bash\n"
        'if [ "$1" = compose ]; then echo app-id; exit 0; fi\n'
        'echo "$@" > docker-args\n'
        'for a in "$@"; do case "$a" in /backup/*) touch "backups/${a#/backup/}";; esac; done\n'
    )
    fake.chmod(0o755)

    backups = tmp_path / "backups"
    backups.mkdir()
    for i in range(20):
        old = backups / f"fde-data-2000{i:02d}.tgz"
        old.touch()
        os.utime(old, (1000 + i, 1000 + i))

    env = {**os.environ, "PATH": f"{fake.parent}:{os.environ['PATH']}"}
    result = subprocess.run([str(script)], env=env, capture_output=True, text=True, check=True)

    kept = sorted(p.name for p in backups.glob("fde-data-*.tgz"))
    assert len(kept) == 14
    assert "fde-data-200006.tgz" not in kept and "fde-data-200007.tgz" in kept
    new = kept[-1]
    assert f"backups/{new}" in result.stdout
    args = (tmp_path / "docker-args").read_text()
    assert "--volumes-from app-id" in args
    assert f"tar czf /backup/{new} -C /data ." in args
