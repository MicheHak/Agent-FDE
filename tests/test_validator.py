import json
import re
from pathlib import Path

import pytest
import yaml

from app import blueprints, fake_llm, storage, tools
from app.fake_llm import demo_dossier_files

PROCESS = "docs/02-process-mapping.md"
ARCHI = "docs/03-architecture.md"


def write_dossier(folder, level):
    for path, content in demo_dossier_files(level).items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


@pytest.fixture
def dossier(tmp_path):
    folder = tmp_path / "dossier"
    write_dossier(folder, "poc")
    return folder


def put(folder, path, content):
    target = folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def append(folder, path, content):
    put(folder, path, (folder / path).read_text(encoding="utf-8") + content)


def errors(folder, level="poc"):
    return blueprints.validate(folder, level)


def mermaid(*lines):
    return "\n```mermaid\n" + "".join(f"{line}\n" for line in lines) + "```\n"


AGENT_DEF = "  classDef agent fill:#f1ebfe,stroke:#7c3aed"
LEGEND = "\n**Légende** : hexagone = action de l'agent.\n"
SECTIONS = "\n## Modèle de données\n\n## Interfaces\n\n## Décisions\n"
GUARD = '  G@{ shape: trap-t, label: "Filtrer" }\n  G:::guard --> A'
CHECK = '  C@{ shape: trap-b, label: "Contrôler" }\n  A --> C:::check'
CONTROL_DEFS = ("  classDef guard fill:#ffe4e6", "  classDef check fill:#eef7d2")


def styled(kind="flowchart LR", *lines):
    """Flowchart conforme à la grammaire (V17), suivi de sa légende."""
    return mermaid(kind, '  A{{"Agir"}}:::agent --> B', *lines, AGENT_DEF) + LEGEND


# Fin d'un docs/03 conforme : schéma avec les deux contrôles (V25), puis sections de conception (V23).
DESIGN = styled("flowchart TD", GUARD, CHECK, *CONTROL_DEFS) + SECTIONS


def cases(*ids):
    return "".join(json.dumps({"id": i, "input": "x", "expected_behavior": "y"}) + "\n" for i in ids)


@pytest.mark.parametrize("level", ["poc", "equipe", "production"])
def test_demo_dossier_is_valid(tmp_path, level):
    assert sorted(demo_dossier_files(level)) == sorted(blueprints.required_files(level))
    write_dossier(tmp_path / level, level)
    assert errors(tmp_path / level, level) == []


@pytest.mark.parametrize("content", [None, " \n\t\n"])
def test_v1_missing_or_blank(dossier, content):
    if content is None:
        (dossier / "Makefile").unlink()
    else:
        put(dossier, "Makefile", content)
    assert errors(dossier) == ["Fichier obligatoire manquant ou vide : Makefile"]


def test_not_utf8(dossier):
    (dossier / "notes.txt").write_bytes(b"\xff\xfe")
    assert errors(dossier) == ["notes.txt : fichier non lisible en UTF-8"]


def test_v2_single_diagram(dossier):
    put(dossier, PROCESS, "# P\n" + styled())
    assert errors(dossier) == [f"{PROCESS} doit contenir les diagrammes as-is et to-be en Mermaid"]


def test_v3_no_sequence_diagram(dossier):
    put(dossier, ARCHI, styled("flowchart TD") + styled("flowchart TD") + DESIGN)
    assert errors(dossier) == [f"{ARCHI} doit contenir un schéma d'architecture et un diagramme de séquence"]


def test_v4_api_key_not_declared(dossier):
    put(dossier, ".env.example", "ANTHROPIC_MODEL=x\n# ANTHROPIC_API_KEY=\n")
    assert errors(dossier) == [".env.example doit déclarer ANTHROPIC_API_KEY"]


