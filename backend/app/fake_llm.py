"""Faux modèle : client scénarisé et dossier de démonstration."""

import asyncio
import copy
import itertools
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from app import blueprints

_CHUNK_CHARS = 12
_TOOL_CHUNK_CHARS = 48
_BRIEF = Path(__file__).parent / "resources" / "brief-poc.json"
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


@dataclass
class FakeEvent:
    """Événement de flux, aux mêmes champs que ceux du SDK utilisés par `llm.stream_message`."""

    type: str  # "text" | "content_block_start" | "input_json" | "content_block_stop"
    text: str = ""
    content_block: FakeBlock | None = None
    snapshot: dict | None = None


def _input_steps(block: FakeBlock) -> list[dict]:
    """Entrée d'outil telle qu'elle se remplit : chaque champ, puis le contenu morceau par morceau."""
    steps, partial = [], {}
    for key, value in block.input.items():
        if key == "content" and isinstance(value, str) and value:
            for end in range(_TOOL_CHUNK_CHARS, len(value) + _TOOL_CHUNK_CHARS, _TOOL_CHUNK_CHARS):
                partial = {**partial, key: value[:end]}
                steps.append(partial)
        else:
            partial = {**partial, key: value}
            steps.append(partial)
    return steps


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

    async def _pause(self, kind: str) -> None:
        """Rythme du flux ; aucun délai hors du mode démonstration."""

    def __aiter__(self) -> AsyncIterator[FakeEvent]:
        return self._events()

    async def _events(self) -> AsyncIterator[FakeEvent]:
        for block in self._message.content:
            if block.type == "text":
                for start in range(0, len(block.text), _CHUNK_CHARS):
                    await self._pause("text")
                    yield FakeEvent(type="text", text=block.text[start : start + _CHUNK_CHARS])
                continue
            yield FakeEvent(type="content_block_start", content_block=block)
            for snapshot in _input_steps(block):
                await self._pause("tool")
                yield FakeEvent(type="input_json", snapshot=snapshot)
            yield FakeEvent(type="content_block_stop")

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


_CLASSDEFS = {
    "start": "fill:#e7f6ec,stroke:#1f8a4c,stroke-width:1.5px,color:#111",
    "finish": "fill:#eceff3,stroke:#3f4650,stroke-width:1.5px,color:#111",
    "human": "fill:#e8f1fd,stroke:#2563eb,stroke-width:1.5px,color:#111",
    "agent": "fill:#f1ebfe,stroke:#7c3aed,stroke-width:2px,color:#111",
    "service": "fill:#ffffff,stroke:#334155,stroke-width:1.5px,color:#111",
    "decision": "fill:#fff6d6,stroke:#b7791f,stroke-width:1.5px,color:#111",
    "approval": "fill:#ffead5,stroke:#ea580c,stroke-width:2px,color:#111",
    "db": "fill:#e3f5ef,stroke:#0f766e,stroke-width:1.5px,color:#111",
    "ext": "fill:#e9ecf1,stroke:#1e293b,stroke-width:1.5px,color:#111",
    "io": "fill:#e6f4fc,stroke:#0284c7,stroke-width:1.5px,color:#111",
    "guard": "fill:#ffe4e6,stroke:#be123c,stroke-width:1.5px,color:#111",
    "check": "fill:#eef7d2,stroke:#4d7c0f,stroke-width:1.5px,color:#111",
}


def _styles(*names: str) -> str:
    return "".join(f"  classDef {name} {_CLASSDEFS[name]}\n" for name in names)


_PROCESS = (
    """# Processus

## As-is

```mermaid
flowchart LR
  S(["Demande reçue"]):::start ==> T("Agent : traiter à la main"):::human
  T ==> E(["Réponse envoyée"]):::finish
"""
    + _styles("start", "human", "finish")
    + """```

**Légende** : pilule verte = début ; rectangle bleu = action humaine ; pilule grise = fin.

## To-be

```mermaid
flowchart LR
  S(["Demande reçue"]):::start ==> AG{{"Préparer la réponse"}}:::agent
  AG ==> V{"Agent : valider"}:::approval
  V == "oui" ==> E(["Réponse envoyée"]):::finish
  V -- "non" --> AG
  AG -. "enregistre" .-> DB[("Historique")]:::db
"""
    + _styles("start", "agent", "approval", "finish", "db")
    + """```

**Légende** : hexagone violet = agent ; losange orange = validation ; cylindre = base.

#### Zoom : Préparer la réponse

```mermaid
flowchart LR
  %% zoom: AG
  I[/"Demande"/]:::io ==> L{{"Lire la demande"}}:::agent ==> R{{"Rédiger la réponse"}}:::agent
"""
    + _styles("io", "agent")
    + """```

**Légende** : parallélogramme bleu = entrée ; hexagone violet = action de l'agent.
"""
)

