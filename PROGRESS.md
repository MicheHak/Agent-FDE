# PROGRESS — Agent FDE

## Étapes

| Étape | Titre | Fait | Date | Commit |
|---|---|---|---|---|
| 0 | Socle du dépôt | [x] | 2026-12-08 | `etape-00` |
| 1 | Configuration, logs, stockage | [x] | 2026-12-08 | `etape-01` |
| 2 | Chemins sûrs et outils de fichiers | [x] | 2026-12-08 | `etape-02` |
| 3 | Blueprints et validateur | [x] | 2026-12-08 | `etape-03` |
| 4 | Client LLM et faux client | [x] | 2026-12-08 | `etape-04` |
| 5 | Moteur Découverte | [x] | 2026-12-08 | `etape-05` |
| 6 | Moteur Construction | [x] | 2026-12-08 | `etape-06` |
| 7 | API REST et SSE | [x] | 2026-12-08 | `etape-07` |
| 8 | Front web | [x] | 2026-12-08 | `etape-08` |
| 9 | Docker, CI, sauvegarde | [ ] | | |
| 10 | Essai réel (clé API) | [ ] | | |
| 11 | Évaluations d'entretien | [ ] | | |
| 12 | Évaluations de dossier | [ ] | | |
| 13 | Durcissement, documentation, livraison | [ ] | | |

La colonne « Commit » donne le préfixe du message de commit de l'étape.

## Environnement

Python 3.12.3 · Docker 29.1.3 · Docker Compose 2.40.3 · git 2.43.0 · `make` absent (les commandes du Makefile sont lancées directement depuis `.venv`).

## Décisions