@pytest.mark.parametrize(
    "secret",
    [
        "sk-ant-" + "a" * 20,
        "AKIA" + "A" * 16,
        "-----BEGIN RSA " + "PRIVATE KEY-----",
        "xoxb-" + "1" * 10,
        "ghp_" + "a" * 30,
    ],
)
def test_v5_secret(dossier, secret):
    append(dossier, "docs/01-cadrage.md", f"{secret}\n")
    assert errors(dossier) == [
        "Secret probable dans docs/01-cadrage.md : remplace-le par une variable d'environnement"
    ]


@pytest.mark.parametrize("path", [".env.local", "app/.env"])
def test_v6_env_file(dossier, path):
    put(dossier, path, "A=1\n")
    assert errors(dossier) == [f"Le dossier ne doit pas contenir de fichier {path}"]


@pytest.mark.parametrize(
    ("last_line", "message"),
    [
        ("{oups", "ligne 10 : JSON invalide"),
        ("[1]", "ligne 10 : JSON invalide"),
        ('{"input": "x", "expected_behavior": "y"}', "ligne 10 : champ id manquant"),
        ('{"id": "z", "input": "x"}', "ligne 10 : champ expected_behavior manquant"),
        (cases("c1").strip(), ": identifiant en double (c1)"),
    ],
)
def test_v7_bad_line(dossier, last_line, message):
    put(dossier, "evals/dataset.jsonl", cases(*(f"c{n}" for n in range(1, 10))) + last_line + "\n")
    assert errors(dossier) == [f"evals/dataset.jsonl {message}"]


def test_v7_not_enough_cases(dossier):
    put(dossier, "evals/dataset.jsonl", cases(*range(9)) + "\n")
    assert errors(dossier) == ["evals/dataset.jsonl : 9 cas, minimum 10 pour le niveau poc"]


def test_v7_redteam(tmp_path):
    write_dossier(tmp_path / "p", "production")
    put(tmp_path / "p", "evals/redteam.jsonl", cases(*range(14)))
    assert errors(tmp_path / "p", "production") == [
        "evals/redteam.jsonl : 14 cas, minimum 15 pour le niveau production"
    ]


@pytest.mark.parametrize("source", ["x = 1\ndef (:\n", "x = 1\n\x00\n"])
def test_v8_syntax_error(dossier, source):
    put(dossier, "app/x.py", source)
    [message] = errors(dossier)
    assert message.startswith("Erreur de syntaxe Python dans app/x.py ligne ")


@pytest.mark.parametrize("path", ["ci.yaml", "docker-compose.yml"])
def test_v9_invalid_yaml(dossier, path):
    put(dossier, path, "services: [\n")
    [message] = errors(dossier)
    assert message.startswith(f"{path} : YAML invalide (") and "\n" not in message


@pytest.mark.parametrize("content", ["version: '3'\n", "services: {}\n", "- a\n"])
def test_v9_compose_without_services(dossier, content):
    put(dossier, "docker-compose.yml", content)
    assert errors(dossier) == ["docker-compose.yml doit définir au moins un service"]


def test_v9_invalid_json(dossier):
    put(dossier, "data.json", "{")
    [message] = errors(dossier)
    assert message.startswith("data.json : JSON invalide (")


@pytest.mark.parametrize(
    ("path", "content"),
    [
        ("docker-compose.yml", "services:\n  app:\n    image: ${NEW_VAR:-x}\n"),
        ("app/x.py", 'import os\nos.getenv("NEW_VAR")\n'),
        ("app/x.py", "import os\nos.environ.get( 'NEW_VAR', '')\n"),
        ("scripts/x.py", 'import os\nos.environ["NEW_VAR"]\n'),
    ],
)
def test_v10_undeclared_variable(dossier, path, content):
    put(dossier, path, content)
    assert errors(dossier) == [f"Variable NEW_VAR utilisée dans {path} mais absente de .env.example"]


def test_v10_commented_declaration_and_ignored(dossier):
    append(dossier, ".env.example", "  # OTHER=1\n")
    put(dossier, "app/x.py", 'import os\nos.getenv("OTHER")\nos.getenv("PATH")\n')
    assert errors(dossier) == []


