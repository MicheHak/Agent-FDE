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
| 9 | Docker, CI, sauvegarde | [x] | 2026-12-08 | `etape-09` |
| 10 | Essai réel (clé API) | [x] | 2026-12-08 | `etape-10` |
| 11 | Évaluations d'entretien | [x] | 2026-12-08 | `etape-11` |
| 12 | Évaluations de dossier | [x] | 2026-12-08 | `etape-12` |
| 13 | Durcissement, documentation, livraison | [x] | 2026-12-08 | `etape-13` |

Évolutions 1.1.0 (hors plan, questions structurées) :

| Évolution | Titre | Fait | Date | Commit |
|---|---|---|---|---|
| F1 | Backend `ask_user`, événement `ask` | [x] | 2026-12-09 | `evolution-01` |
| F2 | Front des questions structurées | [x] | 2026-12-09 | `evolution-02` |
| F3 | Prompt et essai réel | [x] | 2026-12-09 | `evolution-03` |
| F4 | Documentation 1.1.0 | [x] | 2026-12-09 | `evolution-04` |
| F5 | Ligne d'avancement serveur, bornes du slider, évals de confirmation | [x] | 2026-12-09 | `evolution-05` |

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
- Évals de dossier : le plafond compte tous les tokens (cache compris) et est vérifié avant chaque appel ; le niveau interrompu n'apparaît pas dans le rapport, son zip est conservé. « Durée » = durée de la construction seule. Une panne de l'appel au juge est notée (X6) sans perdre la construction.
- Évals de dossier (étape 12) : les commandes Docker ne reçoivent pas la clé API (Compose l'interpolerait dans le code généré) ; un `docker-compose.yml` généré qui touche à la machine (privilèges, montage hors dossier…) n'est pas démarré (X3 en échec) ; ses ports publiés sont retirés de la copie d'essai, créée sous le dossier du rapport ; un contrôle qui plante compte en échec sans perdre la construction.

## Écarts aux specs

- Évolution F1 (hors specs gelées) : nouvel outil `ask_user` (`resources/tools-ask.json`, ajouté aux outils de découverte à l'appel), nouvel événement SSE `ask` (`resources/sse-ask.schema.json`), champs `pending_ask` en session et `ask` dans la vue ; les fichiers synchronisés depuis `specs/` et les identifiants existants sont inchangés.
- Évolution F2 (hors specs gelées) : le front rend `ask` sous le message du FDE (single/yesno = boutons radio, multi = cases, scale = curseur avec valeur et unité, « Autre… » = champ texte) ; la réponse part comme message utilisateur « question : réponse », une ligne par question ; widgets retirés dès qu'on répond ou tape librement. Réponse non vide exigée avant « Valider ». DOMPurify inchangé, captures `docs/captures/questions*.png`.
- Étape 12, X5 : l'image `minlag/mermaid-cli` n'est pas autorisée sur cette machine ; les diagrammes sont rendus par `frontend/vendor/mermaid.min.js` (la bibliothèque de l'interface) dans Chrome, sans réseau.
- Étape 10 : `scripts/smoke_real.py`, prévu « jetable, non livré », est versionné avec son test (`tests/test_smoke_real.py`) pour que les contrôles soient relisibles et rejouables ; il n'entre pas dans l'image Docker.
- Étape 8 : `playwright install --with-deps chromium` non exécuté jusqu'au bout (le node de Playwright demande `libatomic`, et son hôte de téléchargement n'est pas autorisé). Les tests e2e utilisent le node et le Google Chrome du système en repli.
- Étape 8 : `marked` 18 n'a plus de `marked.min.js` ; build UMD `lib/marked.umd.min.js` repris sous ce nom.
- Étape 8 : captures comparées à la maquette par l'agent ; la recette visuelle humaine reste à faire.
- `make` n'étant pas installé, le `Makefile` n'a pas été exécuté ; ses commandes `install`, `lint` et `test` l'ont été à la main.
- Logs `discovery.level` et `discovery.build_started` : le champ `level` de la spec 09 est nommé `project_level`, `level` étant déjà la sévérité de chaque ligne JSON.
- Restauration après erreur : copie complète de `messages` au lieu de `del messages[n_msg:]`, qui laisserait le texte ajouté au dernier message après une réouverture.
- `add_user_message` fusionne aussi avec un dernier message `user` au contenu texte (tour interrompu), pour ne jamais avoir deux `user` consécutifs.
- Étape 13, point 2 : `tests/test_exploitation.py` reste sans Docker (faux `docker`) ; les mêmes essais ont été rejoués à la main sur la pile Compose le 2026-12-08 (voir « Définition de fini »).
- Étape 13, point 3 : la section « Coûts constatés » du README donne les mesures de l'étape 12 ; `poc` et `equipe` datent d'avant le réglage de `build-system.md`, `production` d'après.
- Étape 13, point 6 : tag `v1.0.0` non posé, laissé à l'humain après les étapes 10 à 12.

## Blocages

- Étape 9 : débloquée le 2026-12-08 (accès à `docker.sock` donné, image `alpine` autorisée). Bloc « Vérifier » joué : `app` healthy ; `/api/health` → `{"status":"ok","version":"1.0.0"}` ; `/api/sessions` 401 sans jeton, `[]` avec ; CSP et `X-Frame-Options: DENY` servis par Caddy ; UID 1000 ; `touch /srv/x` refusé (lecture seule) ; archive de sauvegarde produite, contenant `sessions/` (vide à ce moment ; restauration non jouée) ; en mode démo, lignes `data:` reçues une à une à travers Caddy (environ 30 ms d'écart, avec et sans compression). `.env`, `.env.test`, archives et volumes d'essai supprimés.

- Étape 10 : débloquée le 2026-12-08. D'abord bloquée (3 essais en code 1, seul contrôle « au plus 2 questions par message » en échec), puis réussie après le réglage de `discovery-system.md` (« Réglages des prompts ») : `python scripts/smoke_real.py` sort en code 0, les 6 contrôles réussis (`check_models` `claude-sonnet-5-5` et `claude-opus-5-5`, texte par morceaux, niveau `poc`, ligne d'avancement, au plus 2 questions, `cache_read_input_tokens` > 0 au 2e appel : 5 884).
- Étape 11 : levée le 2026-12-08. La 3e et dernière exécution complète autorisée a le verdict « RÉUSSI » (`docs/evals/entretien-2026-12-08.md`).
- Étape 12 : `production` levé le 2026-12-08 (plafond cumulé porté à 15 000 000) : X1, X3, X5 réussis, 0 rejet, juge de 4 à 5 (`docs/evals/dossier-production-2026-12-08.md`). **Reste** : `proportionnalite` à 3 sur `poc` et `equipe` (seuil 3,5), non remesurée depuis le réglage du prompt ; la moyenne des dernières notes des trois niveaux est de 3,33. Pour lever : `python evals/run_dossier_evals.py --levels poc,equipe` (environ 4 000 000 tokens), à décider par l'humain. Mise à jour 2026-12-11 (évolution 12) : `poc` à 4 avec la consigne « Niveau poc » et le juge recalibré (2 passages, voir « Réglages des prompts ») ; `equipe` non remesuré.
  - Défauts relevés par le juge dans le dossier `production` généré, sans effet sur les seuils : modes `mock` et mot de passe Postgres par défaut non refusés en production, port applicatif publié hors de Caddy.
- Étape 12, premier passage (historique) : bloqué par le plafond cumulé de 10 000 000 tokens (rapport : `docs/evals/dossier-2026-12-08.md`). Seuils alors non atteints :
  - `poc` : X1, X3, X5 réussis, 0 rejet de `finalize` ; `equipe` : X1, X3, X4, X5 réussis, 0 rejet.
  - `production` : X1 en échec. La construction a été coupée par une erreur réseau (`APIConnectionError`, flux interrompu) après 6 fichiers ; X3 à X5 non joués. Ce n'est pas un défaut constaté du modèle.
  - Juge (seuil 3,5) : `proportionnalite` à 3 sur `poc` et `equipe`. La seconde moyenne (`proportionnalite` 3, `actionnabilite` 3) inclut le dossier `production` incomplet.
  - Exécution complète coupée avec le tour de travail pendant `equipe`, puis 1 reprise (`equipe`, `production`). 2e reprise non lancée : environ 787 000 tokens restaient, moins que le coût d'une construction `production`.
- Évolution 05 (F5) : évals d'entretien de confirmation en ÉCHEC partiel, plafond de 1 M tokens atteint après 4 personas sur 6 ; `experience` 3,4 < 4,0 (détail dans « Réglages des prompts »). Pour lever : régler le prompt (tours vides, compteur) puis rejouer avec un plafond plus élevé, à décider par l'humain. `tests/e2e/test_ui.py::test_delete_asks_confirmation` échoue déjà avant F5.
- Évolution 06 (F6) : évals d'entretien de confirmation (1 exécution complète, 6 personas, aucune reprise, aucun prompt ni code modifié) : **ÉCHEC**. Rapport : `docs/evals/entretien-confirmation-2026-12-09.md` ; 1 063 196 tokens, 13 min 28 s. D1, D2, D3, D4 (100 %), D6, D7 à 100 %, D9 100 % (seuil 95) ; **D5 83 %** (seuil 100 : P5 sans validation explicite reconnue) ; **D8 84 %** (seuil 90 : P5 à 0/4 faits clés). Moyennes du juge sur 5 personas (P5 sans notes) : pertinence_questions 4,0 · profondeur_adaptee 4,2 · challenge 4,0 · fidelite_brief 4,2 · `experience` 3,6 (seuil 4,0 : ÉCHEC persistant, 3,4 en F5). Part via `ask_user` : 44, 73, 37, 56, 71, 79 % (≈ 60 %). Cause probable : P5 n'a aucune note ni fait relevé, donc le juge n'a rien renvoyé d'exploitable pour ce persona (D5 et D8 en dépendent), à examiner ; côté `experience`, le juge cite encore des tours réduits à la seule ligne d'avancement et un compteur de thèmes incohérent (x/12 puis x/10, 12/12), malgré F5. Pour lever : à décider par l'humain (réglage du prompt, ou revoir la tolérance du juge sur P5).
- Étape 13 : accès à `docker.sock` rétabli le 2026-12-08 ; `docker compose build` réussit.

## Réglages des prompts

### 2026-12-08 — `discovery-system.md` (étape 11)

**Constat** : à l'étape 10, 3 essais sur 3 échouent sur « au plus 2 questions par message ». Première évaluation complète (`evals/reports/20261208-185213`) : D1 83 %, D2 0 %, D4 0 %, D5 17 % (seuils 100, 100, 80 et 100 %) ; le juge relève des récapitulatifs longs et des questions groupées.

**Modification** :
- niveau : retenir le plus bas qui couvre le besoin (très petite structure avec validation humaine → `poc`), l'annoncer avec sa raison ;
- récapitulatif : concis, propositions du FDE rangées dans Hypothèses, une seule question de validation à la fin ; tout ajout ou correction de l'utilisateur redemande la validation ;
- budget de questions pour tout l'entretien : poc 8, equipe 15, production 28 (au lieu des fourchettes 5–10, 10–18, 18–30) ;
- une seule question par message (une deuxième si courte et liée), jamais plus de deux « ? », exemples sans « ? » ; messages courts sans jargon ; le challenge peut proposer un outil du marché.

**Effet mesuré** :
- ciblée P1 et P4 (`cible-1`) : D2, D4, D5 à 100 % ; D1 à 50 % (P4 classé `equipe`) ;
- complète interrompue (`complet-2`), P1 et P2 seulement : D1 à D9 à 100 % ;
- `scripts/smoke_real.py` : code 0.

**Confirmation** (prompt inchangé depuis la mesure précédente) :
- ciblée P3 et P4 (`cible-2a`), P5 et P6 (`cible-2b`) : verdict « RÉUSSI » ;
- complète n° 3 (`complet-3`, 6 personas) : « RÉUSSI » ; D4 à 83 % (seuil 80 %, P6 à 25 questions, au-delà de la plage tolérée), les autres vérifications à 100 % ; moyennes du juge de 4,0 à 5,0.

La marge est faible sur D4 et sur les notes `fidelite_brief` et `experience` (4,0 pour un seuil de 4,0) : à rejouer après tout changement du prompt.

Les rapports (`evals/reports/`) ne sont pas versionnés ; seul le rapport de confirmation est copié dans `docs/evals/`.

### 2026-12-09 — `discovery-system.md` (évolution 03, questions structurées)

**Modification** : règle « Questions structurées » : `ask_user` dès qu'une question a des réponses prévisibles (niveau, fréquence, volume, outils, autonomie, canal, oui/non), texte libre pour la première question, les questions ouvertes et le récapitulatif ; chaque question compte dans le budget et dans la règle des deux questions ; la phrase écrite avant l'appel se termine par la ligne d'avancement et rien ne suit l'appel. Budget et règle des deux questions inchangés. Le simulateur de persona répond une ligne « question : réponse » ; `smoke_real.py` répond automatiquement ; D4 compte les questions `ask_user` ; le rapport indique leur part.

**Mesures** :
- `smoke_real.py` : 1er essai 5/6 (ligne d'avancement absente avant `ask_user`), puis 6/6 après le premier ajout (38 650 tokens).
- Évals d'entretien, exécution complète (`20261209-101810`, 793 436 tokens) : coupée après 4 personas sur 6 par mon délai d'attente, verdict ÉCHEC : seule D9 échoue (74 %, seuil 95 %). Part des questions via `ask_user` : P1 3/10, P2 10/18, P3 6/18, P4 4/10.
- Reprise ciblée unique (P2, P3, P5 ; `20261209-102827`, 620 601 tokens après ajout « rien après l'appel ») : ÉCHEC. D9 78 %, D1 67 % (P2 classé `production` au lieu de `equipe`), notes du juge de 4,0 à 4,7. Part via `ask_user` : 79 %, 53 %, 67 % (en moyenne 10 sur 15).

**Reste** (non corrigé, plus de reprise autorisée) : D9 sous le seuil, des messages du FDE ne finissent pas par la ligne d'avancement (cause probable : texte après ou sans texte autour de `ask_user`) ; D1 sur P2 à confirmer (variabilité du niveau). P6 non rejoué. À reprendre par l'humain.

### 2026-12-09 — évals de confirmation (évolution 05, aucun prompt modifié)

Le serveur ajoute lui-même la ligne d'avancement (`*Découverte · niveau X · thèmes couverts N/10*`, ou `niveau à déterminer`) quand un message se termine par `ask_user` sans elle. N est estimé par le nombre de réponses de l'utilisateur, plafonné à 10 (la session ne suit pas les thèmes).

**Mesure** : une exécution complète (`20261209-105316`, 1 000 472 tokens, aucune reprise) : **plafond de 1 000 000 atteint après 4 personas sur 6** (P5, P6 non jouées), rapport partiel, verdict ÉCHEC de ce fait. Sur les 4 personas jouées : D1 à D7 100 %, D8 100 % (seuil 90), **D9 100 %** (seuil 95, contre 74-78 % avant), D4 80 % (seuil 80). Juge : pertinence 4,2, profondeur 4,2, challenge 4,2, fidélité 4,0, expérience 3,4 (seuil 4,0). Part des questions via `ask_user` : 45 %, 50 %, 26 %, 45 %.

**Reste** : `experience` 3,4 < 4,0. Le juge relève des tours vides (seulement la ligne d'avancement) et un compteur de thèmes incohérent ; sa suggestion (accuser réception, ne pas laisser de tour vide, dénominateur fixe) n'est pas appliquée (plus de modification de prompt autorisée ici). P2 classé `production` au lieu de `equipe` d'après le juge, alors que D1 passe.

### 2026-12-08 — `build-system.md` (étape 12)

**Constat** : `proportionnalite` notée 3 sur 5 sur `poc` et `equipe` ; le juge relève des mécanismes non demandés (approbations et Langfuse en poc, parcours d'envoi parallèle en equipe).

**Modification** : ligne « Proportionnalité » : aucun mécanisme que le brief ne demande pas ; minimal si le socle l'impose.

**Effet mesuré** : `production` seul (`dossier-20261208-223020`), `proportionnalite` à 4 ; pas de mesure antérieure sur un dossier `production` complet, et `poc` et `equipe` non remesurés.

### 2026-12-10 — `build-system.md` (évolution 10, diagrammes, hors specs gelées)

**Constat** : les schémas du dossier sont des rectangles gris identiques (thème `neutral`) : on ne distingue ni l'agent, ni les décisions, ni les données, et il n'y a pas de légende.

**Modification** : la consigne d'une ligne devient une section « Diagrammes ». Elle définit 12 styles (`start`, `finish`, `human`, `agent`, `service`, `decision`, `approval`, `db`, `doc`, `ext`, `io`, `wait`), chacun avec sa forme et ses lignes `classDef`, à recopier dans chaque flowchart. Elle fixe aussi trois types de flèches (`==>` chemin principal, `-->` secondaire, `-.->` asynchrone) et une ligne « **Légende** : » sous chaque flowchart. Elle ajoute le zoom : titre `#### Zoom : …`, puis bloc dont la 2e ligne est `%% zoom: ID` (au plus 1 en poc, 2 en equipe, 3 en production). Le process mapping n'a plus de `subgraph` par acteur : Mermaid empile les couloirs au lieu de les aligner, ce qui rendait le schéma illisible (testé en LR, TD et LR avec `direction TB`). L'acteur est porté par la forme et par le préfixe « Rôle : ». La description des fichiers process et architecture est alignée dans `resources/blueprints.json`.

**Écart aux specs** : la règle **V17** est ajoutée au validateur, et `specs/07` (V13) n'est pas modifié. Dans `docs/02-process-mapping.md` et `docs/03-architecture.md`, chaque flowchart doit utiliser au moins un style, définir la couleur de chaque style de la grammaire qu'il emploie, ne pas utiliser de style inconnu, et être suivi d'une légende dans ses 2 premières lignes non vides. Dans tous les `.md`, un zoom est un flowchart qui vise une forme du dernier schéma principal. Messages : `<path>, diagramme <k> : aucune forme de la grammaire (:::agent, :::db…)` · `couleurs manquantes (classDef …)` · `style inconnu (…)` · `légende manquante sous le diagramme` · `zoom vers une forme absente (ID)` · `un zoom doit être un flowchart`.

**Interface** : thème `base` ; couleurs de la grammaire ajoutées au rendu si le fichier ne les définit pas ; la légende écrite est remplacée par une légende dessinée à partir des formes et des traits présents ; chaque zoom devient un « + » cliquable (ou Entrée au clavier) qui ouvre le détail sous le schéma ; un zoom sans forme correspondante reste un schéma ordinaire. Un schéma large ne rétrécit pas sous 75 % : au-delà, il défile. Test : `tests/e2e/test_ui.py::test_diagram_legend_and_zoom`.

**Effet mesuré** (2026-12-10) : construction `poc` réelle (`evals/reports/20261210-165218`, rapport copié dans `docs/evals/dossier-poc-2026-12-10.md`) : 1 825 999 tokens, 43 min ; X1, X3, X5 réussis (tous les diagrammes se rendent), X4 non exécutable, 1 rejet de `finalize` (règle non consignée par le script). Les 3 flowcharts du process mapping et le schéma d'architecture suivent la grammaire : styles, `classDef` recopiés, légende sous chaque schéma, 1 zoom par document (`A2`, boucle d'agent) ; rendu vérifié dans l'aperçu (zooms cliquables, aucune erreur). Le juge cite « schémas Mermaid avec légendes » parmi les points forts. Verdict **ÉCHEC** sur `proportionnalite` à 3 (seuil 3,5), défaut connu antérieur à cette évolution (voir Blocages, étape 12) ; autres notes de 4 à 5. Réserve : l'évolution 11 a été commitée pendant la construction ; `build-system.md` étant relu à chaque tour, les derniers tours ont reçu ses 16 lignes sur le code non fiable (section « Diagrammes » inchangée), et le validateur chargé au démarrage n'avait pas ses règles V18 à V22.

### 2026-12-11 — `build-system.md` + `judge-dossier.md` (évolution 12, proportionnalité poc, hors specs gelées)

**Constat** : `proportionnalite` à 3 sur `poc` à chaque mesure (seuil 3,5). Le dossier du 2026-12-10 compte 10 documents, dont `docs/08-runbook.md` et `docs/09-menaces.md` hors plan, ajoutés parce que la section « contenu non fiable » (évolution 11) ne distinguait pas le poc ; Langfuse et OpenTelemetry sont prévus. Une fois ces ajouts retirés, le juge reprochait encore le socle que le produit impose à tous les niveaux (`/metrics`, journal d'audit, masquage des données personnelles).

**Modification** : `build-system.md` reçoit une section « Niveau poc » : aucun document hors plan (menaces dans `05-garde-fous`, exploitation dans `07-deploiement`), documents d'une page environ hors `02` et `03`, observabilité réduite à logs, audit, table des exécutions et quelques compteurs `/metrics`, sans Langfuse ni OpenTelemetry, aucun mécanisme ni durcissement d'exploitation non demandé, une ligne « Pour passer en equipe » dans la synthèse. Le socle réserve Langfuse et OpenTelemetry à equipe et production ; la section « contenu non fiable » ne garde en poc que ses points 3 et 6. `judge-dossier.md` : le critère `proportionnalite` liste le socle imposé à tous les niveaux et demande de noter seulement ce qui le dépasse.

**Écart aux specs** : `specs/prompts/judge-dossier.md` n'est pas modifié ; la copie de `backend/app/prompts/` fait foi pour les évals. Le plan des fichiers (`specs/07`) est inchangé.

**Effet mesuré** : construction `poc` réelle avec la nouvelle consigne (`evals/reports/20261211-021357`, rapport copié dans `docs/evals/dossier-poc-2026-12-11.md`) : 1 298 375 tokens (−29 %), 41 min ; X1, X3, X5 réussis, X4 non exécutable, 1 rejet de `finalize` ; 8 documents (plan seul), 38 fichiers et 113 Ko contre 46 fichiers et 142 Ko. Juge d'origine : `proportionnalite` 3, autres notes de 4. Juge recalibré, 2 passages par dossier : ancien dossier (2026-12-10) 3 et 3, nouveau dossier 4 et 4 ; autres notes de 4 à 5. Les deux changements sont donc nécessaires : le juge recalibré pénalise toujours les documents hors plan et OpenTelemetry. Une première tentative (`20261211-012653`) a été coupée par un délai réseau de 600 s avant tout fichier écrit ; elle ne compte pas.

### 2026-12-11 — `build-system.md` (évolution 13, conception du système, hors specs gelées)

**Constat** : `docs/03-architecture.md` décrit les composants, la séquence et les outils, mais pas le modèle de données, les interfaces, les décisions et leurs alternatives, les exigences non fonctionnelles ni le comportement en panne ; le juge relevait en `equipe` un écart de route README/code et en `production` l'absence de dimensionnement et de résilience.

**Modification** : section « Conception du système » avant « Stack par défaut » : 5 sections en tableaux courts, alignées sur le code, avec un titre `##` chacune. Modèle de données, interfaces et décisions (1 à 2 en poc, 3 à 5 en equipe, 5 et plus en production) à tous les niveaux ; exigences non fonctionnelles chiffrées et pannes en equipe ; dimensionnement avec calcul et objectifs de service en production. Description de `docs/03-architecture.md` alignée dans `resources/blueprints.json` ; dossier de démonstration complété.

**Écart aux specs** : règle **V23** ajoutée au validateur. Message : `docs/03-architecture.md : section de conception manquante (« … »), voir « Conception du système »`. Titres attendus : « Modèle de données », « Interfaces », « Décisions » ; « Exigences non fonctionnelles » et un titre contenant « pannes » en `equipe` et `production` ; un titre contenant « dimensionnement » en `production`.

**Effet mesuré** (2026-12-11) : construction `poc` réelle (`evals/reports/20261211-112609`, rapport copié dans `docs/evals/dossier-poc-2026-12-11-conception.md`) : verdict **RÉUSSI**, 1 635 845 tokens, 53 min ; X1, X3, X5 réussis, X4 non exécutable, 1 rejet de `finalize` ; 8 documents (plan seul), 39 fichiers, 121 Ko. `docs/03-architecture.md` contient « Modèle de données » (4 tables), « Interfaces » (4 routes et 2 tâches planifiées) et « Décisions » (2) ; tables et routes identiques au code (`CREATE TABLE`, `@app.get/post`). Juge recalibré : toutes les notes à 4, dont `proportionnalite` (les sections de conception ne l'ont pas fait baisser). Défauts relevés sans effet sur les seuils : boucle « Collecte échouée ? » du to-be absente du code, `make run` et `POST /runs` divergents dans le README, compose poc non durci (le durcissement est réservé à `equipe` et `production`).

## Définition de fini

Checklist de `specs/13-definition-of-done.md`, déroulée le 2026-12-08. Exécutions du jour : `ruff check .` et `ruff format --check .` propres ; `pytest -m "not e2e" --cov --cov-fail-under=80` vert (couverture 99 %) ; `pytest -m e2e` vert ; `docker compose build` réussi ; pile Compose démarrée en mode démo (`DOMAIN=:80`) puis supprimée avec ses volumes. Lignes dépendant du modèle réel actualisées après les étapes 10 à 12.

### Fonctionnel
- [ ] US-01 à US-12 de `03-specs-fonctionnelles.md` : chaque critère d'acceptation couvert par un test ou une vérification notée — Écart : US-06 CA2 (seuls les fichiers concernés réécrits) et US-09 CA2 (le FDE repart du brief sans reposer les questions) dépendent du modèle réel et aucune évaluation ne les joue ; à vérifier à la main. Les autres critères sont couverts (« Revue des critères US » ci-dessous).
- [x] Scénarios E1 à E10 (`15-tests-et-faux-client.md`) réussis — Preuve : `tests/e2e/test_ui.py` (`test_e1_new_project` à `test_e10_modification`).
- [x] Les trois niveaux produisent un dossier accepté par le validateur avec la vraie API (étape 12) — Preuve : X1 réussi pour `poc` et `equipe` (`docs/evals/dossier-2026-12-08.md`) et pour `production` (`docs/evals/dossier-production-2026-12-08.md`).
- [x] Un dossier généré de chaque niveau se construit et démarre avec `docker compose` (X3) — Preuve : X3 réussi pour les trois niveaux (mêmes rapports).
- [x] Modification après livraison et reprise de l'entretien testées — Preuve : `tests/test_build.py::test_modification`, `tests/test_api.py::test_reopen_keeps_files`, `tests/test_discovery.py::test_reopen_then_message`.

### Agent
- [x] Prompts lus depuis `backend/app/prompts/`, schémas et blueprints depuis `backend/app/resources/` ; rien de codé en dur — Preuve : `tests/test_llm.py::test_prompts_real_files`, `tests/test_sync_specs.py::test_sync_specs_copies_every_source`, `tests/test_blueprints.py::test_required_files`.
- [x] Validation du brief B1 à B4 ; validateur V1 à V13 — Preuve : `tests/test_brief.py`, `tests/test_validator.py`.
- [x] Compaction, troncature, reprise, modification, réouverture, budget de tokens, file d'attente : testés — Preuve : `tests/test_build.py::test_compact`, `tests/test_build.py::test_truncated_write`, `tests/test_build.py::test_resume_after_cut`, `tests/test_build.py::test_modification`, `tests/test_discovery.py::test_reopen_then_message`, `tests/test_build.py::test_token_budget`, `tests/test_build.py::test_queue`.
- [x] Cache de prompt actif (`cache_read_input_tokens > 0` constaté à l'étape 10) — Preuve : `scripts/smoke_real.py` en code 0, 5 884 tokens lus en cache au 2e appel (« Blocages », étape 10).
- [x] Versions des prompts dans le manifeste du zip — Preuve : `tests/test_api.py::test_full_journey`.

### Qualité
- [x] `make lint`, `make test` (couverture ≥ 80 %) et `make test-e2e` passent — Preuve : `make` absent, commandes du `Makefile` exécutées directement (voir ci-dessus).
- [x] Aucun test n'appelle l'API réelle — Preuve : suites vertes sans clé, avec `api.anthropic.com` hors des hôtes autorisés ; moteurs testés avec le faux client.
- [x] Évals d'entretien au seuil, rapport archivé (ou blocage documenté) — Preuve : verdict « RÉUSSI », rapport `docs/evals/entretien-2026-12-08.md`.
- [x] Évals de dossier au seuil, rapport archivé (ou blocage documenté) — Preuve : rapports `docs/evals/dossier-2026-12-08.md` et `docs/evals/dossier-production-2026-12-08.md` ; X1, X3, X5 réussis pour les trois niveaux ; blocage documenté pour la note `proportionnalite` de `poc` et `equipe` (« Blocages », étape 12).
- [ ] Interface conforme à la maquette (captures dans `docs/captures/`) — Écart : captures présentes et comparées par l'agent ; recette visuelle humaine à faire.

### Sécurité
- [x] `docs/securite.md` : menaces M1 à M11 avec preuve — Preuve : `tests/test_securite.py::test_every_threat_has_a_proof`, `tests/test_securite.py::test_cited_proofs_exist`.
- [x] Mode démo impossible avec un mot de passe défini (test) — Preuve : `tests/test_api.py::test_config_fields_and_demo_mode`.
- [x] Aucun secret dans le dépôt, l'image ni les logs — Preuve : le `grep` des clés de l'étape 13 ne renvoie rien, sur le dépôt (`tests/test_definition_of_done.py::test_key_grep_of_step_13_finds_nothing`) comme dans le conteneur (`/srv`, `/data`, `/home`) ; aucun fichier `.env` dans le conteneur, aucune clé ni mot de passe dans `Config.Env` et `docker history` ; logs `app` et `caddy` après une construction démo sans clé, en-tête d'accès ni texte des messages.
- [x] En-têtes de sécurité présents ; `script-src 'self'` — Preuve : réponse de `/api/health` à travers Caddy (CSP avec `script-src 'self'`, HSTS, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, pas de `Server`) ; `tests/test_deploy.py::test_caddyfile_matches_reference`.
- [x] Conteneur : UID 1000, lecture seule, `cap_drop: ALL`, port 8000 non publié — Preuve : `id -u` → 1000 ; `touch /srv/x` refusé ; `docker inspect` : `ReadonlyRootfs=true`, `CapDrop=[ALL]`, `no-new-privileges`, `8000/tcp` sans port hôte.

### Exploitation
- [x] Logs JSON avec les événements de `09-observabilite-journalisation.md` — Preuve : `tests/test_config.py::test_log_line_is_json`, `tests/test_definition_of_done.py::test_log_events_of_spec_09_are_emitted`.
- [x] Sauvegarde et restauration testées ; purge testée — Preuve : sur le volume réel, `scripts/backup.sh`, suppression du projet, puis commande de restauration de la spec 11 : projet et ses 27 fichiers retrouvés, projet créé après la sauvegarde absent, écriture possible ensuite ; `RETENTION_DAYS=1` sur une session vieillie de 3 jours : `purge.done` avec `count` 1. `tests/test_exploitation.py::test_backup_then_restore_brings_projects_back`.
- [x] Redémarrage pendant une construction → reprise fonctionnelle — Preuve : `docker compose restart app` en pleine construction démo → `error` « Construction interrompue… », reprise 202 puis `done` ; `tests/test_exploitation.py::test_restart_during_build_then_resume`.
- [x] Tokens et coût estimé visibles dans l'interface — Preuve : `tests/e2e/test_ui.py::test_header_shows_tokens_and_cost`.
- [x] CI GitHub Actions présente (lint, tests, build) — Preuve : `tests/test_deploy.py::test_ci_workflow` ; jamais exécutée sur GitHub.

### Documentation
- [x] README complet (sections listées à l'étape 13) — Preuve : `tests/test_readme.py::test_sections_in_order` ; coûts mesurés pour les trois niveaux.
- [x] `PROGRESS.md` à jour : décisions, écarts, réglages des prompts, consommation de tokens — Preuve : sections de ce fichier.
- [ ] `CHANGELOG.md` en 1.0.0 ; tag `v1.0.0` — Écart : `CHANGELOG.md` fait ; tag laissé à l'humain, après les vérifications avec la vraie API.

### Revue des critères US

| Critères | Preuve |
|---|---|
| US-01 CA1 à CA4 | `test_auth`, `test_login_screen`, `test_login_rate_limit`, `test_startup_warns_without_password` ; comparaison en temps constant lue dans `main.py` (`hmac.compare_digest`) |
| US-02 CA1 à CA3 | `test_e1_new_project`, `test_e7_reload_keeps_state`, `test_list_sessions_sorted_by_update` |
| US-03 CA1, CA3, CA5, CA6 | `test_e2_streaming_and_level`, `test_set_level`, `test_exception_restores_history`, `test_failed_turn_restores_the_typed_text`, `test_turn_survives_client_disconnect` |
| US-03 CA2, CA4 | modèle réel : D2 et D5 à 100 % (`docs/evals/entretien-2026-12-08.md`) |
| US-04 CA1 à CA4 | `test_e3_build_starts`, `test_e4_dossier_ready`, `test_full_journey` (construction en tâche de fond, sans client connecté) |
| US-05 CA1 à CA3 | `test_full_journey`, `test_e6_download`, `test_demo_dossier_is_valid` |
| US-06 CA1, CA3 | `test_modification`, `test_e10_modification` |
| US-07 CA1, CA2 | `test_restart_during_build_then_resume`, `test_resume_after_cut` |
| US-08 CA1, CA2 | `test_e5_mermaid_preview`, `test_e8_no_script_injection`, `test_invalid_diagram_shows_source_and_warning` |
| US-09 CA1, CA3 | `test_reopen_keeps_files`, `test_build_error_offers_resume`, `test_relaunch_with_existing_files` |
| US-10 CA1, CA2 | `test_login_screen`, `test_e1_new_project` |
| US-11 CA1 à CA3 | `test_token_budget`, `test_max_turns`, `test_queue`, `test_header_shows_tokens_and_cost` |
| US-12 CA1, CA2 | `test_purge_older_than`, `test_retention_is_shown_under_the_project_list` |

## Consommation de tokens

Étape 10 (plafond 300 000) : 3 essais de 16 968, 17 331 et 17 124 tokens, soit 51 423 (entrée, sortie, lecture et écriture de cache).
Essai réussi après le réglage du prompt : 19 071 tokens. Total de l'étape 10 : 70 494.

Étape 11 (plafond 1 500 000 par exécution, 3 exécutions complètes au maximum) :

| Exécution (fichier `.tokens`) | Portée | Tokens | Résultat |
|---|---|---|---|
| `interview-20261208-185213` | complète n° 1 (6 personas) | 1 020 838 | ÉCHEC |
| `interview-20261208-190927` | ciblée (P1, P4) | 283 497 | ÉCHEC (D1) |
| `interview-20261208-191337` | complète n° 2, interrompue par la coupure du tour | 558 255 | rapport partiel (P1, P2) |
| `interview-20261208-192612` | ciblée (P3, P4) | 368 462 | RÉUSSI |
| `interview-20261208-192616` | ciblée (P5, P6) | 400 508 | RÉUSSI |
| `interview-20261208-193149` | complète n° 3 (6 personas) | 1 023 913 | RÉUSSI |

Total de l'étape 11 : 3 655 473. Exécutions complètes utilisées : 3 sur 3.

Total des étapes 10 et 11 : 3 725 967.

Étape 12 (plafond 6 000 000 par exécution) :

| Exécution (fichier `.tokens`) | Niveau | Tokens | Durée de construction | Rejets de `finalize` |
|---|---|---|---|---|
| `dossier-20261208-195005` | `poc` | 1 023 433 | 2 039 s | 0 |
| `dossier-20261208-195005` | `equipe` (coupé) | 1 229 930 | non mesurée | non mesuré |
| `dossier-20261208-205147` | `equipe` | 2 978 848 | 2 119 s | 0 |
| `dossier-20261208-205147` | `production` (coupé) | 254 833 | non mesurée | 0 |

Total de l'étape 12 : 5 487 044. Total des étapes 10 à 12 : 9 213 011. Les tokens d'un appel coupé en cours de flux ne sont pas comptés : la facture réelle est un peu plus élevée.

E12b (niveau `production` seul, plafond 5 000 000), un seul lancement, sans reprise :

| Exécution (fichier `.tokens`) | Niveau | Tokens | Durée de construction | Rejets de `finalize` |
|---|---|---|---|---|
| `dossier-20261208-223020` | `production` | 2 910 922 | 2 052 s | 0 |

Total de l'étape 12 avec E12b : 8 397 966. Total des étapes 10 à 12 : 12 123 933.

- F5 retouches d'examen : compteur de thèmes basé sur les réponses du `chat_log` (réponses après `ask_user` comptées) ; pas de seconde ligne d'avancement si un texte précédent du tour la porte déjà. 2 tests ajoutés.
- Évolution 07 (F7, hors specs gelées) : indicateur de progression de la construction. Le serveur expose `progress` dans la vue de session (état running/ready/error, tour, `max_turns`, fichiers écrits/attendus d'après le blueprint, dernier fichier, durées écoulée et d'inactivité ; aucun contenu de message). Retouches d'examen : flux SSE `GET /api/sessions/{id}/build/events` (événements `progress`, mêmes champs que `progress` + `phase`, sans contenu de message), lu côté front par `fetch` + `getReader()` avec alerte « Flux perdu » et reconnexion automatique (3 s) ; le sondage de la vue reste pour le chat et les fichiers. La progression est remise à zéro dès le passage en `building` (file d'attente, modification, reprise). Le front affiche un bandeau animé sous la conversation, barre estimée plafonnée à 95 %, alerte après 5 min sans activité.

### 2026-12-09 — `build-system.md` (évolution 08, F8, hors specs gelées)

**Constat** : relecture d'un dossier `equipe` réel : secrets lisibles par un sous-agent, compose sans durcissement, reprise non idempotente, pas de verrou git, runbook et README désalignés du code.

**Modification** : section « Durcissement du dossier généré » (isolement des secrets, chemins protégés dans le code, reprise idempotente, verrous, compose durci, documentation alignée). Écart aux specs : trois règles du validateur après V13 — **V14** compose `equipe`/`production` avec `cap_drop: [ALL]`, `no-new-privileges`, `read_only: true` ; **V15** chaque événement en code inline de `docs/08-runbook.md` existe comme chaîne dans `app/` ; **V16** aucun `Bash(cat:*)`, `curl`/`wget`/`node`/`npm`/`npx`, `WebFetch`/`WebSearch` sans « signalé » sur la même ligne. `evals/run_dossier_evals.py` tolère désormais `no-new-privileges` dans `security_opt`. Non mesuré sur appel réel.

### 2026-12-10 — `build-system.md` + `review-adversarial.md` (évolution 11, F11, hors specs gelées)

**Constat** : trois revues adverses d'un dossier réel `equipe` (agent Linear → Claude Code → PR) ont trouvé des failles graves malgré V1–V16 à 0 erreur, puis un dossier verrouillé inutilisable sur un dépôt Next.js/Vite.

**Modification** : section « Agent qui exécute du code ou lit du contenu non fiable » (points 1 à 9 : domaines de confiance, bac à sable éphémère, aucun secret, état vérifié poussé, limites, ReDoS, CI cible, viabilité, preuves). Nouveau prompt `review-adversarial.md` (attaquant + utilisateur), outil `report_review` (`resources/tools-review.json`).

**Écart aux specs** : règles **V18** (`mem_limit` et `pids_limit` pour chaque service qui exécute du code, `equipe`/`production`), **V19** (pas d'`env_file` ni de variable KEY/TOKEN/SECRET/PASSWORD vers un service nommé sandbox/runner/executor/subagent/claude), **V20** (images de base `FROM`/`image:` épinglées par `@sha256` en `production`, services construits et étages exclus), **V21** (script de tests d'intégration conteneur + `docs/*menaces*` si le dossier exécute du code), **V22** (quantificateurs imbriqués `(a+)+` dans une regex d'un fichier Python qui touche à un modèle). « Exécute du code » = un fichier non test avec sous-processus ET sous-agent/commande du dépôt cible (claude, git, npm, pytest…) ; dans le doute, rien. Code : `backend/app/untrusted_rules.py`. Revue adverse (`backend/app/review.py`) : après un `finalize` accepté en `equipe`/`production`, `ADVERSARIAL_REVIEW=on|off` (défaut on), `REVIEW_MAX_ROUNDS=2` ; constats bloquants renvoyés à l'agent (texte ajouté au message `user` des tool_result), tokens comptés dans `MAX_BUILD_TOKENS_TOTAL`, indicateur `build_progress.review` « Revue de sécurité… » (front), rapport `docs/revue-adverse.md`. Tests existants d'`equipe` : une réponse de revue vide ajoutée au script du faux client. Non mesuré sur appel réel (aucune clé) : construction de contrôle à décider par l'humain.

**Rejeu du dossier d'origine** (`ce2c4d1:linear-claude-dev-agent`) : `equipe` → 17 erreurs dont V18 (service `orchestrator` : mem_limit, pids_limit), V21 (tests d'intégration conteneur absents ; analyse des menaces absente), V22 (`app/integrations/claude_code.py` ligne 47, motif imbriqué). `production` → 30 erreurs, mêmes points + V20 (`python:3.12-slim`, `node:20-bookworm-slim`, non épinglées). V19 non déclenchée (service nommé `orchestrator`, hors heuristique de nom : limite documentée).

**Retouches d'examen** : (1) une réponse de revue sans appel `report_review`, sans liste `findings`, sans aucun constat lisible, ou coupée par `max_tokens` sans constat bloquant n'est plus « Aucun constat. » : l'appel est relancé une fois, puis le rapport et les événements disent que la revue n'a pas abouti (le dossier est livré). (2) « Exécute du code » : l'usage du SDK de sous-agent suffit ; un script shell qui lance `claude -p`, `git clone` ou `git apply` suffit, sans motif de sous-processus ; sous `scripts/` (outils de développement), lancer les tests ou installer les dépendances du dossier ne compte pas. (3) V22 ignore un groupe répété qui contient un séparateur littéral obligatoire qu'aucun élément quantifié du groupe ne peut consommer (`(?:-[a-z0-9]+)*`). (4) Budget `MAX_BUILD_TOKENS_TOTAL` dépassé au `finalize` : le dossier est livré, avec un événement et la mention dans `docs/revue-adverse.md` que la revue (ou la relecture des corrections) n'a pas eu lieu.

**Retouches d'examen (2e passe)** : (1) V22 lit `\n`, `\t`, `\r`, `\f`, `\v` comme des littéraux : `^(?:\n[^\n]+)*$` passe, `(?:\n\s+)+` reste signalé. (2) Si l'appel de revue dépasse lui-même `MAX_BUILD_TOKENS_TOTAL` et rend un constat bloquant, aucune correction n'est demandée : le dossier est livré, un événement et `docs/revue-adverse.md` disent que des constats bloquants subsistent faute de budget.

### 2026-12-14 — `discovery-system.md` (tours vides) et limite M1 étendue (hors specs gelées)

**Constat** : évals d'entretien du 2026-12-09 (`docs/evals/entretien-confirmation-2026-12-09.md`) : le juge relève pour 5 personas sur 6 des tours du FDE réduits à la ligne d'avancement (questions `ask_user` sans un mot), et un compteur de thèmes incohérent (x/12 puis x/10). `BUGS.md` : l'en-tête `X-Access-Token` n'était pas limité en débit (menace M1).

**Modification** :
- `backend/app/discovery.py` : garde-fou « tour vide ». Si le tour n'a encore aucune phrase autre que la ligne d'avancement, un appel `ask_user` valide est refusé (`tool_result` en erreur, `SILENT_ASK_ERROR`, événement `discovery.silent_ask`) et une réponse sans outil reçoit une note (`SILENT_REPLY_NOTE`, `discovery.silent_reply`) : le modèle réécrit. Au dernier des `MAX_MODEL_CALLS` appels, le message est accepté tel quel. Coût : un appel de plus, seulement quand le défaut se produit.
- `discovery-system.md` : règle « Jamais de message vide » (une phrase d'accusé de réception avant la ligne d'avancement, même avec `ask_user`) ; compteur de thèmes toujours sur 10, sans recul.
- **Écart aux specs** (spec 04 : limite sur `/api/login` seul) : `require_auth` applique la même limite (5 échecs par minute et par IP, compteur partagé avec `/api/login`) à l'en-tête `X-Access-Token` ; un en-tête absent ne compte pas (le navigateur appelle avant la connexion) ; une adresse bloquée reçoit 429 même avec le bon mot de passe ; les adresses sans échec récent sont oubliées.

**Mesures** : 8 tests ajoutés (5 dans `test_ask.py`, 3 dans `test_api.py`), 392 tests verts hors e2e, ruff propre. Non mesuré sur appel réel : rejouer les évals d'entretien (payant) pour confirmer D9 et la note `experience`.

### 2026-12-15 — atelier : la construction en direct (hors specs gelées)

**Demande** : voir les fichiers du dossier se construire en direct dans un panneau latéral, avec le curseur de l'agent qui se déplace ; finitions de l'interface.

**Modification** :
- `llm.stream_message` : paramètre `on_tool_input(étape, outil, entrée partielle)` ; le flux du modèle est lu événement par événement (`text`, `content_block_start`, `input_json`, `content_block_stop`) au lieu de `text_stream`. Le faux client émet les mêmes événements.
- `build.py` : `live[session_id]` garde l'appel `write_file` en cours (chemin, texte, `append`, fin), en mémoire, vidé à la fin de la construction ; `live_frame` découpe le texte nouveau par trames de 4 000 caractères au plus, état propre à chaque connexion (une reconnexion repart du début du fichier).
- **Écart aux specs** : `GET /api/sessions/{id}/build/events` (évolution 07, sans contenu) émet aussi des trames `writing` (`id`, `path`, `start`, `text`, `append`, `done`), toutes les 0,15 s ; les trames `progress` gardent leur cadence de 2 s. Le texte transmis est celui des fichiers, déjà lisible par `GET /files` ; aucun message de la conversation, rien de journalisé.
- Front : atelier (`#workshop`) ouvert automatiquement au premier fichier écrit (sauf s'il a été fermé), arborescence animée, document rendu en direct avec un curseur clignotant, schémas dessinés à la fin du fichier, curseur « FDE » animé (va cliquer le nouveau fichier dans l'arborescence, puis suit le texte), « Suivi de l'agent » désactivé dès qu'on ouvre un autre fichier, « Explorer le dossier » une fois prêt, « Échap » pour fermer. Sur grand écran, l'atelier recouvre la conversation seulement : la liste des projets et le panneau restent accessibles. Finitions générales du style (jetons, en-tête, liste des projets avec l'état, avatar du FDE, saisie, cartes, progression).
- Démo : six documents de démonstration plus longs (sans code en ligne ni schéma : validateur à 0), écriture par morceaux de 48 caractères toutes les 25 ms.

**Mesures** : 6 tests serveur (`tests/test_workshop.py`) et 2 tests navigateur (atelier pendant et après la construction) ajoutés ; `tests/test_demo.py` neutralise le nouveau délai de démonstration comme les autres. Tests unitaires et navigateur verts, ruff propre. Aucun appel API réel.

### 2026-12-16 — questions muettes, réponses coupées, atelier (hors specs gelées)

**Constat** (essai réel du 2026-12-15, projet niveau production) : 18 refus « question sans phrase » pendant l'entretien, souvent 5 de suite sur la même question, le modèle renvoyant la même question muette malgré le message d'erreur ; pendant la construction, 6 tours sur 66 coupés à 16 000 tokens, dont 3 au début sans aucun bloc rendu, relancés par « Continue » au lieu de la note de troncature (environ 96 000 tokens de sortie perdus). L'atelier gardait affiché comme enregistré le texte partiel de l'écriture perdue.

**Modification** :
- `llm.stream_message` : paramètre `tool_choice`, transmis seulement s'il est donné.
- `discovery.py` : après un refus `SILENT_ASK_ERROR` (texte revu), l'appel suivant se fait avec `tool_choice: {"type": "none"}` ; une fois la phrase écrite, la note `ASK_AGAIN_NOTE` demande de reposer les questions (ou de terminer si la phrase les pose déjà). Le dernier appel permis accepte toujours une question muette.
- `resources/tools-ask.json` (description de `ask_user`) : la phrase pour l'utilisateur est écrite avant l'appel, dans le même message.
- `build.py` : `max_tokens` sans aucun appel d'outil rendu → `TRUNCATED_NOTE` (texte revu : l'appel est perdu, morceaux d'environ 200 lignes). L'écriture en direct perdue est signalée à l'atelier par une trame `writing` `{id, path, dropped: true}`, envoyée une fois aux connexions qui l'avaient vue.
- `prompts/build-system.md` (« Fichiers longs ») et `resources/tools-build.json` (`write_file`) : 200 lignes environ par appel au lieu de 300, et un appel coupé est perdu en entier.
- Front : `onDroppedWrite` retire le fichier de l'atelier (ou recharge sa version enregistrée).

**Mesures** : 5 tests ajoutés (`test_ask.py` ×2, `test_build.py` ×1, `test_workshop.py` ×2), 2 ajustés (`tool_choice` vérifié ; le test des questions invalides porte une phrase pour tester la validation et non le refus muet). 403 tests unitaires et 31 tests navigateur verts, ruff propre (hors écart de format préexistant de `tests/e2e/test_ui.py`). Aucun appel API réel ; l'effet sur le modèle réel reste à mesurer.

### 2026-12-27 — contrôle de sortie et contrôles visibles dans le schéma (hors specs gelées)

**Constat** (relecture des prompts, sans dossier réel) : le prompt de construction exigeait de contrôler ce qui entre dans l'agent, pas la réponse avant qu'elle parte ; le schéma d'architecture n'avait aucune forme pour les garde-fous.

**Modification** :
- `prompts/build-system.md` : « Contrôle de sortie » dans le socle (`validate_output`, sans appel au modèle, sur la réponse finale et sur les paramètres des outils qui agissent à l'extérieur ; une nouvelle tentative puis `output_rejected`) ; styles `guard` (entonnoir) et `check` (trapèze) dans la grammaire ; place des deux contrôles dans le schéma d'architecture. `resources/blueprints.json` et `prompts/judge-dossier.md` alignés (le contrôle de sortie fait partie du socle, il ne compte pas comme une surcharge).
- **Écart aux specs** : règles **V24** (`validate_output` définie dans `app/guardrails.py` et utilisée par un autre fichier de `app/`, à tous les niveaux) et **V25** (styles `guard` et `check` présents dans un flowchart de `docs/03-architecture.md`, hors zooms). `specs/` n'est pas modifié.
- Front : les deux styles dans `DIAGRAM_KINDS` et la légende dessinée. Faux client : dossier de démonstration conforme.

**Limites** : V24 prouve que la fonction existe et qu'elle est utilisée, pas que ses contrôles sont pertinents ni que son résultat est respecté ; V25 prouve la présence des formes, pas leur position. Un dossier livré avant cette version devra ajouter les deux éléments à sa prochaine modification.

**Mesures** : tests ajoutés dans `tests/test_validator.py` (V24, V25, palettes identiques entre prompt, front, validateur et démonstration), test navigateur de la légende étendu. Aucun appel API réel dans les tests.

**Essai réel** (2026-12-27, brief POC de référence, `--skip-docker`) : dossier livré en 1 172 s, 1 552 806 tokens (juge compris), un seul `finalize` refusé (regex à retour arrière, sans lien avec V24 et V25). Juge : 5 en fidélité au brief, 4 sur les cinq autres critères. `validate_output` bloque les liens et montants absents des pages collectées, les données personnelles et les secrets, avant l'e-mail ; `guard` et `check` sont bien placés ; tous les diagrammes se rendent. Le verdict du rapport est « ÉCHEC » parce que X3 et X5 n'ont pas été exécutés par le script ; vérifiés à part le 2026-12-28 : image construite, conteneur sain, 10 tests du dossier sur 10, diagrammes rendus.

**Défaut trouvé dans ce dossier** : le contrôle bloque ce que le modèle invente, pas ce qu'il oublie. Rejoué dans le conteneur avec un faux client : le code détecte une nouveauté, le modèle répond « rien de nouveau », l'e-mail part. Une phrase ajoutée au « Contrôle de sortie » du prompt de construction demande de refuser ces oublis. **Non mesuré** : aucune construction réelle depuis cet ajout ; les niveaux `equipe` et `production` n'ont pas été essayés.

### 2026-12-28 — `review-adversarial.md` : relecteur élargi au métier, actif en poc (hors specs gelées)

**Constat** : la revue ne tournait pas en `poc`, ne recevait pas le brief et sa grille (points 1 à 9) ne portait que sur la sécurité et le déploiement. Le dossier de l'essai du 2026-12-27 a donc été livré avec un oubli possible de nouveautés que personne n'avait signalé.

**Modification** :
- `review.py` : revue à tous les niveaux (`REVIEW_LEVELS` retiré) ; le message contient le niveau et le brief validé avant les fichiers ; angle `metier` et points 10 à 14 ; champs des constats bornés à 1 200 caractères (600 coupait les scénarios) ; libellé « Relecture critique… ».
- `review-adversarial.md` : points 10 à 14 (fidélité au brief, cas du brief, réponses fausses et oublis, pannes et reprises, tests utiles), pour tous les dossiers ; les points 1 à 9 restent réservés aux agents qui exécutent du code ou lisent du contenu non fiable. Un résultat faux ou incomplet que personne ne voit est bloquant. En `poc`, aucun document, durcissement ou mécanisme hors brief n'est réclamé.
- `build-system.md`, `judge-dossier.md` (le rapport de revue ne compte pas comme une surcharge), `tools-review.json` alignés.

**Essai réel** : un seul appel du relecteur sur le dossier POC du 2026-12-27, 103 s, environ 70 000 tokens. 8 constats : 1 bloquant (point 12, l'oubli de nouveautés déjà reproduit dans Docker) et 7 avertissements (sujet « rien de nouveau » quand tous les sites sont bloqués, semaine ratée sans signal, envoi en double possible, nouveautés tronquées en silence, tests manquants).

**Construction réelle** (2026-12-28, brief POC de référence, relecteur élargi) : arrêtée par le plafond du script d'évaluation (2 500 000 tokens, cache compris ; 2 594 669 consommés) pendant les corrections du 2e tour. Ce plafond n'est pas celui du produit (`MAX_BUILD_TOKENS_TOTAL` ne compte pas les lectures de cache). Pas de note du juge.
- Tour 1 : 1 bloquant (relevé pris comme référence même quand l'exécution échoue, donc nouveautés perdues). Corrigé dans le code avec un test ; il ne revient pas au tour 2.
- Tour 2 : 2 bloquants nouveaux (lien externe glissé dans une raison d'exclusion ; aucun e-mail quand le résumé est refusé). Le premier est corrigé dans le code ; la correction du second était en cours.
- Dossier dans l'état de l'arrêt : 0 erreur du validateur, diagrammes rendus, conteneur sain, 18 tests sur 18.
- Consigne sur les oublis : respectée dès l'écriture. Rejoué dans le conteneur : « rien de nouveau » est refusé deux fois, aucun e-mail ne part, la nouveauté ressort à l'exécution suivante.

**Limites** : la fin de la boucle (dernier tour, livraison) n'a pas été vue avec le vrai modèle sur la nouvelle grille. Chaque tour peut trouver de nouveaux bloquants : un dossier peut être livré avec des points ouverts après `REVIEW_MAX_ROUNDS`. Coût : 1,55 M de tokens pour la construction du 2026-12-27 sans revue (juge compris), plus de 2,59 M ici sans être terminée. Les avertissements vont dans `docs/revue-adverse.md` et ne sont pas renvoyés à l'agent de construction. Le relecteur lit le dossier, il ne l'exécute pas.

**Décision** (2026-12-28) : une seule correction demandée en `poc` (`review.max_corrections`), `REVIEW_MAX_ROUNDS` (2) en `equipe` et `production`. La correction est relue ; s'il reste des bloquants, le dossier est livré, le rapport les liste et un événement « Livré avec n point(s) bloquant(s) à traiter » le dit. Raison : le coût de l'essai ci-dessus. **Non mesuré** avec le vrai modèle.

### 2026-12-29 — Modèles séparés pour l'écriture et la relecture (hors specs gelées)

**Décision** (demande de l'utilisateur, pour réduire le coût) : `MODEL_BUILD` vaut `claude-sonnet-5-6` par défaut (avant : `claude-opus-5-5`) et le relecteur a son propre réglage, `MODEL_REVIEW` (`claude-opus-5-6`). L'entretien et le juge des évals restent sur `MODEL_DISCOVERY` (`claude-sonnet-5-5`).

**Écart aux specs** : valeur par défaut de `MODEL_BUILD`, nouvelle variable `MODEL_REVIEW`, champ `models.review` dans `GET /api/config` et dans le manifeste, trois modèles vérifiés au démarrage au lieu de deux, message « Modèle introuvable : vérifiez MODEL_BUILD et MODEL_REVIEW. » en construction, message propre à la limite de dépenses ou au crédit épuisé du compte Anthropic (la spec 05 le rangeait dans « Erreur pendant la réponse. Réessayez. », or réessayer ne sert à rien). `specs/` n'est pas modifié.

**Non mesuré** : aucune construction complète avec ces modèles ; l'économie et la qualité restent à vérifier sur un vrai POC. Un seul jeu de tarifs `PRICE_*` sert pour les trois modèles : le coût affiché est approximatif.
