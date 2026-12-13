"""Règles V18 à V22 : agents qui exécutent du code non fiable."""

import pytest
from test_validator import errors, put, write_dossier

from app import untrusted_rules
from app.untrusted_rules import executes_code, v22_redos

RUNNER = (
    "import subprocess\n\n\ndef run(path):\n"
    '    return subprocess.run(["claude", "-p", "corrige"], cwd=path, check=False)\n'
)
COMPOSE_BAD = """services:
  app:
    build: .
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    read_only: true
  sandbox:
    build: ./sandbox
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    read_only: true
    env_file: .env
    environment:
      ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY}
"""
COMPOSE_OK = """services:
  app:
    build: .
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    read_only: true
  sandbox:
    build: ./sandbox
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    read_only: true
    mem_limit: 512m
    pids_limit: 128
"""


def code_dossier(tmp_path, level="equipe", compose=COMPOSE_BAD):
    write_dossier(tmp_path, level)
    put(tmp_path, "app/runner.py", RUNNER)
    put(tmp_path, "docker-compose.yml", compose)
    return tmp_path


def messages(folder, level="equipe"):
    return [
        e for e in errors(folder, level) if "docker-compose" in e or "exécute du code" in e or "ReDoS" in e
    ]


def test_v18_limites_manquantes(tmp_path):
    out = messages(code_dossier(tmp_path))
    assert any("service sandbox : limite manquante (mem_limit)" in e for e in out)
    assert any("service sandbox : limite manquante (pids_limit)" in e for e in out)
    assert not any("service app" in e for e in out)


def test_v18_corrige_passe(tmp_path):
    out = messages(code_dossier(tmp_path, compose=COMPOSE_OK))
    assert out == [] or all("tests d'intégration" in e or "analyse des menaces" in e for e in out)
    assert not any("limite manquante" in e for e in out)


def test_v18_limites_via_deploy(tmp_path):
    compose = COMPOSE_OK.replace(
        "    mem_limit: 512m\n    pids_limit: 128\n",
        "    deploy:\n      resources:\n        limits:\n          memory: 512m\n          pids: 128\n",
    )
    assert not any("limite manquante" in e for e in errors(code_dossier(tmp_path, compose=compose), "equipe"))


def test_v19_secret_vers_le_bac_a_sable(tmp_path):
    out = messages(code_dossier(tmp_path))
    assert any("service sandbox : `env_file`" in e for e in out)
    assert any("la variable ANTHROPIC_API_KEY (secret)" in e for e in out)
    assert not any("service app : `env_file`" in e for e in out)


def test_v19_corrige_passe(tmp_path):
    assert not any("secret" in e for e in messages(code_dossier(tmp_path, compose=COMPOSE_OK)))


def test_v21_preuves_manquantes_puis_fournies(tmp_path):
    folder = code_dossier(tmp_path, compose=COMPOSE_OK)
    out = errors(folder, "equipe")
    assert any("tests d'intégration en conteneur" in e for e in out)
    assert any("analyse des menaces" in e for e in out)
    put(folder, "tests/integration/test_isolation.py", '"""Preuve."""\n')
    put(folder, "docs/10-analyse-des-menaces.md", "# Menaces\n")
    out = errors(folder, "equipe")
    assert not any("tests d'intégration en conteneur" in e or "analyse des menaces" in e for e in out)


def test_v20_images_non_epinglees_en_production(tmp_path):
    write_dossier(tmp_path, "production")
    put(tmp_path, "Dockerfile", "FROM python:3.12-slim AS build\nFROM build AS final\nFROM scratch\n")
    out = errors(tmp_path, "production")
    assert [e for e in out if "digest" in e] == [
        "Dockerfile : image de base `python:3.12-slim` non épinglée par digest "
        "(@sha256:…) pour le niveau production"
    ]
    put(tmp_path, "Dockerfile", "FROM python:3.12-slim@sha256:" + "a" * 64 + "\n")
    assert not any("digest" in e for e in errors(tmp_path, "production"))
    assert not any(
        "digest" in e
        for e in (put(tmp_path, "Dockerfile", "FROM python:3.12\n"), errors(tmp_path, "equipe"))[1]
    )


def test_v22_regex_exponentielle(tmp_path):
    write_dossier(tmp_path, "poc")
    code = 'import re\nimport anthropic\n\nPAT = re.compile(r"(\\s*\\w+\\s*)+$")\n'
    put(tmp_path, "app/parse.py", code)
    out = [e for e in errors(tmp_path) if "ReDoS" in e]
    assert len(out) == 1 and out[0].startswith("app/parse.py ligne 4")
    put(tmp_path, "app/parse.py", 'import re\nimport anthropic\n\nPAT = re.compile(r"^\\s*(\\w+)\\s*$")\n')
    assert not any("ReDoS" in e for e in errors(tmp_path))


