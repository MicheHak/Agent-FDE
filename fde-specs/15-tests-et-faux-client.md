# 15 — Tests, faux client et mode démo

## Outillage

`pyproject.toml` à la racine :

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
pythonpath = ["backend"]
addopts = "-q"

[tool.ruff]
line-length = 110
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]

[tool.coverage.run]
source = ["backend/app"]
omit = ["backend/app/fake_llm.py"]
```

Dépendances de développement : `pytest`, `pytest-asyncio`, `pytest-cov`, `httpx`, `ruff` (plus `playwright` à l'étape 8). `jsonschema` et `pyyaml` sont des dépendances d'exécution (validation du brief, validateur).

Chaque test utilise un dossier de données temporaire : fixture `autouse` qui fait `monkeypatch.setattr(config, "DATA_DIR", tmp_path)`. Le code lit donc toujours `config.DATA_DIR` au moment de l'appel, jamais une copie prise à l'import.

## Appel réel du SDK (ce que le faux client imite)

```python
async with client.messages.stream(
    model=..., max_tokens=..., system=[...], messages=[...], tools=[...]
) as stream:
    async for chunk in stream.text_stream:   # morceaux de texte
        ...
    final = await stream.get_final_message() # .content, .stop_reason, .usage
```

Le code de l'application n'utilise **que** cette forme, en découverte comme en construction (en construction, `text_stream` est simplement vidé). Vérification des modèles au démarrage : `await client.models.retrieve(model_id)`.

## Faux client — `backend/app/fake_llm.py`

Module unique, utilisé par les tests **et** par le mode démo. Interface à respecter :

```python
from dataclasses import dataclass, field

@dataclass
class FakeBlock:
    type: str                      # "text" | "tool_use"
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
    stop_reason: str = "end_turn"  # "tool_use" si un bloc tool_use est présent, "max_tokens" pour simuler une coupure
    usage: FakeUsage = field(default_factory=FakeUsage)

def text(t: str) -> FakeBlock: ...
def tool(name: str, input: dict, id: str | None = None) -> FakeBlock: ...   # id généré : "toolu_<compteur>"
def msg(*blocks: FakeBlock, stop_reason: str | None = None) -> FakeMessage: ...  # stop_reason déduit si None

class FakeClient:
    """script : liste d'éléments consommés un par appel à messages.stream().
    Élément = FakeMessage | Exception (levée à l'entrée du flux) | callable(kwargs) -> FakeMessage."""
    def __init__(self, script: list): ...
    calls: list[dict]              # kwargs de chaque appel, pour les assertions
    messages: "FakeMessages"       # .stream(**kwargs) -> gestionnaire de contexte asynchrone
    models: "FakeModels"           # .retrieve(model_id) -> coroutine sans erreur
```

Le flux simulé expose `text_stream` (générateur asynchrone qui émet le texte des blocs `text` par morceaux d'environ 12 caractères) et `get_final_message()`. Script épuisé → `AssertionError("script du faux client épuisé")`.

Injection : `llm.set_client(obj)` remplace le client ; `llm.get_client()` le renvoie (ou crée le vrai client à la première demande). Fixture de test : `llm.set_client(None)` après chaque test.

## Générateur de dossier valide

Dans `fake_llm.py` : `demo_dossier_files(level: str) -> dict[str, str]`. Renvoie, pour **chaque** fichier obligatoire du niveau (lu dans `resources/blueprints.json`, héritage compris), un contenu minimal qui satisfait le validateur :

| Fichier | Contenu minimal |
|---|---|
| `*.md` (par défaut) | `# <chemin>\n\nContenu de démonstration.\n` |
| `README.md` | Titre + bloc avec `docker compose up -d` |
| `docs/02-process-mapping.md` | Deux blocs Mermaid `flowchart LR` valides (as-is, to-be) |
| `docs/03-architecture.md` | Un bloc `flowchart TD` et un bloc `sequenceDiagram` |
| `*.py` | `"""Démo."""\n` (syntaxe valide, sans `TODO` ni `...`) |
| `.env.example` | `ANTHROPIC_API_KEY=CHANGE_ME\nANTHROPIC_MODEL=claude-sonnet-5-5\n` |
| `docker-compose.yml` | `services:\n  app:\n    build: .\n    env_file: .env\n    restart: unless-stopped\n` |
| `evals/dataset.jsonl` | `min_eval_cases` lignes `{"id": "c<n>", "input": "…", "expected_behavior": "…", "checks": [], "tags": ["demo"]}` |
| `evals/redteam.jsonl` | `min_redteam_cases` lignes de même forme |
| `.github/workflows/ci.yml` | YAML valide minimal |
| Autres (`Dockerfile`, `Makefile`, `requirements.txt`, `.gitignore`, `.dockerignore`, `deploy/Caddyfile`, `scripts/backup.sh`) | Une ligne de commentaire |

