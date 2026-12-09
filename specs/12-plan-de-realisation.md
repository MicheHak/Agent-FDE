# 12 — Plan de réalisation

14 étapes (0 à 13). **Une étape par itération de la boucle.** Une étape est terminée quand toutes ses commandes de vérification passent. Ensuite : cocher l'étape dans `PROGRESS.md`, y noter décisions et écarts, puis `git commit -m "etape-NN: <titre>"`.

- Étapes 0 à 9 : **sans clé API** (faux client).
- Étapes 10 à 12 : **clé API réelle** (`ANTHROPIC_API_KEY` dans l'environnement), avec plafonds de tokens.
- Docker est disponible dans l'environnement de la boucle.

```mermaid
flowchart LR
    E0["0 Socle"] --> E1["1 Config, logs, stockage"]
    E1 --> E2["2 Chemins et outils"]
    E2 --> E3["3 Blueprints et validateur"]
    E3 --> E4["4 Client LLM et faux client"]
    E4 --> E5["5 Découverte"]
    E5 --> E6["6 Construction"]
    E6 --> E7["7 API"]
    E7 --> E8["8 Front"]
    E8 --> E9["9 Docker, CI, sauvegarde"]
    E9 --> E10["10 Essai réel"]
    E10 --> E11["11 Évals d'entretien"]
    E11 --> E12["12 Évals de dossier"]
    E12 --> E13["13 Livraison"]
```

Chaque étape indique : **Lire** (specs à relire avant de coder), **Produire** (fichiers), **Faire** (sous-tâches), **Tests** (à écrire), **Vérifier** (commandes qui doivent réussir).

---

## Étape 0 — Socle du dépôt

**Lire** : `README.md`, `GLOSSAIRE.md`, `AGENTS.md`, `02-architecture.md` (arborescence), `15-tests-et-faux-client.md` (outillage).

**Produire** : arborescence complète (dossiers vides avec `.gitkeep` si besoin), `pyproject.toml`, `Makefile`, `backend/requirements.txt`, `backend/requirements-dev.txt`, `.gitignore`, `.dockerignore`, `scripts/sync_specs.sh`, `PROGRESS.md`, `AGENTS.md` (copie), `backend/app/__init__.py`.

**Faire**
1. Vérifier l'environnement : `python3 --version` (3.11 minimum), `docker --version`, `docker compose version`, `git --version`. Noter les versions dans `PROGRESS.md`.
2. `git init` si besoin. Créer un environnement virtuel `.venv`.
3. `backend/requirements.txt` : `fastapi`, `uvicorn[standard]`, `anthropic`, `pyyaml`, `jsonschema`. Installer les dernières versions stables, puis épingler chacune (`==`) à la version installée (`pip freeze`), dépendances directes uniquement.
4. `backend/requirements-dev.txt` : `pytest`, `pytest-asyncio`, `pytest-cov`, `httpx`, `ruff`, épinglées de la même façon.
5. `pyproject.toml` : contenu de `15-tests-et-faux-client.md`, plus `markers = ["e2e: tests navigateur"]`.
6. `scripts/sync_specs.sh` (voir `02-architecture.md`) ; l'exécuter.
7. `Makefile` :

   | Cible | Commande |
   |---|---|
   | `install` | `pip install -r backend/requirements.txt -r backend/requirements-dev.txt` |
   | `dev` | `DATA_DIR=./.data FRONTEND_DIR=./frontend uvicorn app.main:app --app-dir backend --reload --port 8000` |
   | `demo` | comme `dev`, avec `FDE_FAKE_LLM=1` et `ACCESS_PASSWORD=` |
   | `lint` | `ruff check . && ruff format --check .` |
   | `test` | `pytest -m "not e2e" --cov --cov-fail-under=80` |
   | `test-e2e` | `pytest -m e2e` |
   | `up` / `down` / `logs` | `docker compose up -d --build` / `down` / `logs -f app` |
   | `backup` | `./scripts/backup.sh` |
   | `eval-interview` | `python evals/run_interview_evals.py` |
   | `eval-dossiers` | `python evals/run_dossier_evals.py` |

   Jusqu'à l'étape 4, `--cov-fail-under` vaut 0 (noter de le remonter à 80 à l'étape 7).
8. `.gitignore` : `.env`, `.venv/`, `.data/`, `backups/`, `evals/reports/`, `__pycache__/`, `.pytest_cache/`, `.coverage`, `.ruff_cache/`.
9. `.dockerignore` : `.git`, `.env`, `.venv`, `.data`, `backups`, `evals/reports`, `specs`, `tests`, `**/__pycache__`.
10. `PROGRESS.md` : tableau des 14 étapes (case, date, commit), sections « Décisions », « Écarts aux specs », « Blocages », « Réglages des prompts », « Consommation de tokens ».
11. Un test trivial `tests/test_smoke.py` qui importe `app` et vérifie `__version__ == "1.0.0"`.

**Vérifier**
```bash
make install && make lint && make test
python -c "import json,glob; [json.load(open(f)) for f in glob.glob('backend/app/resources/*.json')]"
test -f backend/app/prompts/discovery-system.md && test -f backend/app/resources/brief-poc.json && test -f evals/briefs/brief-production.json
```

---

## Étape 1 — Configuration, logs, stockage

**Lire** : `02-architecture.md` (modèle de données), `09-observabilite-journalisation.md` (logs), `11-deploiement-vps.md` (variables), `schemas/session.schema.json`.

**Produire** : `backend/app/config.py`, `logging_setup.py`, `storage.py`, `tests/conftest.py`, `tests/test_storage.py`, `tests/test_config.py`.

**Faire**
1. `config.py` : une variable de module par ligne du tableau de `11` (sauf `DOMAIN`), avec les défauts indiqués. Fonction `reload()` qui relit l'environnement (utile aux tests). Fonction `prices() -> dict | None`.
2. `logging_setup.py` : formateur JSON ; `setup_logging()` ; aide `log(logger, msg, **champs)` qui passe les champs en `extra`.
3. `storage.py` : `new_session()`, `save(s)` (atomique : fichier `.tmp` puis `os.replace`), `load(id)` (identifiant conforme à `^[a-f0-9]{12}$`, champs absents complétés), `delete(id)`, `list_sessions()`, `out_dir(id)`, `add_event(s, type, text)` (300 derniers), `recover_interrupted()`, `purge_older_than(days) -> int`.
4. `tests/conftest.py` : fixture `autouse` qui pointe `config.DATA_DIR` sur `tmp_path` et remet `llm.set_client(None)` (à partir de l'étape 4).

**Tests** : aller-retour création / sauvegarde / chargement ; session neuve valide contre `session.schema.json` ; identifiants invalides (`../x`, `ABC`, vide) → `None` ; tri de `list_sessions` ; `recover_interrupted` (`building` → `error`, message exact de `06`) ; `purge_older_than` (supprime l'ancien, garde le récent et celui en `building`) ; aucun fichier `.tmp` après sauvegarde ; entier invalide dans l'environnement → défaut ; une ligne de log est un JSON avec `ts`, `level`, `msg`.

**Vérifier** : `make lint && make test`

---

## Étape 2 — Chemins sûrs et outils de fichiers

**Lire** : `06-agent-construction.md` (sections Outils et `safe_rel_path`).

**Produire** : `backend/app/tools.py`, `tests/test_tools.py`.

**Faire** : `safe_rel_path`, `write_file`, `read_file`, `list_files`, `delete_file`, et `execute(session, name, input)` qui route vers eux, attrape toute exception et renvoie `(texte, is_error, termine)`. `finalize` est branché à l'étape 3.

**Tests**

| Entrée de `safe_rel_path` | Attendu |
|---|---|
| `docs/a.md`, `./docs/a.md`, `././a.md`, `.env.example`, `.github/workflows/ci.yml`, `a\b.md` | Accepté (`a\b.md` → `a/b.md`) |
| `""`, `"   "`, `/etc/passwd`, `C:/x`, `../x`, `a/../b`, `a//b`, `a/./b`, `.env`, `config/.env`, `.env.local`, chaîne de 201 caractères, `a\x00b` | `ValueError` |

Plus : écriture puis lecture ; `append` ; `MAX_FILES` ; `MAX_FILE_BYTES` (y compris par ajouts successifs) ; `session.files` trié et tailles exactes ; événement `file` avec taille lisible (`512 o`, `4,1 Ko`) ; `docs/brief-valide.json` ni écrit ni supprimé par le modèle ; troncature de `read_file` à 60 000 caractères ; outil inconnu → `is_error` ; un lien symbolique pointant hors de `output/` est refusé par l'étape 7 de `safe_rel_path`.

**Vérifier** : `make lint && make test`

---

## Étape 3 — Blueprints et validateur

**Lire** : `07-blueprints-dossier.md` en entier, `schemas/blueprints.json`, `15-tests-et-faux-client.md` (générateur de dossier valide).

**Produire** : `backend/app/blueprints.py`, `backend/app/fake_llm.py` (seulement `demo_dossier_files` à cette étape), `tests/test_blueprints.py`, `tests/test_validator.py`.

**Faire**
1. `load()` (lecture de `resources/blueprints.json`, mise en cache), `required_files(level)` (héritage `extends`, ordre poc → equipe → production, sans doublon), `limits(level)`, `render(level)` (format exact de `07`).
2. `validate(output_dir, level)` : une fonction privée par règle V1 à V13, appelées dans l'ordre, résultats concaténés.
3. `fake_llm.demo_dossier_files(level)`.
4. Brancher `finalize` dans `tools.execute`.

**Tests**
- `required_files` : 26 fichiers en `poc`, 33 en `equipe`, 41 en `production`.
- `render("production")` contient les trois titres de niveau et « Minimum de cas dans evals/redteam.jsonl : 15 ».
- Pour chaque niveau : `demo_dossier_files` écrit → `validate == []`.
- Pour chaque règle V1 à V13 : partir du dossier valide `poc` (ou `production` pour `redteam`), introduire **un** défaut, vérifier que le message attendu apparaît. Cas à couvrir au minimum : fichier supprimé ; fichier ne contenant que des espaces ; un seul bloc Mermaid dans le process mapping ; pas de `sequenceDiagram` ; `ANTHROPIC_API_KEY` absent ; `sk-ant-` suivi de 20 caractères dans un `.md` ; fichier `.env.local` déposé directement sur disque ; ligne JSONL invalide ; champ `id` manquant ; `id` en double ; 9 cas en `poc` ; erreur de syntaxe Python ; YAML invalide ; compose sans `services` ; `${NEW_VAR}` dans le compose ; `os.getenv("OTHER")` dans un `.py` ; `PATH` ignoré ; `TODO` dans `app/x.py` ; ligne `...` seule ; `README.md` sans `docker compose` ; bloc Mermaid vide ; type inconnu ; `subgraph` sans `end` ; guillemet non fermé ; crochet non fermé.
- `finalize` : refusé avec liste d'erreurs (au plus 30 lignes + « … et n autres ») ; accepté → `termine == True`.

**Vérifier** : `make lint && make test`

---

## Étape 4 — Client LLM et faux client

**Lire** : `15-tests-et-faux-client.md` (appel réel du SDK, interface du faux client), `05` et `06` (paramètres d'appel).

**Produire** : `backend/app/llm.py`, `backend/app/prompts.py`, suite de `fake_llm.py` (`FakeBlock`, `FakeUsage`, `FakeMessage`, `text`, `tool`, `msg`, `FakeClient`), `tests/test_llm.py`.

**Faire**
1. `llm.get_client()` / `set_client()` ; vrai client : `AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY, max_retries=4, timeout=600)`.
2. `llm.to_dicts(content)` : blocs `text` → `{type, text}` ; `tool_use` → `{type, id, name, input}` ; tout autre type ignoré.
3. `llm.with_cache(messages)` : copie profonde ; si le dernier message a un `content` chaîne, le convertir en `[{type: text, text}]` ; poser `cache_control: {"type": "ephemeral"}` sur son dernier bloc.
4. `llm.system_block(text)`, `llm.add_usage(session, usage)` (champs absents ou `None` → 0), `llm.cost_usd(usage)` (formule de `09`), `llm.user_message(exc, model_var)` (table de `05`).
5. `llm.stream_message(model, max_tokens, system, messages, tools, on_text=None)` : seule fonction qui appelle le SDK ; renvoie le message final.
6. `llm.check_models()` : renvoie `True` / `False`.
7. `prompts.load(name)` : lit `prompts/<name>.md` (cache invalidé par date de modification) ; `prompts.version(name)` : SHA-256 tronqué à 8 caractères ; `prompts.tools(name)` : lit `resources/tools-<name>.json`.

**Tests** : `with_cache` ne modifie pas l'original et gère chaîne et liste ; `to_dicts` ; `add_usage` avec champs manquants ; `cost_usd` (`None` si un tarif manque, valeur exacte sinon) ; faux client : texte reçu par morceaux, `calls` enregistre les arguments, exception du script levée, script épuisé → `AssertionError` ; `prompts.version` change quand le fichier change.

**Vérifier** : `make lint && make test`

---

## Étape 5 — Moteur Découverte

**Lire** : `05-agent-decouverte.md` en entier, `schemas/tools-discovery.json`, `schemas/brief.schema.json`, `examples/brief-*.json`.

**Produire** : `backend/app/discovery.py`, `tests/test_discovery.py`, `tests/test_brief.py`. Créer aussi `backend/app/build.py` avec seulement `start(session_id, instruction=None)` vide (complété à l'étape 6), pour que `lancer_construction` puisse l'appeler ; dans les tests de cette étape, le remplacer par un espion.

**Faire** : `validate_brief`, `normalize_project_name`, `add_user_message`, `launch_build`, `discovery_turn(session, text, emit)`, `reopen(session)`.

**Tests** (faux client ; `emit` = ajout dans une liste)

| Scénario (script du faux client) | Attendu |
|---|---|
| `msg(text("Bonjour ?"))` | Événements `text…`, `done` ; `messages` = user, assistant ; `chat_log` = user, assistant |
| `msg(text("A"), tool("set_level", {...}))`, puis `msg(text("B"))` | Événement `level` ; `session.level` ; un `tool_result` par `tool_use` ; `chat_log` assistant = `"A\n\nB"` ; événement `text` `"\n\n"` entre les deux appels |
| `start_build` invalide (action irréversible sans validation), puis `start_build` valide | 1er résultat `is_error` avec le message B4 ; puis phase `building`, `docs/brief-valide.json` écrit et listé, note de lancement **après** le texte du FDE dans `chat_log`, `build.start` appelé une fois, événement `build_started`, puis `done` |
| Exception au 2e appel | `messages` et `chat_log` restaurés ; événements `error` puis `done` |
| `stop_reason="max_tokens"` avec `tool_use` final | Bloc retiré ; note de troncature envoyée ; appel suivant effectué |
| 6 réponses avec outil | Pas de 7e appel |
| Réouverture puis message | Pas de deux messages `user` consécutifs ; bloc `text` ajouté au dernier message |

`test_brief.py` : les trois briefs d'exemple passent ; chaque règle B1 à B4 échoue avec son message ; erreurs de schéma limitées à 10 ; normalisation (`"Tri des Réclamations !"` → `tri-des-reclamations`, `"___"` → `agent-ia`, 40 caractères max).

**Vérifier** : `make lint && make test`

---

## Étape 6 — Moteur Construction

**Lire** : `06-agent-construction.md` en entier.

**Produire** : `backend/app/build.py` complet, `tests/test_build.py`.

**Faire** : `start`, `_guarded` (sémaphore créé à la première utilisation), `cancel(session_id)` (annule et attend), `launch_message(session)`, `compact(messages)`, `end_message(summary)`, `run_build(session_id, instruction)`.

**Tests** (faux client ; dans chaque test, écrire les fichiers par de vrais `tool("write_file", …)` tirés de `demo_dossier_files`)

| Scénario | Attendu |
|---|---|
| Écritures de tout le dossier `poc` en 3 messages, puis `finalize` | Phase `done` ; `summary` ; message de fin dans `chat_log` ; `build_count == 1` |
| `finalize` trop tôt, puis fichiers manquants, puis `finalize` | 1er `tool_result` en erreur listant les fichiers manquants ; événement `note` « Validation refusée » ; fin en `done` |
| Message sans outil | Relance « Continue : … » |
| `max_tokens` avec `write_file` final | Bloc retiré ; note de troncature dans le message suivant (après les `tool_result` s'il y en a) |
| `MAX_BUILD_TURNS = 2` | Phase `error`, message exact |
| `MAX_BUILD_TOKENS_TOTAL` bas | Phase `error`, message exact |
| Exception du client | Phase `error` ; message de `llm.user_message` |
| Reprise : session `error` dont le dernier message est `assistant` | Message retiré ; boucle relancée ; `build_tokens` remis à 0 |
| Modification : session `done` + instruction | Bloc texte ajouté au dernier message `user` ; `chat_log` reçoit l'instruction ; fin en `done` ; `build_count == 2` |
| Compaction : `COMPACT_CHARS` bas | Anciens `content` remplacés ; premier et 8 derniers messages intacts ; second passage sans effet |
| Relance après réouverture : fichiers déjà présents | Message de lancement contenant « Un dossier existe déjà » et la liste |
| Deux constructions avec `MAX_CONCURRENT_BUILDS = 1` | La seconde journalise « En file d'attente » et démarre après la première |
| `cancel` pendant une construction | Tâche terminée ; session non marquée `error` |
| `start` deux fois sur la même session | Seconde → conflit |

**Vérifier** : `make lint && make test`

---

## Étape 7 — API REST et SSE

**Lire** : `04-specs-api.md` en entier, `11-deploiement-vps.md` (démarrage), `08-securite-garde-fous.md` (M1, M2).

**Produire** : `backend/app/main.py`, `tests/test_api.py`, `tests/test_sse.py`. Remonter `--cov-fail-under` à 80.

**Faire**
1. Lifespan dans l'ordre de `11`.
2. Dépendance d'authentification (`hmac.compare_digest`) ; limiteur de connexion en mémoire (5 échecs par minute et par IP).
3. Routes du tableau récapitulatif de `04`. Gestionnaire global d'exceptions → 500 générique + log.
4. SSE : tâche + `asyncio.Queue` + ping toutes les 15 s (durée injectable pour les tests) ; le tour continue si le client se déconnecte.
5. Vue de session (fonction `view(session)`), zip en mémoire avec manifeste.
6. Montage des fichiers statiques en dernier, si `FRONTEND_DIR` existe.

**Tests** (`httpx.AsyncClient` avec `ASGITransport`, faux client)
- Authentification : 401 sans jeton, 200 avec ; `/api/health`, `/api/config`, `/api/login` publics ; 429 au 6e échec ; sans mot de passe, tout passe.
- `/api/config` : champs exacts ; `demo_mode`.
- Parcours complet : créer → message (flux lu jusqu'à `done`) → second message avec `start_build` → attendre `done` (interrogation) → zip : racine `<project_name>/`, `docs/brief-valide.json`, `FDE-MANIFEST.json` avec `level` et `prompt_versions`.
- 409 : message en `building` ; téléchargement en `discovery` ; `resume` en `done` ; `reopen` en `discovery` ; deux messages simultanés sur la même session.
- 400 : message vide, message de 20 001 caractères, `files?path=../x`. 404 : session inconnue, fichier absent.
- Vue : pas de `messages`, `build_messages` ni `brief` ; `cost_usd` `null` puis nombre quand les tarifs sont définis.
- SSE : chaque trame commence par `data: ` ou `: ping` ; la dernière trame de données est `done` ; ping émis quand le faux client attend plus que le délai ; déconnexion du client en cours de tour → la session contient quand même la réponse.
- `reopen` : phase `discovery`, note dans `chat_log`, fichiers conservés.
- Suppression pendant une construction : 204, dossier supprimé, pas de tâche restante.

**Vérifier**
```bash
make lint && make test
make demo &   # puis :
curl -s localhost:8000/api/health && curl -s localhost:8000/api/config
```

---

## Étape 8 — Front web

**Lire** : `14-charte-ui.md` en entier, `reference/frontend/mockup.html` (l'ouvrir), `03-specs-fonctionnelles.md`, `15-tests-et-faux-client.md` (mode démo, scénarios E1 à E10).

**Produire** : `frontend/index.html`, `styles.css`, `app.js`, `frontend/vendor/*`, fin de `fake_llm.py` (`DemoClient`), `tests/e2e/test_ui.py`.

**Faire**
1. Télécharger dans `frontend/vendor/` (dernière version stable de chaque bibliothèque, depuis `https://cdn.jsdelivr.net/npm/`) : `marked/marked.min.js` → `marked.min.js` ; `dompurify/dist/purify.min.js` → `purify.min.js` ; `mermaid/dist/mermaid.min.js` → `mermaid.min.js`. Vérifier dans un navigateur que chaque fichier définit bien `marked`, `DOMPurify`, `mermaid` en global (si le chemin a changé dans une version récente, prendre le build UMD équivalent). Noter versions et URL dans `vendor/VERSIONS.txt`. Si le téléchargement est impossible, le noter dans « Blocages » et charger depuis le CDN avec version épinglée, en ajoutant `https://cdn.jsdelivr.net` à `script-src` dans le `Caddyfile`.
2. `styles.css` : reprendre le CSS de la maquette, puis ajouter `.modal`, `.toast`, `.banner`, `.login-card`, `.retention`.
3. `index.html` : structure de la maquette, sans contenu d'exemple, avec les mêmes identifiants ; scripts en fin de `body`, `app.js` en `type="module"`.
4. `app.js` selon la structure et les comportements de `14`.
5. `DemoClient` selon `15`.
6. Tests Playwright E1 à E10 (marqueur `e2e`), serveur lancé en sous-processus sur un port libre en mode démo.

**Vérifier**
```bash
make lint && make test
pip install playwright && playwright install --with-deps chromium && make test-e2e
```
Puis prendre une capture d'écran de chaque état (accueil, flux, construction, prêt, erreur, mobile) dans `docs/captures/` et les **comparer à la maquette** : mêmes couleurs, mêmes espacements, rien qui déborde. Corriger avant de valider l'étape.

---

## Étape 9 — Docker, CI, sauvegarde

**Lire** : `11-deploiement-vps.md` en entier, `08-securite-garde-fous.md` (conteneur, en-têtes), fichiers de `reference/`.

**Produire** : `backend/Dockerfile`, `docker-compose.yml`, `Caddyfile`, `.env.example` (copies adaptées de `reference/`), `scripts/backup.sh`, `.github/workflows/ci.yml`.

**Vérifier**
```bash
cp .env.example .env.test && sed -i 's/^DOMAIN=.*/DOMAIN=:80/; s/^ACCESS_PASSWORD=.*/ACCESS_PASSWORD=test-password/' .env.test
cp .env.test .env && docker compose up -d --build && sleep 15
docker compose ps                                   # app : healthy
curl -s localhost/api/health                        # {"status":"ok",...}
curl -s -o /dev/null -w "%{http_code}" localhost/api/sessions                              # 401
curl -s -H "X-Access-Token: test-password" localhost/api/sessions                          # []
curl -sI localhost/ | grep -i -E "content-security-policy|x-frame-options"
docker compose exec app id -u                       # 1000
docker compose exec app sh -c "touch /srv/x" ; echo $?   # non nul (lecture seule)
./scripts/backup.sh && ls backups/
docker compose down
```
Vérifier aussi le streaming à travers Caddy : relancer avec `ACCESS_PASSWORD=` et `FDE_FAKE_LLM=1` ajoutés à `.env`, créer une session, envoyer un message avec `curl -N`, constater que les lignes `data:` arrivent une à une. Supprimer `.env` et `.env.test` à la fin.

---

## Étape 10 — Essai réel (clé API)

**Si `ANTHROPIC_API_KEY` est absente** : noter « en attente de clé » dans `PROGRESS.md` pour les étapes 10 à 12, passer à l'étape 13 et y traiter tout ce qui ne demande pas de clé.

**Plafond** : 300 000 tokens au total.

**Faire** (script jetable `scripts/smoke_real.py`, non livré)
1. `llm.check_models()` → `True` pour les deux modèles. Sinon : arrêter, noter l'identifiant refusé dans « Blocages » (les identifiants par défaut se changent par `MODEL_DISCOVERY` / `MODEL_BUILD`).
2. Créer une session, jouer deux tours de découverte réels (« Je veux un agent qui résume mes e-mails chaque matin », puis une réponse plausible).
3. Contrôler : texte reçu par morceaux ; un `set_level` au plus tard au 2e tour ou une question sur le niveau ; ligne d'avancement en italique ; au plus 2 questions par message ; `cache_read_input_tokens > 0` au 2e appel (sinon vérifier `with_cache` et la position de `cache_control`).
4. Reporter les tokens consommés dans `PROGRESS.md`.

**Vérifier** : `python scripts/smoke_real.py` se termine avec le code 0 et affiche les contrôles réussis.

---

## Étape 11 — Évaluations d'entretien

**Lire** : `10-evaluations.md` (niveau 2), `prompts/persona-simulator.md`, `prompts/judge-interview.md`, `evals/personas.jsonl`.

**Plafond** : 1 500 000 tokens par exécution ; **3 exécutions complètes au maximum**.

**Produire** : `evals/run_interview_evals.py`, `tests/test_interview_evals.py` (fonctions de notation D1 à D9 testées sur des transcriptions fabriquées, sans API).

**Faire**
1. Écrire le script : pour chaque persona, session dans un dossier temporaire, boucle simulateur ↔ `discovery_turn` réel (avec `build.start` neutralisé), arrêt au `start_build` accepté ou à 40 messages du FDE.
2. Notation D1 à D9 + juge ; rapport `evals/reports/<horodatage>/report.md` et `report.json` (par persona : niveau, nombre de questions, vérifications, notes, points faibles, `suggestion_prompt` ; puis synthèse et verdict global).
3. Exécuter. Si les seuils ne sont pas atteints : modifier **uniquement** `backend/app/prompts/discovery-system.md` en s'appuyant sur les `suggestion_prompt` et les vérifications en échec ; consigner dans « Réglages des prompts » (date, constat, modification, effet) ; relancer **seulement les personas en échec** (`--personas`), puis une exécution complète de confirmation.
4. Après 3 exécutions complètes sans atteindre les seuils : arrêter, consigner l'état exact dans « Blocages », continuer.

**Vérifier** : `make test` ; `make eval-interview` produit un rapport dont le verdict est « RÉUSSI », ou le blocage est documenté.

---

## Étape 12 — Évaluations de dossier

**Lire** : `10-evaluations.md` (niveau 3), `examples/dossier-extraits.md`, `prompts/judge-dossier.md`, `07-blueprints-dossier.md`.

**Plafond** : 6 000 000 tokens par exécution ; une exécution complète (3 niveaux), puis **au plus 2 reprises limitées aux niveaux en échec**.

**Produire** : `evals/run_dossier_evals.py`, rapport archivé.

**Faire**
1. Écrire le script (X1 à X6). Le juge reçoit l'arborescence et le contenu des fichiers, chacun tronqué à 6 000 caractères, dans la limite de 300 000 caractères au total (priorité : `docs/`, `app/`, `.env.example`, `docker-compose.yml`, `README.md`).
2. Exécuter sur les trois briefs. Conserver un zip de chaque dossier dans `evals/reports/<horodatage>/`.
3. Pour chaque échec, chercher la cause dans cet ordre : (a) règle du validateur trop stricte ou fausse → corriger le code et son test ; (b) défaut récurrent du modèle → ajuster `backend/app/prompts/build-system.md` ; (c) limite trop basse (`MAX_BUILD_TURNS`, `BUILD_MAX_TOKENS`) → ajuster le défaut et le noter. Consigner chaque réglage.
4. Reporter dans « Consommation de tokens » : tokens et durée par niveau, nombre de rejets de `finalize`. Ces chiffres alimentent la section « Coûts » du README.

**Vérifier** : seuils de `10` (X1, X3, X5 pour les trois niveaux ; juge ≥ 3,5), ou blocage documenté après les 2 reprises.

---

## Étape 13 — Durcissement, documentation, livraison

**Lire** : `08-securite-garde-fous.md`, `13-definition-of-done.md`.

**Faire**
1. Revue de sécurité : pour chaque menace M1 à M11, une ligne dans `docs/securite.md` avec la preuve (nom du test ou extrait de configuration).
2. Essais d'exploitation avec Docker : redémarrage pendant une construction en mode démo → session `error` → « Reprendre » fonctionne ; sauvegarde puis restauration → les projets sont retrouvés ; purge avec `RETENTION_DAYS=1` sur une session vieillie artificiellement.
3. `README.md` final : présentation ; captures d'écran ; installation en 5 commandes ; configuration (tableau des variables) ; utilisation ; exploitation (logs, mise à jour, sauvegarde, restauration, surveillance) ; sécurité ; données (envoi à l'API Anthropic, conservation) ; coûts constatés par niveau ; limites connues (mono-worker, pas de multi-utilisateur, pas d'import de documents, estimation de coût simplifiée) ; développement (`make demo`, tests, évals).
4. `CHANGELOG.md` : version 1.0.0.
5. Dérouler `13-definition-of-done.md` ; cocher chaque ligne ou documenter l'écart.
6. `git tag v1.0.0`.

**Vérifier** : `make lint && make test && make test-e2e && docker compose build` ; `grep -rI "sk-ant-" . --exclude-dir=.git --exclude-dir=specs --exclude-dir=.venv --exclude-dir=tests` ne renvoie rien ; la checklist est complète.