@pytest.mark.parametrize("line", ["# TODO", "# FIXME plus tard", "...", "raise NotImplementedError()"])
def test_v11_incomplete_code(dossier, line):
    put(dossier, "app/sub/x.py", f"def f():\n    {line}\n    return 1\n")
    assert errors(dossier) == ["Code incomplet dans app/sub/x.py ligne 2"]


def test_v11_only_in_app(dossier):
    put(dossier, "scripts/x.py", "# TODO\n")
    assert errors(dossier) == []


def test_v12_readme_without_compose(dossier):
    put(dossier, "README.md", "# Projet\n")
    assert errors(dossier) == ["README.md doit expliquer le déploiement avec docker compose"]


@pytest.mark.parametrize(
    ("lines", "problem"),
    [
        (["", "  "], "diagramme vide"),
        (["organigramme TD"], "type de diagramme inconnu (organigramme TD)"),
        (["flowchart LR", "subgraph A", "x-->y"], "subgraph non fermé"),
        (["sequenceDiagram", 'A->>B: "salut'], "guillemets non fermés ligne 2"),
        (["flowchart LR", "A[Début --> B"], "crochets ou parenthèses non fermés ligne 2"),
        (["graph TD", "A(x --> B{y}"], "crochets ou parenthèses non fermés ligne 2"),
    ],
)
def test_v13_mermaid(dossier, lines, problem):
    put(dossier, "docs/extra.md", mermaid("flowchart LR", 'A["(ok ["] --> B') + mermaid(*lines))
    assert errors(dossier) == [f"docs/extra.md, diagramme 2 : {problem}"]


def test_v17_styled_diagram_with_zoom_is_valid(dossier):
    zoom = styled("flowchart TD", "  %% zoom: A")
    put(dossier, ARCHI, styled("flowchart TD") + zoom + mermaid("sequenceDiagram", "A->>B: x") + DESIGN)
    assert errors(dossier) == []


def flow(*lines):
    return mermaid("flowchart TD", *lines)


@pytest.mark.parametrize(
    ("diagram", "problem"),
    [
        (flow("  A --> B") + LEGEND, "aucune forme de la grammaire (:::agent, :::db…)"),
        (flow("  A{{x}}:::agent --> B[(y)]:::db", AGENT_DEF) + LEGEND, "couleurs manquantes (classDef db)"),
        (flow("  A:::joli", "  class A agent", AGENT_DEF) + LEGEND, "style inconnu (joli)"),
        (flow("  A:::agent", AGENT_DEF) + "\nTexte.\n", "légende manquante sous le diagramme"),
    ],
)
def test_v17_grammar(dossier, diagram, problem):
    put(dossier, ARCHI, diagram + mermaid("sequenceDiagram", "A->>B: x") + DESIGN)
    assert errors(dossier) == [f"{ARCHI}, diagramme 1 : {problem}"]


@pytest.mark.parametrize(
    ("zoom", "problem"),
    [
        (["flowchart LR", "  %% zoom: Z", "  Q-->R"], "zoom vers une forme absente (Z)"),
        (["sequenceDiagram", "  %% zoom: A", "  A->>B: x"], "un zoom doit être un flowchart"),
    ],
)
def test_v17_zoom_in_any_markdown(dossier, zoom, problem):
    put(dossier, "docs/extra.md", mermaid("flowchart LR", "  A --> B") + mermaid(*zoom))
    assert errors(dossier) == [f"docs/extra.md, diagramme 2 : {problem}"]


def test_v17_zoom_without_parent(dossier):
    put(dossier, "docs/extra.md", mermaid("flowchart LR", "  %% zoom: A", "  A-->B"))
    assert errors(dossier) == ["docs/extra.md, diagramme 1 : zoom vers une forme absente (A)"]


def test_all_errors_in_rule_order(dossier):
    (dossier / "Makefile").unlink()
    put(dossier, "README.md", "# P\n")
    assert errors(dossier) == [
        "Fichier obligatoire manquant ou vide : Makefile",
        "README.md doit expliquer le déploiement avec docker compose",
    ]