- `pyproject.toml` : `ruff` exclut `harness/` et `specs/`, qui ne font pas partie du produit.
- `Makefile` : ajoute `.venv/bin` au `PATH`.
- Étape 7 : `--cov-fail-under` remonté à 80 dans le `Makefile`.
- `new_session()` ne persiste pas : l'appelant appelle `save()`. Une session illisible est ignorée (log `storage.unreadable`) ; `out_dir()` lève `ValueError` sur un identifiant invalide.
- `config.py` : un entier invalide est mémorisé dans `invalid_vars`, journalisé en `WARNING` par `setup_logging()` (les logs ne sont pas encore configurés à l'import).
- `pyproject.toml` : `src = ["backend"]` pour que `ruff` classe `app` en paquet local.
- Les tests importent `referencing` (dépendance de `jsonschema`, non ajoutée aux listes) pour résoudre le `$ref` vers le schéma du brief.
- `safe_rel_path(path, output_dir)` reçoit le dossier de sortie, nécessaire à son étape 7.
- `tools.execute` ne persiste pas la session : l'appelant appelle `save()`. Une exception imprévue ne renvoie que son type (pas de chemin serveur ni de contenu).
- `write_file` convertit `\r\n` et `\r` en `\n`. `delete_file` n'émet pas d'événement et laisse les dossiers vides.
- `blueprints.render` : les lignes « Minimum de cas… » (valeurs du niveau demandé) closent chaque bloc de niveau.
- Validateur : les « <path> : fichier non lisible en UTF-8 » précèdent V1 (V5 lit aussi ces fichiers) ; liens symboliques ignorés ; V13 numérote les lignes à l'intérieur du diagramme ; un bloc Mermaid jamais fermé n'est pas compté.
- `llm.stream_message` : `on_text` est une fonction synchrone (l'appelant pousse dans une file avec `put_nowait`) ; sans elle, `text_stream` est quand même vidé.
- `llm.check_models` journalise `models.check_failed` avec le modèle et le seul type d'erreur ; toute exception donne `False`.
- `FakeClient.calls` garde une copie profonde des arguments : l'historique modifié ensuite ne change pas les assertions.
- `validate_brief` cumule les erreurs de schéma (10 au plus) et les règles B1 à B4 : sinon B2 ne serait jamais signalée en `poc` (le schéma exige déjà 2 cas).
- `set_level` avec un niveau hors liste renvoie un `tool_result` en erreur, sans rien enregistrer.
- `discovery_turn` ne prend pas de verrou : le verrou par session sera posé par l'API (étape 7).
- `build.cancel` est asynchrone (il attend la fin de la tâche), donc `discovery.reopen` l'est aussi.
- `build.start` lève `build.BuildConflict` si une construction est en cours (409 à brancher à l'étape 7).
- La phase ne passe à `building` qu'au démarrage de `run_build` : en file d'attente, une reprise ou une modification garde `error` ou `done`. À traiter à l'étape 7 (vue renvoyée en 202).
- Les échecs par budget ou nombre de tours sont journalisés en `build.error` (`error` = `token_budget` ou `max_turns`).
- API : `create_app()` porte l'état en mémoire (verrous, tours, échecs de connexion) ; `/docs` et `/openapi.json` sont désactivés ; un corps de requête invalide donne 400 (et non 422).
- Une reprise ou une modification passe la session en `building` dès la réponse 202, même en file d'attente. La demande de modification n'entre dans `chat_log` qu'au démarrage de la tâche : un redémarrage pendant l'attente la perd.
- La suppression annule aussi le tour d'entretien en cours, pour qu'il ne recrée pas le dossier.
- Mode démo : `DemoClient` ralentit aussi le texte d'entretien (30 ms par morceau) pour que le flux soit visible.
- Front : chaque projet de la liste a un bouton « × » ; le message d'accueil reste affiché en tête de conversation ; l'en-tête compte les tokens d'entrée avec le cache.
- Front : les diagrammes Mermaid (SVG assaini par Mermaid en mode `strict`) sont insérés sans repasser par DOMPurify.
- Captures de `docs/captures/` régénérées avec `FDE_CAPTURES=docs/captures pytest -m e2e`.
- `playwright==1.65.3` ajouté à `requirements-dev.txt`. Les tests e2e appliquent la CSP de `specs/reference/Caddyfile` à la page.
- Étape 9 : `.gitignore` ignore aussi `.env.*` (sauf `.env.example`) pour que le `.env.test` des vérifications ne soit pas commité.
- CI : `pytest -m "not e2e"` explicite (aucune exclusion par défaut dans `pyproject.toml`) ; le job `docker` copie `.env.example` en `.env`, exigé par `env_file`.
- Évals d'entretien (D1 à D9) : le « récapitulatif » est le dernier message du FDE avant l'accord de l'utilisateur ; le texte émis pendant le tour du `start_build` ne compte ni en D4 ni en D5. D3 se mesure à la fin de chaque tour.
- D5 : les 10 intitulés sont lus dans `discovery-system.md` ; la première moitié d'un intitulé double (« → », « / ») suffit ; la ligne d'avancement en italique est ignorée pour « se termine par une question ».
- D4 utilise la plage du niveau retenu. Une erreur d'appel ou un budget dépassé donne un rapport partiel et le verdict « ÉCHEC ».
- Évals de dossier : X3 échoue aussi sans aucun conteneur ou avec un conteneur arrêté en erreur ; X4 vise le premier service qui a une clé `build` ; X3 à X5 ne sont pas joués si X1 échoue. Un contrôle non exécuté ne vaut pas réussite (`--skip-docker` donne « ÉCHEC »).
- Évals de dossier : le plafond compte tous les tokens (cache compris) et est vérifié avant chaque appel ; le niveau interrompu n'apparaît pas dans le rapport, son zip est conservé. « Durée » = durée de la construction seule. Jamais lancées sur l'API ni sur Docker.

## Écarts aux specs

- Étape 8 : `playwright install --with-deps chromium` non exécuté jusqu'au bout (le node de Playwright demande `libatomic`, et son hôte de téléchargement n'est pas autorisé). Les tests e2e utilisent le node et le Google Chrome du système en repli.
- Étape 8 : `marked` 18 n'a plus de `marked.min.js` ; build UMD `lib/marked.umd.min.js` repris sous ce nom.
- Étape 8 : captures comparées à la maquette par l'agent ; la recette visuelle humaine reste à faire.
- `make` n'étant pas installé, le `Makefile` n'a pas été exécuté ; ses commandes `install`, `lint` et `test` l'ont été à la main.
- Logs `discovery.level` et `discovery.build_started` : le champ `level` de la spec 09 est nommé `project_level`, `level` étant déjà la sévérité de chaque ligne JSON.
- Restauration après erreur : copie complète de `messages` au lieu de `del messages[n_msg:]`, qui laisserait le texte ajouté au dernier message après une réouverture.
- `add_user_message` fusionne aussi avec un dernier message `user` au contenu texte (tour interrompu), pour ne jamais avoir deux `user` consécutifs.
- Étape 13, point 2 : essais d'exploitation faits sans Docker (`tests/test_exploitation.py` : vrai serveur Uvicorn en mode démo, arrêt par SIGTERM ; sauvegarde et restauration avec un faux `docker` sur un dossier temporaire, `chown` neutralisé). Restent à jouer avec Docker : volume réel, image `alpine`, `chown`, `docker compose restart`.
- Étape 13, point 3 : la section « Coûts constatés » du README ne contient aucune mesure (étapes 10 à 12 en attente de clé). À remplir après l’étape 12.

## Blocages

- Étape 9 (non cochée) : `docker compose up -d --build` échoue avec `permission denied ... /var/run/docker.sock` (l'utilisateur `agent` n'est pas dans le groupe `docker`). Aucune commande « Vérifier » qui demande le démon n'a été exécutée : build de l'image, healthcheck, en-têtes, UID, lecture seule, sauvegarde, streaming à travers Caddy. Faits : fichiers produits, `tests/test_deploy.py` et `docker compose config -q` au vert. Reprise : donner l'accès au démon, puis rejouer tout le bloc « Vérifier ».

- Étapes 10 à 12 : en attente de clé (`ANTHROPIC_API_KEY` absente). Aucune vérification réelle exécutée ; elles restent non cochées dans le tableau ci-dessus.
- Étape 11 : en attente de clé. Aucune évaluation d'entretien exécutée ; la partie réalisable sans clé est reportée à l'étape 13.
- Étape 12 : en attente de clé. Aucune évaluation de dossier exécutée ; la partie réalisable sans clé (`evals/run_dossier_evals.py`) est reportée à l'étape 13.
- Étape 9, retouche d'examen 1/3 (2026-12-08) : fondée mais inapplicable, `docker version` répond encore `permission denied`. Étape laissée non cochée. Seuls `tests/test_deploy.py` (7/7) et `docker compose config -q` ont été rejoués. Les fichiers de l'étape sont dans le commit `25ef887` (le rapport a examiné `a9a685c`, de l'étape 12). La sauvegarde demande aussi l'image `alpine`, absente des images autorisées.
- Étape 9, retouche d’examen 1 du second rapport (2026-12-08) : même blocage (`docker version` : `permission denied`). Rien à corriger depuis le dépôt ; étape laissée non cochée jusqu’à l’action humaine (accès Docker, image `alpine`).

## Réglages des prompts

Aucun.

## Consommation de tokens

Aucun appel réel à l'API.