_ARCHITECTURE = (
    """# Architecture

```mermaid
flowchart TD
  U("Utilisateur"):::human ==> API["API FastAPI"]:::service
  subgraph APP["Conteneur Docker"]
    G@{ shape: trap-t, label: "Filtrer l'entrée" }
    G:::guard
    C@{ shape: trap-b, label: "Contrôler la réponse" }
    C:::check
    API ==> G ==> AG{{"Boucle d'agent"}}:::agent
    AG ==> C
    AG --> DB[("SQLite")]:::db
  end
  AG -- "prompt" --> CL[["API Claude"]]:::ext
  C == "conforme" ==> R(["Réponse rendue"]):::finish
  C -- "rejetée" --> AG
"""
    + _styles("human", "service", "guard", "agent", "check", "db", "ext", "finish")
    + """```

**Légende** : hexagone violet = agent ; entonnoir rouge = garde-fou d'entrée ; trapèze vert = contrôle de
sortie ; cylindre = base ; double bord = système externe ; trait épais = chemin principal.

```mermaid
sequenceDiagram
  autonumber
  actor Utilisateur
  participant Agent
  Utilisateur->>Agent: Demande
  Agent-->>Utilisateur: Réponse
```

## Modèle de données

| Table | Champs principaux | Clé | Rétention |
|---|---|---|---|
| `runs` | `run_id`, `started_at`, `status`, `tokens`, `cost_eur` | `run_id` | 3 mois (**Hypothèse**) |
| `audit_log` | `run_id`, `tool`, `params_masked`, `result`, `at` | auto | 3 mois, ajout seulement |

## Interfaces

| Interface | Entrée | Sortie | Authentification |
|---|---|---|---|
| `POST /runs` | `{"input": "..."}` | `{"run_id": "...", "status": "..."}` | jeton `ADMIN_TOKEN` |
| `GET /health` | aucune | `{"status": "ok"}` | aucune |

## Décisions

| Décision | Alternatives écartées | Raison |
|---|---|---|
| SQLite sur volume Docker | PostgreSQL | Un seul processus, faible volume |

## Exigences non fonctionnelles

| Exigence | Cible | Source | Mesure |
|---|---|---|---|
| Latence d'une exécution | < 30 s | **Hypothèse** | `runs.duration_s` |
| Coût mensuel | < 20 € | brief | `runs.cost_eur` |

## Dimensionnement et pannes

| Dépendance | En panne | Reprise | Alerte |
|---|---|---|---|
| API Claude | exécution marquée `failed` | relance manuelle | log `run_failed` |
"""
)

_GUARDRAILS = '''"""Garde-fous de démonstration."""

MAX_CHARS = 20_000


def validate_output(text: str) -> list[str]:
    """Problèmes de la réponse ; liste vide si elle peut partir."""
    if not text.strip():
        return ["réponse vide"]
    return ["réponse trop longue"] if len(text) > MAX_CHARS else []
'''

_AGENT = '''"""Agent de démonstration."""

from app.guardrails import validate_output


def deliver(text: str) -> dict:
    """Rend la réponse, ou la bloque si le contrôle de sortie échoue."""
    problems = validate_output(text)
    if problems:
        return {"status": "output_rejected", "problems": problems}
    return {"status": "done", "output": text}
'''

_FIXED = {
    "app/guardrails.py": _GUARDRAILS,
    "app/agent.py": _AGENT,
    "README.md": "# Démonstration\n\n```bash\ndocker compose up -d\n```\n",
    "docs/02-process-mapping.md": _PROCESS,
    "docs/03-architecture.md": _ARCHITECTURE,
    ".env.example": "ANTHROPIC_API_KEY=CHANGE_ME\nANTHROPIC_MODEL=claude-sonnet-5-5\n",
    "docker-compose.yml": (
        "services:\n  app:\n    build: .\n    env_file: .env\n    restart: unless-stopped\n"
        "    read_only: true\n    cap_drop: [ALL]\n    security_opt: [no-new-privileges:true]\n"
    ),
    ".github/workflows/ci.yml": (
        "name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - uses: actions/checkout@v4\n"
    ),
}