def test_finalize_rejected_then_accepted():
    session = storage.new_session()
    session["level"] = "poc"
    text, is_error, done = tools.execute(session, "finalize", {})
    lines = text.split("\n")
    assert is_error and not done
    assert lines[0] == "Le dossier n'est pas encore conforme :"
    total = len(blueprints.validate(storage.out_dir(session["id"]), "poc"))
    assert total == 26  # dossier vide : une erreur V1 par fichier
    assert len(lines) == 27
    assert session["events"][-1]["type"] == "note"
    assert session["events"][-1]["text"] == "Validation refusée : 26 points à corriger"
    for path, content in demo_dossier_files("poc").items():
        tools.execute(session, "write_file", {"path": path, "content": content})
    assert tools.execute(session, "finalize", {}) == ("Dossier validé.", False, True)


def test_finalize_truncates_error_list():
    session = storage.new_session()
    session["level"] = "production"
    lines = tools.execute(session, "finalize", {})[0].split("\n")
    assert len(lines) == 32 and lines[-1] == "… et 11 autres"


# --- V14 à V16 : durcissement du dossier généré ---

SOFT_COMPOSE = "services:\n  app:\n    build: .\n    restart: unless-stopped\n"
HARD_COMPOSE = (
    "services:\n  app:\n    build: .\n    read_only: true\n    cap_drop: [ALL]\n"
    "    security_opt:\n      - no-new-privileges:true\n"
)


@pytest.fixture
def equipe(tmp_path):
    folder = tmp_path / "equipe"
    write_dossier(folder, "equipe")
    return folder


def test_v14_compose_hardened(equipe):
    put(equipe, "docker-compose.yml", SOFT_COMPOSE)
    assert errors(equipe, "equipe") == [
        "docker-compose.yml, service app : durcissement manquant (cap_drop: [ALL]) pour le niveau equipe",
        "docker-compose.yml, service app : durcissement manquant "
        "(security_opt: [no-new-privileges:true]) pour le niveau equipe",
        "docker-compose.yml, service app : durcissement manquant (read_only: true) pour le niveau equipe",
    ]
    put(equipe, "docker-compose.yml", HARD_COMPOSE)
    assert errors(equipe, "equipe") == []


def test_v14_not_required_for_poc(dossier):
    put(dossier, "docker-compose.yml", SOFT_COMPOSE)
    assert errors(dossier) == []


def test_v15_runbook_events(equipe):
    append(equipe, "app/agent.py", 'log.info("run_started")\n')
    runbook = "# Runbook\n\nCherche `run_started`, `run_failed`, `app.log`, `MY_VAR`.\n"
    put(equipe, "docs/08-runbook.md", runbook)
    assert errors(equipe, "equipe") == [
        "docs/08-runbook.md cite l'événement `run_failed` qui n'existe dans aucun fichier de app/ : "
        "aligne le runbook sur le code (ou ajoute l'événement au code)"
    ]
    append(equipe, "app/agent.py", 'log.error("run_failed")\n')
    assert errors(equipe, "equipe") == []


def test_v16_risky_tools(equipe):
    put(equipe, "app/sub.py", 'ALLOWED = ["Read", "Bash(cat:*)", "WebFetch"]\n')
    got = errors(equipe, "equipe")
    assert [e.split(" : ")[0] for e in got] == ["app/sub.py ligne 1"]
    assert "Bash(cat:*)" in got[0]
    put(equipe, "app/sub.py", 'ALLOWED = ["Read"]\n')
    assert errors(equipe, "equipe") == []
    put(equipe, "app/sub.py", 'ALLOWED = ["WebFetch"]  # signalé : hôtes filtrés\n')
    assert errors(equipe, "equipe") == []
    # Listes d'interdits et documentation qui proscrit l'outil : pas de faux positif.
    put(equipe, "app/sub.py", 'disallowed_tools = ["Bash(cat:*)", "WebFetch"]\n')
    assert errors(equipe, "equipe") == []
    multi = 'disallowed_tools = [\n    "Bash(cat:*)",\n    "WebFetch",\n]\nALLOWED = ["Read"]\n'
    put(equipe, "app/sub.py", multi)
    assert errors(equipe, "equipe") == []
    put(equipe, "app/sub.py", 'ALLOWED = ["Read"]\n')
    put(equipe, "docs/09-securite.md", "Jamais `Bash(cat:*)` ni WebFetch pour un sous-agent.\n")
    assert errors(equipe, "equipe") == []