Test associé : pour chaque niveau, écrire ces fichiers dans un dossier temporaire → `blueprints.validate(dir, level) == []`. Ce générateur est **la** fixture « dossier parfait » des tests du validateur : chaque test de règle part d'un dossier valide et y introduit un seul défaut.

## Mode démo (`FDE_FAKE_LLM=1`)

But : faire tourner toute l'application sans clé API, pour le développement du front et les tests de bout en bout.

- Actif seulement si `FDE_FAKE_LLM=1` **et** `ACCESS_PASSWORD` vide. Si un mot de passe est défini, la variable est ignorée et un log `WARNING` le signale.
- `fake_llm.DemoClient` : un client sans script fixe, qui décide de la réponse d'après l'appel reçu :

| Situation (déduite des `kwargs`) | Réponse |
|---|---|
| Outils de découverte, 1er message utilisateur | Texte de deux questions + `set_level("poc", "Démonstration")`, puis au rappel : texte court avec ligne d'avancement |
| Outils de découverte, 2e message utilisateur | Récapitulatif + demande de validation |
| Outils de découverte, 3e message utilisateur et suivants | `start_build` avec le contenu de `resources/brief-poc.json` (copie de `examples/brief-poc.json`) |
| Outils de construction, aucun fichier encore écrit | 6 `write_file` par appel, tirés de `demo_dossier_files("poc")`, avec un `asyncio.sleep(0.4)` avant chaque réponse pour voir la progression |
| Outils de construction, tous les fichiers écrits | `finalize` avec un résumé de démonstration |
| Dernier message utilisateur contenant « Demande de modification » | Un `write_file` sur `CHANGELOG.md` puis `finalize` |

« Fichiers déjà écrits » se déduit des `tool_use` `write_file` présents dans `kwargs["messages"]`.

## Tests de bout en bout du front (étape 8)

Avec Playwright pour Python (`pip install playwright && playwright install --with-deps chromium`), serveur lancé en mode démo sur un port libre. Si Playwright ne s'installe pas dans l'environnement, noter le blocage dans `PROGRESS.md` et dérouler la même liste à la main.

| # | Scénario | Attendu |
|---|---|---|
| E1 | Ouvrir l'app, créer un projet | Message d'accueil visible, saisie active |
| E2 | Envoyer un message | Texte qui apparaît progressivement ; badge `POC` affiché |
| E3 | Envoyer deux autres messages | Note de lancement ; étape 2 courante ; fichiers qui apparaissent |
| E4 | Attendre la fin | Message « Dossier prêt. » ; bouton de téléchargement actif |
| E5 | Ouvrir `docs/02-process-mapping.md` | Modale ; au moins un `svg` rendu par Mermaid |
| E6 | Télécharger | Fichier `veille-concurrentielle.zip` reçu, non vide |
| E7 | Recharger la page | Même projet ouvert, même état |
| E8 | Envoyer `<img src=x onerror="window.__xss=1">` dans un nouveau projet | `window.__xss` reste indéfini |
| E9 | Fenêtre de 390 px de large | Tiroirs fermés par défaut ; boutons ☰ et ▤ les ouvrent |
| E10 | Demander une modification en phase prête | Retour en construction puis prêt ; `CHANGELOG.md` dans la liste |

## Couverture

`pytest --cov --cov-fail-under=80` (cible `make test`). Le mode démo (`fake_llm.py`) est exclu de la mesure.
