"""Faux modèle : client scénarisé et dossier de démonstration."""

import copy
import itertools
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from app import blueprints

_CHUNK_CHARS = 12
_tool_ids = itertools.count(1)


@dataclass
class FakeBlock:
    type: str  # "text" | "tool_use"
    text: str = ""
    id: str = ""
    name: str = ""
    input: dict = field(default_factory=dict)


@dataclass
class FakeUsage:
    input_tokens: int = 100
    output_tokens: int = 50
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class FakeMessage:
    content: list[FakeBlock]
    stop_reason: str = "end_turn"
    usage: FakeUsage = field(default_factory=FakeUsage)


def text(t: str) -> FakeBlock:
    return FakeBlock(type="text", text=t)


def tool(name: str, input: dict, id: str | None = None) -> FakeBlock:
    return FakeBlock(type="tool_use", id=id or f"toolu_{next(_tool_ids)}", name=name, input=input)


def msg(*blocks: FakeBlock, stop_reason: str | None = None) -> FakeMessage:
    if stop_reason is None:
        stop_reason = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    return FakeMessage(content=list(blocks), stop_reason=stop_reason)


class _FakeStream:
    def __init__(self, message: FakeMessage):
        self._message = message

    @property
    def text_stream(self) -> AsyncIterator[str]:
        return self._chunks()

    async def _chunks(self) -> AsyncIterator[str]:
        for block in self._message.content:
            if block.type != "text":
                continue
            for start in range(0, len(block.text), _CHUNK_CHARS):
                yield block.text[start : start + _CHUNK_CHARS]

    async def get_final_message(self) -> FakeMessage:
        return self._message


class FakeMessages:
    def __init__(self, client: "FakeClient"):
        self._client = client

    @asynccontextmanager
    async def stream(self, **kwargs) -> AsyncIterator[_FakeStream]:
        yield _FakeStream(self._client._next(kwargs))


class FakeModels:
    async def retrieve(self, model_id: str) -> None:
        return None


class FakeClient:
    """Chaque appel consomme un élément du script : message, exception ou callable(kwargs)."""

    def __init__(self, script: list):
        self._script = list(script)
        self.calls: list[dict] = []
        self.messages = FakeMessages(self)
        self.models = FakeModels()

    def _next(self, kwargs: dict) -> FakeMessage:
        self.calls.append(copy.deepcopy(kwargs))
        if not self._script:
            raise AssertionError("script du faux client épuisé")
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item(kwargs) if callable(item) else item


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
