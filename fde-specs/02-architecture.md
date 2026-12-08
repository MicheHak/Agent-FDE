# 02 — Architecture

## Vue d'ensemble

```mermaid
flowchart LR
    U["Utilisateur (navigateur)"] -->|"HTTPS"| C["Caddy (reverse proxy, TLS auto)"]
    C -->|"HTTP interne :8000"| A

    subgraph VPS["VPS — Docker Compose"]
        C
        subgraph APP["Conteneur app (FastAPI, 1 worker)"]
            A["API REST + SSE"]
            F["Front statique (HTML, JS, bibliothèques locales)"]
            D["Moteur Découverte (Echo)"]
            B["Moteur Construction (Delta) — tâches de fond"]
            V["Validateur de dossier"]
            Z["Export ZIP + manifeste"]
            P["Purge planifiée"]
        end
        S[("Volume /data : sessions JSON + fichiers générés")]
    end

    A --> F
    A --> D
    A --> B
    B --> V
    A --> Z
    D --> S
    B --> S
    Z --> S
    P --> S
    D -->|"Messages API, streaming"| X["API Anthropic"]
    B -->|"Messages API, tool use"| X
```

### Composants

| Composant | Module | Responsabilité |
|---|---|---|
| **Caddy** | `Caddyfile` | Certificat TLS automatique, reverse proxy, compression, en-têtes de sécurité. `flush_interval -1` pour le SSE |
| **API** | `main.py` | Authentification, sessions, endpoints, flux SSE, cycle de vie (démarrage, arrêt) |
| **Front statique** | `frontend/` | HTML + JS sans étape de build ; `marked`, `DOMPurify`, `mermaid` servis depuis `frontend/vendor/` |
| **Moteur Découverte** | `discovery.py` | Entretien avec `MODEL_DISCOVERY`, outils `set_level` et `start_build`, validation du brief |
| **Moteur Construction** | `build.py` | Boucle d'agent avec `MODEL_BUILD` et les outils de fichiers ; tâche `asyncio` qui survit à la fermeture de l'onglet ; sémaphore de concurrence ; budget de tokens |
| **Outils de fichiers** | `tools.py` | `safe_rel_path`, lecture / écriture / suppression dans `output/`, `finalize` |
| **Validateur** | `blueprints.py` | Chargement des blueprints, rendu pour le prompt, règles V1 à V13 |
| **Client LLM** | `llm.py` | Client Anthropic, cache de prompt, conversion des blocs, usage, coût, vérification des modèles |
| **Faux client** | `fake_llm.py` | Client scénarisé pour les tests ; client de démonstration (`FDE_FAKE_LLM=1`) |
| **Stockage** | `storage.py` | Un dossier par session sous `DATA_DIR/sessions/<id>/` : `session.json` + `output/`. Écriture atomique. Purge |
| **Configuration / logs** | `config.py`, `logging_setup.py` | Variables d'environnement, logs JSON |

### Choix techniques imposés

| Sujet | Choix | Raison |
|---|---|---|
| Langage | Python 3.12 (image Docker) ; 3.11+ toléré pour lancer les tests en local | SDK Anthropic officiel |
| Framework | FastAPI + Uvicorn | Async natif, SSE simple |
| SDK | `anthropic`, client `AsyncAnthropic` | Streaming, tool use, nouvelles tentatives |
| Persistance | Fichiers JSON sur volume | Zéro dépendance ; quelques dizaines de projets |
| Front | HTML / CSS / JS sans framework | Pas de build, déploiement trivial |
| Processus | **Un seul worker Uvicorn** | Verrous, sémaphore et tâches de fond sont en mémoire |
| Conteneur | Docker + Compose, image non-root, système de fichiers en lecture seule | Déploiement en une commande |

Limite assumée : si plusieurs workers deviennent nécessaires, remplacer le stockage fichier par une base et les tâches par une file. Hors périmètre v1 ; à mentionner dans « Limites connues » du README.

## Machine à états d'une session

```mermaid
stateDiagram-v2
    [*] --> discovery: POST /api/sessions
    discovery --> discovery: message utilisateur
    discovery --> building: start_build accepté
    building --> done: finalize accepté
    building --> error: exception, tours ou budget épuisés, redémarrage
    error --> building: POST resume
    done --> building: message (demande de modification)
    done --> discovery: POST reopen
    error --> discovery: POST reopen
    done --> [*]
```

| Phase | `POST /messages` | `POST /resume` | `POST /reopen` | `GET /download` |
|---|---|---|---|---|
| `discovery` | Tour d'entretien (SSE) | 409 | 409 | 409 |
| `building` | 409 | 409 | 409 | 409 |
| `done` | Lance une modification (202) | 409 | Retour en `discovery` | Zip |
| `error` | 409 | Relance la construction (202) | Retour en `discovery` | 409 |

## Séquence — entretien de découverte

```mermaid
sequenceDiagram
    autonumber
    participant N as Navigateur
    participant API as API FastAPI
    participant D as Moteur Découverte
    participant M as API Anthropic
    N->>API: POST /api/sessions/{id}/messages
    API->>D: tâche discovery_turn (file d'événements)
    D->>M: messages.stream (système, historique, outils)
    M-->>D: morceaux de texte
    D-->>API: événements text
    API-->>N: SSE data type text
    M-->>D: tool_use set_level
    D->>D: enregistre le niveau
    D-->>N: SSE data type level
    D->>M: tool_result puis nouvel appel
    M-->>D: fin du message
    D->>D: sauvegarde la session
    API-->>N: SSE data type done
```