def test_v16_multiline_deny_lists(equipe):
    py = (
        "class S:\n    disallowed_tools: str = (\n"
        '        "Bash(git push:*),"\n'
        '        "Bash(curl:*),Bash(wget:*),WebFetch,WebSearch"\n    )\n'
        'ALLOWED = ["Read"]\n'
    )
    put(equipe, "app/sub.py", py)
    assert errors(equipe, "equipe") == []
    put(equipe, "app/sub.py", "x = 1\n")
    put(equipe, "app/limits.env", "DISALLOWED_TOOLS=Bash(curl:*),WebFetch\n")
    assert errors(equipe, "equipe") == []
    put(equipe, "app/limits.env", "DISALLOWED_TOOLS=Bash(curl:*),\\\n  WebFetch\n")
    assert errors(equipe, "equipe") == []
    put(equipe, "app/conf.yml", "denied_tools:\n  - Bash(curl:*)\n  - WebFetch\nallowed:\n  - Read\n")
    assert errors(equipe, "equipe") == []
    allowed = 'allowed_tools = (\n    "Read",\n    "Bash(cat:*)",\n)\n'
    put(equipe, "app/sub.py", allowed)
    got = errors(equipe, "equipe")
    assert [e.split(" : ")[0] for e in got] == ["app/sub.py ligne 3"]
    put(equipe, "app/sub.py", 'allowed_tools = (\n    "Bash(cat:*)",  # signalé\n)\n')
    assert errors(equipe, "equipe") == []
    put(equipe, "app/sub.py", 'ALLOWED = ["Bash(npm:*)", "Bash(yarn:*)"]\n')
    assert len(errors(equipe, "equipe")) == 1
    # Appel multi-lignes : la liste d'autorisés qui suit des interdits reste vue.
    call = 'o = Opts(disallowed_tools=DENY,\n    allowed_tools=["Bash(cat:*)"],\n)\n'
    put(equipe, "app/sub.py", call)
    assert [e.split(" : ")[0] for e in errors(equipe, "equipe")] == ["app/sub.py ligne 2"]
    # Assertions et commentaires hors liste d'autorisés : rien à signaler.
    put(equipe, "app/sub.py", 'assert "WebFetch" not in options.allowed_tools\n# WebFetch exclu\n')
    assert errors(equipe, "equipe") == []
    # Options de ligne de commande (script shell).
    # Un .sh qui lance `claude -p` exécute du code : le dossier doit aussi satisfaire V18 et V21.
    compose = yaml.safe_load((equipe / "docker-compose.yml").read_text(encoding="utf-8"))
    for service in compose["services"].values():
        service.update(mem_limit="512m", pids_limit=128)
    put(equipe, "docker-compose.yml", yaml.safe_dump(compose))
    put(equipe, "tests/integration/test_isolation.py", '"""Preuve."""\n')
    put(equipe, "docs/10-analyse-des-menaces.md", "# Menaces\n")
    for opt in ('--allowedTools "Bash(cat:*)"', "--allowed-tools Bash(curl:*)", "--allowedTools=WebFetch"):
        put(equipe, "app/run.sh", f"claude -p {opt}\n")
        assert [e.split(" : ")[0] for e in errors(equipe, "equipe")] == ["app/run.sh ligne 1"], opt
    for opt in ('--disallowedTools "Bash(curl:*)"', "--disallowed-tools Bash(curl:*)"):
        put(equipe, "app/run.sh", f"claude -p {opt}\n")
        assert errors(equipe, "equipe") == [], opt