def test_dossier_sans_execution_de_code_aucune_alerte(tmp_path):
    for level in ("poc", "equipe", "production"):
        folder = tmp_path / level
        write_dossier(folder, level)
        put(folder, "app/main.py", "import subprocess\nsubprocess.run(['echo', 'x'])\n")
        put(folder, "docker-compose.yml", "services:\n  app:\n    build: .\n")
        new = [
            e for e in errors(folder, level) if any(k in e for k in ("limite manquante", "digest", "ReDoS"))
        ]
        assert new == []
        assert not any("exécute du code" in e for e in errors(folder, level))


@pytest.mark.parametrize(
    "path, code",
    [
        ("app/agent.py", "from claude_agent_sdk import ClaudeSDKClient\n"),
        ("app/agent.py", "import claude_agent_sdk\n"),
        ("app/agent.ts", 'import { query } from "@anthropic-ai/claude-agent-sdk";\n'),
    ],
)
def test_sdk_de_sous_agent_suffit(tmp_path, path, code):
    write_dossier(tmp_path, "equipe")
    put(tmp_path, path, code)
    put(tmp_path, "docker-compose.yml", COMPOSE_BAD)
    out = messages(tmp_path)
    assert any("limite manquante (mem_limit)" in e for e in out)
    assert any("`env_file`" in e for e in out)
    assert any("analyse des menaces" in e for e in out)


@pytest.mark.parametrize(
    "path, code",
    [
        ("sandbox/run.sh", 'git clone "$REPO" repo\ncd repo && npm ci\n'),
        ("sandbox/run.sh", 'claude -p "$(cat /task)"\n'),
        ("scripts/agent.sh", 'git clone "$REPO" repo\nnpm ci\nclaude -p corrige\n'),
        ("scripts/agent.py", RUNNER),
    ],
)
def test_script_qui_execute_du_code_non_fiable(path, code):
    assert executes_code({path: code})


@pytest.mark.parametrize(
    "path, code",
    [
        ("scripts/check.py", 'import subprocess\nsubprocess.run(["pytest", "-q"], check=True)\n'),
        ("scripts/check.sh", "pytest -q\n"),
        ("scripts/setup.sh", "npm ci\nnpm test\n"),
        ("scripts/note.sh", "# ne jamais lancer claude -p ici\necho ok\n"),
        ("app/doc.py", '"""Sans claude_agent_sdk."""\n'),
    ],
)
def test_outil_de_developpement_non_classe(path, code):
    assert not executes_code({path: code})


def redos(pattern):
    return v22_redos({"app/p.py": f"import re\nimport anthropic\nP = re.compile({pattern!r})\n"}, "poc")


@pytest.mark.parametrize(
    "pattern",
    [
        r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        r"\d+(?:\.\d+)*",
        r"(?:/\w+)+",
        r"^[a-z]+(_[a-z]+)*$",
        r"(?:,\s*\d+)*",
        r"^(?:\n[^\n]+)*$",
        r"^(?:\n\d+)*$",
        r"^(?:\t\w+)*$",
    ],
)
def test_v22_separateur_obligatoire_sans_alerte(pattern):
    assert redos(pattern) == []


@pytest.mark.parametrize(
    "pattern",
    [
        r"(a+)+",
        r"(\s*\w+\s*)+",
        r"(?:_\w+)+$",
        r"(?:,.*)+",
        r"(?:-?\d+)+",
        r"(?:a+|-\d+)+",
        r"(?:/\w+)+(a+)+",
        r"(?:\n\s+)+",
    ],
)
def test_v22_motif_exponentiel_signale(pattern):
    assert len(redos(pattern)) == 1


def test_v18_malformed_deploy_does_not_crash():
    compose = (
        "services:\n  runner:\n    build: .\n    deploy: x\n"
        "  code-worker:\n    build: .\n    deploy:\n      resources: [1]\n"
    )
    files = {
        "docker-compose.yml": compose,
        "app/a.py": 'import subprocess\nsubprocess.run(["claude", "-p"])\n',
    }
    errors = untrusted_rules.v18_resource_limits(files, "equipe")
    assert len(errors) == 4 and {e.split(" : ")[0] for e in errors} == {
        "docker-compose.yml, service runner",
        "docker-compose.yml, service code-worker",
    }


@pytest.mark.parametrize(
    ("path", "accepted"),
    [
        ("tests/integration/test_secrets.py", True),
        ("tests/integration/run.sh", True),
        ("tests/integration/README.md", False),
        ("scripts/test_isolation.sh", True),
        ("tests/test_secrets.py", False),
    ],
)
def test_v21_integration_tests_location(path, accepted):
    files = {
        path: "x",
        "docs/10-analyse-des-menaces.md": "x",
        "app/a.py": 'import subprocess\nsubprocess.run(["claude", "-p"])\n',
    }
    assert (untrusted_rules.v21_isolation_proofs(files, "equipe") == []) is accepted