## Séquence — construction du dossier

```mermaid
sequenceDiagram
    autonumber
    participant N as Navigateur
    participant API as API FastAPI
    participant B as Moteur Construction
    participant M as API Anthropic
    participant FS as Volume data
    Note over API,B: start_build accepté pendant la découverte
    API->>B: build.start (tâche de fond, sémaphore)
    loop jusqu'à finalize accepté, tours max ou budget
        B->>M: messages.stream (système + blueprint, historique, outils)
        M-->>B: tool_use write_file
        B->>FS: écrit le fichier dans output
        B->>FS: sauvegarde la session et le journal
        B->>M: tool_result
    end
    M-->>B: tool_use finalize
    B->>B: validateur V1 à V13
    alt erreurs
        B->>M: tool_result en erreur avec la liste
    else conforme
        B->>FS: phase done, résumé
    end
    loop toutes les 2,5 s pendant building
        N->>API: GET /api/sessions/{id}
        API-->>N: phase, fichiers, journal, usage
    end
    N->>API: GET /api/sessions/{id}/download
    API-->>N: zip avec manifeste
```

## Modèle de données — session

Schéma : `schemas/session.schema.json`. Valeurs initiales entre parenthèses.

| Champ | Type | Description |
|---|---|---|
| `id` | string, 12 caractères hexadécimaux | `uuid4().hex[:12]` |
| `created_at`, `updated_at` | number (secondes epoch) | `updated_at` mis à jour à chaque sauvegarde |
| `title` | string (`"Nouveau projet"`) | 60 premiers caractères du 1er message, puis `titre` du brief |
| `phase` | enum (`"discovery"`) | `discovery`, `building`, `done`, `error` |
| `level`, `level_reason` | enum / string (`null`) | Fixés par `set_level`, puis par le brief |
| `brief` | objet (`null`) | Brief validé et normalisé |
| `messages` | array (`[]`) | Historique de découverte, format Messages API |
| `build_messages` | array (`[]`) | Historique de construction, format Messages API |
| `chat_log` | array (`[]`) | `{role, text}` — seule source de l'affichage du chat |
| `files` | array (`[]`) | `{path, bytes}`, trié par chemin |
| `events` | array (`[]`, 300 derniers) | `{t, type, text}` ; `type` ∈ `file`, `note`, `level`, `build`, `done`, `error` |
| `summary` | objet (`null`) | Entrée du `finalize` accepté |
| `usage` | objet (quatre compteurs à 0) | Cumul de toutes les phases |
| `prompt_versions` | objet (`{}`) | `{discovery, build}` : SHA-256 tronqué des prompts utilisés |
| `build_tokens` | integer (0) | Tokens non mis en cache de la construction en cours |
| `build_count` | integer (0) | Nombre de constructions lancées |
| `error` | string (`null`) | Dernière erreur affichable |

`storage.load` complète les champs absents avec leur valeur initiale (compatibilité entre versions).

## Arborescence du dépôt à produire

```
fde-agent/
├── AGENTS.md                      # copie de specs/AGENTS.md
├── PROGRESS.md                    # mémoire de la boucle
├── README.md  CHANGELOG.md  Makefile  pyproject.toml
├── .env.example  .gitignore  .dockerignore
├── docker-compose.yml  Caddyfile
├── .github/workflows/ci.yml
├── specs/                         # ce pack, inchangé
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt  requirements-dev.txt
│   └── app/
│       ├── __init__.py            # __version__ = "1.0.0"
│       ├── main.py  config.py  logging_setup.py  storage.py
│       ├── llm.py  fake_llm.py  discovery.py  build.py  tools.py  blueprints.py  prompts.py
│       ├── prompts/               # copie de specs/prompts/
│       └── resources/             # copie de specs/schemas/*.json + brief-poc.json
├── frontend/
│   ├── index.html  app.js  styles.css
│   └── vendor/                    # marked, DOMPurify, mermaid + VERSIONS.txt
├── tests/                         # tests unitaires et d'API ; e2e/ pour Playwright
├── evals/
│   ├── personas.jsonl             # copie de specs/evals/personas.jsonl
│   ├── briefs/                    # copie de specs/examples/brief-*.json
│   ├── run_interview_evals.py  run_dossier_evals.py
│   └── reports/                   # ignoré par git
└── scripts/
    ├── backup.sh                  # sauvegarde du volume
    └── sync_specs.sh              # recopie prompts et schémas depuis specs/
```

`scripts/sync_specs.sh` copie `specs/prompts/*.md` vers `backend/app/prompts/`, `specs/schemas/*.json` et `specs/examples/brief-poc.json` vers `backend/app/resources/`, `specs/evals/personas.jsonl` vers `evals/`, `specs/examples/brief-*.json` vers `evals/briefs/`. Après l'étape 0, les copies sous `backend/app/` font foi pour l'exécution : c'est elles qu'on modifie à l'étape 10 (réglage des prompts), et `specs/` garde la version d'origine.