def test_finalize_refuses_soft_compose_then_accepts():
    session = storage.new_session()
    session["level"] = "equipe"
    for path, content in demo_dossier_files("equipe").items():
        if path == "docker-compose.yml":
            content = SOFT_COMPOSE
        tools.execute(session, "write_file", {"path": path, "content": content})
    text, is_error, done = tools.execute(session, "finalize", {})
    assert is_error and not done and "read_only: true" in text
    tools.execute(session, "write_file", {"path": "docker-compose.yml", "content": HARD_COMPOSE})
    assert tools.execute(session, "finalize", {}) == ("Dossier validé.", False, True)


def test_v23_system_design_by_level(dossier):
    put(dossier, ARCHI, styled("flowchart TD") + mermaid("sequenceDiagram", "A->>B: x") + DESIGN)
    assert errors(dossier) == []
    message = f"{ARCHI} : section de conception manquante ({{}}), voir « Conception du système »"
    assert blueprints._v23_system_design({ARCHI: DESIGN}, "equipe") == [
        message.format("« Exigences non fonctionnelles », « Dimensionnement et pannes »")
    ]
    assert (
        blueprints._v23_system_design(
            {ARCHI: DESIGN + "## Exigences non fonctionnelles\n## Pannes\n"}, "equipe"
        )
        == []
    )
    assert blueprints._v23_system_design(
        {ARCHI: DESIGN + "## Exigences non fonctionnelles\n## Pannes\n"}, "production"
    ) == [message.format("« Dimensionnement et pannes »")]
    assert blueprints._v23_system_design({ARCHI: "# Architecture\n"}, "poc") == [
        message.format("« Modèle de données », « Interfaces », « Décisions »")
    ]


OUTPUT_UNDEFINED = (
    "app/guardrails.py doit définir la fonction `validate_output` (def) : "
    "contrôle de la réponse de l'agent avant qu'elle parte"
)
OUTPUT_UNCALLED = (
    "`validate_output` (app/guardrails.py) n'est utilisée par aucun autre fichier de app/ : appelle-la "
    "directement dans le fichier qui reçoit la réponse du modèle (par ex. app/agent.py), avant qu'elle parte"
)
DEFINED = "def validate_output(text):\n    return []\n"


@pytest.mark.parametrize(
    ("guardrails", "agent", "expected"),
    [
        (DEFINED, "from app.guardrails import validate_output\nvalidate_output('x')\n", []),
        (DEFINED, "from app import guardrails\nguardrails.validate_output('x')\n", []),
        ("async " + DEFINED, "async def run():\n    await validate_output('x')\n", []),
        (
            "class Guard:\n    def validate_output(self, text):\n        return []\n",
            "g.validate_output(1)\n",
            [],
        ),
        (DEFINED, "from app.guardrails import validate_output as check\ncheck('x')\n", []),
        (DEFINED, "import asyncio\nasyncio.to_thread(validate_output, 'x')\n", []),
        (DEFINED, "run(output_check=validate_output)\n", []),
        (DEFINED, "from app.guardrails import validate_output as check\n", [OUTPUT_UNCALLED]),
        ("# def validate_output(text):\n", "validate_output('x')\n", [OUTPUT_UNDEFINED]),
        (DEFINED, "from app.guardrails import validate_output\n", [OUTPUT_UNCALLED]),
        (DEFINED, "# validate_output('x')\nNOTE = 'validate_output(x)'\n", [OUTPUT_UNCALLED]),
        # Appelée par les garde-fous eux-mêmes : rien ne prouve que la réponse y passe.
        (DEFINED + "validate_output('x')\n", "pass\n", [OUTPUT_UNCALLED]),
    ],
)
def test_v24_output_check(dossier, guardrails, agent, expected):
    put(dossier, "app/guardrails.py", guardrails)
    put(dossier, "app/agent.py", agent)
    assert errors(dossier) == expected