# Documents de démonstration assez longs pour que l'atelier montre l'écriture en direct.
# Ni code en ligne ni schéma : les règles du validateur restent satisfaites.
_DEMO_DOCS = {
    "docs/00-synthese.md": ("Synthèse", "le dossier en une page", "Synthèse hebdomadaire"),
    "docs/01-cadrage.md": ("Cadrage", "le besoin et son périmètre", "Veille concurrentielle"),
    "docs/04-evaluations.md": ("Évaluations", "la façon de mesurer la qualité", "Jeu de cas réels"),
    "docs/05-garde-fous.md": ("Garde-fous", "ce que l'agent ne fait jamais", "Validation humaine"),
    "docs/06-observabilite.md": ("Observabilité", "ce qu'on suit en production", "Journal structuré"),
    "docs/07-deploiement.md": ("Déploiement", "la mise en service pas à pas", "Docker Compose"),
}


def _demo_doc(path: str) -> str:
    title, purpose, focus = _DEMO_DOCS[path]
    rows = "".join(
        f"| {name} | {role} | {owner} |\n"
        for name, role, owner in (
            ("Collecte", "lit les pages suivies chaque lundi", "Agent"),
            ("Analyse", "repère les changements de prix et d'offre", "Agent"),
            ("Relecture", "valide la synthèse avant envoi", "Responsable marketing"),
            ("Diffusion", "envoie la synthèse à l'équipe", "Agent, après validation"),
        )
    )
    return (
        f"# {title}\n\n"
        f"Ce document décrit {purpose} pour l'agent de veille concurrentielle (niveau POC). "
        "Il reste court : un premier essai, une personne qui relit, aucune action irréversible.\n\n"
        f"## {focus}\n\n"
        "L'agent suit une dizaine de sites concurrents. Chaque semaine, il compare les pages "
        "avec la version précédente, résume ce qui a changé et propose une synthèse claire. "
        "Une personne relit la synthèse avant qu'elle parte : rien n'est envoyé sans elle.\n\n"
        "- **Entrées** : la liste des sites suivis et la synthèse de la semaine passée.\n"
        "- **Sorties** : une synthèse d'une page, avec les liens vers chaque changement.\n"
        "- **Hors périmètre** : la collecte de données personnelles et toute publication directe.\n\n"
        "## Étapes\n\n"
        "| Étape | Rôle | Responsable |\n|---|---|---|\n"
        f"{rows}\n"
        "## Points d'attention\n\n"
        "1. Un site inaccessible ne bloque pas la synthèse : il est signalé en tête.\n"
        "2. Un changement douteux est marqué « à vérifier » plutôt qu'affirmé.\n"
        "3. Les coûts restent bornés : un plafond de tokens par exécution.\n\n"
        "> Hypothèse à confirmer avec vous : une synthèse par semaine suffit au démarrage.\n"
    )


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
    if path in _DEMO_DOCS:
        return _demo_doc(path)
    if path.endswith(".md"):
        return f"# {path}\n\nContenu de démonstration.\n"
    if path.endswith(".py"):
        return '"""Démo."""\n'
    return "# Démonstration\n"


def demo_dossier_files(level: str) -> dict[str, str]:
    """Contenu minimal, accepté par le validateur, de chaque fichier obligatoire."""
    minimums = blueprints.limits(level)
    return {path: _demo_content(path, minimums) for path in blueprints.required_files(level)}


# --- Mode démonstration ---

_BUILD_DELAY = 0.4
_CHAT_DELAY = 0.03
_WRITE_DELAY = 0.025  # par morceau de fichier écrit en démonstration
_FILES_PER_CALL = 6
_MODIFICATION = "Demande de modification"


class _SlowStream(_FakeStream):
    """Texte et fichiers émis au compte-gouttes, pour que le flux soit visible à l'écran."""

    async def _pause(self, kind: str) -> None:
        await asyncio.sleep(_CHAT_DELAY if kind == "text" else _WRITE_DELAY)


