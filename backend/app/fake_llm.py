"""Faux modèle : dossier de démonstration (le faux client arrive à l'étape 4)."""

import json

from app import blueprints

_PROCESS = """# Processus

## As-is

```mermaid
flowchart LR
  subgraph Client
    A[Demande] --> B[Traitement manuel]
  end
```

## To-be

```mermaid
flowchart LR
  subgraph Agent
    A[Demande] --> B[Traitement assisté]
  end
```
"""

_ARCHITECTURE = """# Architecture

```mermaid
flowchart TD
  U[Utilisateur] --> A[Agent]
```

```mermaid
sequenceDiagram
  Utilisateur->>Agent: Demande
  Agent-->>Utilisateur: Réponse
```
"""

_FIXED = {
    "README.md": "# Démonstration\n\n```bash\ndocker compose up -d\n```\n",
    "docs/02-process-mapping.md": _PROCESS,
    "docs/03-architecture.md": _ARCHITECTURE,
    ".env.example": "ANTHROPIC_API_KEY=CHANGE_ME\nANTHROPIC_MODEL=claude-sonnet-5-5\n",
    "docker-compose.yml": (
        "services:\n  app:\n    build: .\n    env_file: .env\n    restart: unless-stopped\n"
    ),
    ".github/workflows/ci.yml": (
        "name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - uses: actions/checkout@v4\n"
    ),
}


def _demo_cases(count: int) -> str:
    cases = (
        {"id": f"c{n}", "input": "…", "expected_behavior": "…", "checks": [], "tags": ["demo"]}
        for n in range(1, count + 1)
    )
    return "".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases)


def _demo_content(path: str, minimums: dict[str, int]) -> str:
    if path in _FIXED:
        return _FIXED[path]
    if path == "evals/dataset.jsonl":
        return _demo_cases(minimums["min_eval_cases"])
    if path == "evals/redteam.jsonl":
        return _demo_cases(minimums["min_redteam_cases"])
    if path.endswith(".md"):
        return f"# {path}\n\nContenu de démonstration.\n"
    if path.endswith(".py"):
        return '"""Démo."""\n'
    return "# Démonstration\n"


def demo_dossier_files(level: str) -> dict[str, str]:
    """Contenu minimal, accepté par le validateur, de chaque fichier obligatoire."""
    minimums = blueprints.limits(level)
    return {path: _demo_content(path, minimums) for path in blueprints.required_files(level)}