def test_v24_call_in_tests_does_not_count(dossier):
    put(dossier, "app/agent.py", "pass\n")
    put(dossier, "tests/test_guardrails.py", "validate_output('x')\n")
    assert errors(dossier) == [OUTPUT_UNCALLED]


def test_v24_leaves_missing_and_broken_files_to_other_rules(dossier):
    put(dossier, "app/agent.py", "def (\n")
    assert [e.split(" ligne ")[0] for e in errors(dossier)] == ["Erreur de syntaxe Python dans app/agent.py"]
    (dossier / "app/agent.py").write_bytes(b"\xff\xfe")
    assert errors(dossier) == ["app/agent.py : fichier non lisible en UTF-8"]
    (dossier / "app/guardrails.py").unlink()
    assert not any("validate_output" in e for e in errors(dossier))


NO_GUARD = f"{ARCHI} : le schéma d'architecture ne montre pas le garde-fou d'entrée (:::guard, hors zooms)"
NO_CHECK = f"{ARCHI} : le schéma d'architecture ne montre pas le contrôle de sortie (:::check, hors zooms)"


@pytest.mark.parametrize(
    ("diagrams", "expected"),
    [
        (styled("flowchart TD", GUARD, CHECK, *CONTROL_DEFS), []),
        (styled("flowchart TD", GUARD, CONTROL_DEFS[0]), [NO_CHECK]),
        (styled("flowchart TD", CHECK, CONTROL_DEFS[1]), [NO_GUARD]),
        # Des couleurs définies sans forme, ou des contrôles cachés dans un zoom, ne montrent rien.
        (styled("flowchart TD", *CONTROL_DEFS), [NO_GUARD, NO_CHECK]),
        (
            styled("flowchart TD") + styled("flowchart TD", "  %% zoom: A", GUARD, CHECK, *CONTROL_DEFS),
            [NO_GUARD, NO_CHECK],
        ),
    ],
)
def test_v25_controls_in_architecture_diagram(dossier, diagrams, expected):
    put(dossier, ARCHI, diagrams + mermaid("sequenceDiagram", "A->>B: x") + SECTIONS)
    assert errors(dossier) == expected


def test_diagram_palettes_are_identical():
    """Validateur, prompt, front et démonstration partagent les mêmes styles et couleurs."""
    root = Path(__file__).resolve().parents[1]
    prompt = (root / "backend/app/prompts/build-system.md").read_text(encoding="utf-8")
    front = (root / "frontend/app.js").read_text(encoding="utf-8")
    in_prompt = dict(re.findall(r"^  classDef (\w+) (fill:#\w+,stroke:#\w+)", prompt, re.MULTILINE))
    in_front = {
        kind: f"fill:{fill},stroke:{stroke}"
        for kind, fill, stroke in re.findall(r'^  (\w+): \["[^"]+", "(#\w+)", "(#\w+)"', front, re.MULTILINE)
    }
    assert set(in_prompt) == set(blueprints._GRAMMAR)
    assert in_front == in_prompt
    for kind, style in fake_llm._CLASSDEFS.items():
        assert style.startswith(in_prompt[kind]), kind


@pytest.mark.parametrize(
    ("script", "flagged"),
    [
        ('claude -p --allowedTools "Read" \\\n  --disallowedTools "Bash(curl:*) WebFetch"\n', []),
        ('claude -p \\\n  --allowedTools "Read Bash(cat:*)" \\\n  --disallowedTools "WebFetch"\n', [2]),
        ('claude -p --allowedTools "Read" \\\n  "Bash(cat:*)" \\\n  --model x\n', [2]),
        ('claude -p --allowedTools "Read" \\\n  --model x \\\n  "WebFetch"\n', []),
    ],
)
def test_v16_shell_backslash_continuation(script, flagged):
    got = blueprints._v16_risky_tools({"run.sh": script}, "equipe")
    assert [int(e.split(" ligne ")[1].split(" : ")[0]) for e in got] == flagged