class _DemoMessages:
    @asynccontextmanager
    async def stream(self, **kwargs) -> AsyncIterator[_FakeStream]:
        if _is_review(kwargs):
            yield _FakeStream(msg(tool("report_review", {"findings": []})))
        elif _is_build(kwargs):
            await asyncio.sleep(_BUILD_DELAY)
            yield _SlowStream(_demo_build(kwargs["messages"]))
        else:
            yield _SlowStream(_demo_discovery(kwargs["messages"]))


def _is_review(kwargs: dict) -> bool:
    return any(t["name"] == "report_review" for t in kwargs["tools"])


def _is_build(kwargs: dict) -> bool:
    return any(t["name"] == "write_file" for t in kwargs["tools"])


def _blocks(message: dict) -> list[dict]:
    content = message["content"]
    return [{"type": "text", "text": content}] if isinstance(content, str) else content


def _user_texts(messages: list[dict]) -> list[str]:
    """Textes saisis : les blocs `tool_result` ne comptent pas."""
    return [
        block["text"]
        for message in messages
        if message["role"] == "user"
        for block in _blocks(message)
        if block["type"] == "text"
    ]


_DEMO_QUESTIONS = [
    {
        "id": "frequence",
        "text": "À quelle fréquence l'agent sera-t-il utilisé ?",
        "type": "single",
        "options": ["Chaque jour", "Chaque semaine", "Ponctuellement"],
    },
    {
        "id": "volume",
        "text": "Combien de personnes l'utiliseront ?",
        "type": "scale",
        "min": 1,
        "max": 50,
        "step": 1,
        "unit": "personnes",
    },
]


def _demo_discovery(messages: list[dict]) -> FakeMessage:
    turns = len(_user_texts(messages))
    answered_tool = any(b["type"] == "tool_result" for b in _blocks(messages[-1]))
    if turns == 1 and not answered_tool:
        return msg(
            text(
                "Merci, je vois le besoin. Deux questions pour le cadrer :\n\n"
                "1. Qui utilisera l'agent, et à quelle fréquence ?\n"
                "2. Quelles sources ou quels outils doit-il consulter ?"
            ),
            tool("set_level", {"level": "poc", "raison": "Démonstration"}),
        )
    if turns == 1:
        return msg(text("*Découverte · poc · 1/3*"), tool("ask_user", {"questions": _DEMO_QUESTIONS}))
    if turns == 2:
        return msg(
            text(
                "**Récapitulatif** : un agent de veille concurrentielle, au niveau POC, qui prépare "
                "une synthèse relue par vous.\n\nValidez-vous ce récapitulatif ?"
            )
        )
    brief = json.loads(_BRIEF.read_text(encoding="utf-8"))
    return msg(tool("start_build", brief))


def _written_paths(messages: list[dict]) -> set[str]:
    return {
        block["input"]["path"]
        for message in messages
        if message["role"] == "assistant"
        for block in _blocks(message)
        if block["type"] == "tool_use" and block["name"] == "write_file"
    }


def _demo_finalize() -> FakeBlock:
    return tool(
        "finalize",
        {
            "resume": "Dossier de démonstration : documentation, code, évaluations et déploiement.",
            "a_completer_par_le_client": ["Clé API Anthropic dans `.env`"],
            "commandes_deploiement": ["cp .env.example .env", "docker compose up -d --build"],
        },
    )


def _demo_build(messages: list[dict]) -> FakeMessage:
    last = messages[-1]
    if last["role"] == "user" and any(_MODIFICATION in b.get("text", "") for b in _blocks(last)):
        content = "# Journal des modifications\n\n- Modification de démonstration.\n"
        return msg(tool("write_file", {"path": "CHANGELOG.md", "content": content}), _demo_finalize())
    written = _written_paths(messages)
    missing = [(p, c) for p, c in demo_dossier_files("poc").items() if p not in written]
    if not missing:
        return msg(_demo_finalize())
    return msg(*(tool("write_file", {"path": p, "content": c}) for p, c in missing[:_FILES_PER_CALL]))


class DemoClient:
    """Client sans script : la réponse se déduit de l'appel reçu."""

    def __init__(self) -> None:
        self.messages = _DemoMessages()
        self.models = FakeModels()
