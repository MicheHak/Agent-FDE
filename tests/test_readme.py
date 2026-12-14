"""README et CHANGELOG finaux (étape 13) : sections, variables, commandes, liens."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.fr.md").read_text(encoding="utf-8")
DEPLOY_SPEC = (ROOT / "specs" / "11-deploiement-vps.md").read_text(encoding="utf-8")
SECTIONS = [
    "Présentation",
    "Captures d'écran",
    "Installation",
    "Configuration",
    "Utilisation",
    "Exploitation",
    "Sécurité",
    "Données",
    "Coûts constatés",
    "Limites connues",
    "Développement",
]


def section(title: str) -> str:
    match = re.search(rf"^## {re.escape(title)}$(.*?)(?=^## |\Z)", README, re.M | re.S)
    assert match, f"section absente : {title}"
    return match[1]


def test_sections_in_order():
    assert re.findall(r"^## (.+)$", README, re.M) == SECTIONS
    for title in SECTIONS:
        assert section(title).strip(), title


def test_install_in_five_commands():
    block = re.search(r"```bash\n(.*?)```", section("Installation"), re.S)[1]
    assert re.findall(r"^# (\d)\.", block, re.M) == list("12345")
    commands = [line for line in block.splitlines() if line and not line.startswith("#")]
    assert len(commands) == 5
    assert commands[3] == "docker compose up -d --build"


def test_configuration_table_matches_env_example():
    rows = dict(re.findall(r"^\| `(\w+)` \| ([^|]*?) \|", section("Configuration"), re.M))
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    values = dict(re.findall(r"^(\w+)=(.*)$", env, re.M))
    assert set(rows) == set(values) | {"DATA_DIR", "FRONTEND_DIR", "FDE_FAKE_LLM"}
    for name, value in values.items():
        if value not in ("", "CHANGE_ME"):
            assert rows[name] == f"`{value}`", name


def test_operations_are_documented():
    text = section("Exploitation")
    restore = re.search(r"^\| Restauration \| `(.+)` \|$", DEPLOY_SPEC, re.M)[1]
    for command in (
        "docker compose logs -f app",
        "git pull && docker compose up -d --build",
        "./scripts/backup.sh",
        "15 3 * * *",
        restore,
        "/api/health",
    ):
        assert command in text, command


def test_data_costs_limits_and_development():
    assert "API Anthropic" in section("Données")
    assert "RETENTION_DAYS" in section("Données")
    costs = section("Coûts constatés")
    # les chiffres du README sont ceux des rapports archivés de l'étape 12
    for level, label, name in (
        ("poc", "POC", "dossier"),
        ("equipe", "Équipe", "dossier"),
        ("production", "Production", "dossier-production"),
    ):
        report = (ROOT / f"docs/evals/{name}-2026-12-08.md").read_text(encoding="utf-8")
        row = re.search(rf"^\| {level} \|.*\| (\d+) \| (\d+) \|$", report, re.M)
        tokens, seconds = (f"{int(value):,}".replace(",", " ") for value in row.groups())
        assert f"| {label} | {tokens} | {seconds} s" in costs, label
    interview = (ROOT / "docs/evals/entretien-2026-12-08.md").read_text(encoding="utf-8")
    total = int(re.search(r"^Tokens consommés : (\d+)$", interview, re.M)[1])
    assert f"{total:,} tokens".replace(",", " ") in costs
    limits = section("Limites connues")
    for word in ("worker", "multi-utilisateur", "import de documents", "estimation de coût"):
        assert word in limits, word
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    targets = re.findall(r"`make ([\w-]+)`", section("Développement"))
    assert {"demo", "test", "test-e2e", "eval-interview", "eval-dossiers"} <= set(targets)
    for target in targets:
        assert re.search(rf"^{target}:", makefile, re.M), target


def test_relative_links_exist():
    links = re.findall(r"\]\((?!https?:)([^)#]+)\)", README)
    assert any(link.startswith("docs/captures/") for link in links)
    for link in links:
        assert (ROOT / link).is_file(), link


def test_changelog_has_version_1_0_0():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(r"^## \[?1\.0\.0\]?", text, re.M)
