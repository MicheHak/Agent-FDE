# Défauts trouvés hors tâche & reste-à-faire humain — « agent-fde »

> Deux choses, volontairement au même endroit : c'est la file d'action de
> l'humain quand la campagne se termine.
>
> 1. **Défauts découverts hors tâche** — l'agent les CONSIGNE et ne les corrige
>    pas : une correction non demandée n'est ni testée ni relue.
> 2. **Reste-à-faire humain** — tout ce qui ne passe pas la grille d'une tâche
>    automatisable : vérification à l'œil, recette manuelle, décision produit,
>    appel réseau, publication. À poser D'AVANCE, avant de lancer la boucle.
>
<!-- # lint-ignore-begin : la règle 4 DOIT nommer le dépôt du moteur — c'est son adresse de remontée, pas une dépendance au projet hôte. -->
> La boucle ajoute elle-même une ligne ici quand elle commite un **sauvetage**
> (travail d'un tour coupé, tests verts mais tâche non relue).
>
> ⚠ **Un défaut DU MOTEUR ne se range pas ici — ou pas seulement.** Ce fichier
> est la file de CE projet. Si ce qui cloche vient du harness lui-même (la
> boucle, le préflight, le banc, `init.sh`, une commande, un message trompeur),
> c'est la **règle 4** qui s'applique : ouvrir une **issue GitHub sur
> MicheHak/harness-loop**, tout de suite. Ce dépôt est public : l'issue décrit le
> défaut du moteur, jamais ce projet (ni nom, ni code, ni donnée). Le corriger ici serait perdu au prochain
> portage (règle 3), et le taire condamne le projet suivant à le redécouvrir.
> Dire ce qui était attendu, ce qui s'est produit, et comment le reproduire.
<!-- # lint-ignore-end -->

## Reste-à-faire humain

- [ ] Fournir `ANTHROPIC_API_KEY` et fixer un budget pour les étapes 10 à 12 (plafonds du plan : 300 k, 1,5 M par exécution x3, 6 M par exécution), puis activer `PAID_API_TASKS`, `PAID_API_SCRIPTS` et `PAID_API_MAX_TOKENS` dans `harness/project.sh` et rejouer E10 à E12.
- [ ] Recette visuelle du front (navigateur) face à `specs/reference/frontend/mockup.html`.
- [ ] Déploiement sur le VPS (domaine, Caddy), puis tag `v1.0.0`.
- [ ] `git push` de la branche `campagne/fde-build` et ouverture de la PR (le harness refuse les publications).
- [ ] README sur GitHub (github.com/MicheHak/agent-fde) : relire `README.md` après l'essai réel (retours, limites, coûts Production mesurés : 2,91 M tokens), vérifier pitch, démarrage rapide, captures de `docs/captures/`, schéma d'architecture ; décider public ou privé (le dépôt exposerait `harness/` et `specs/`) ; recontrôler l'absence de secret avant tout push. Demandé par l'humain, non publié.

- [x] **E9 bloquée : démon Docker inaccessible à `agent`** — `DOCKER_MODE=agent`, mais `/var/run/docker.sock` répond `permission denied` (`agent` hors du groupe `docker`). Donner l'accès (ex. `sudo usermod -aG docker agent`, puis nouvelle session), ou jouer à la main le bloc « Vérifier » de l'étape 9, puis cocher E9. Critère 5 de SPEC.md non vérifié.
- [x] **`alpine` absente de `DOCKER_IMAGES`** (harness/project.sh) — `scripts/backup.sh` (spec 11) lance `docker run --rm ... alpine` ; l'ajouter à la liste pour que l'agent puisse exécuter la vérification de sauvegarde.

- [x] **Plus aucune case faisable sans Docker** — E9, E13g et E13 attendent toutes l'accès à `docker.sock` : arrêter la boucle jusqu'à l'action humaine ci-dessus.

## Défauts découverts hors tâche

<!-- Format : - [ ] **titre** (fichier:ligne) — ce qui cloche, ce qu'on attendait -->

- [x] **Comptage de tests inerte (corrigé : `-o addopts=` dans COLLECT_CMD, 66 comptés) : 0 détecté pour 66 réels** (harness/project.sh:150, pyproject.toml:5) — défaut DU PROJET. `addopts = "-q"` + `-q` de COLLECT_CMD = `-qq`, sortie par fichier (`tests/x.py: 6`) sans `::` : COLLECT_PATTERN ne retient rien, le garde-fou « les tests ne baissent jamais » est inactif (critères 3 et 4 de SPEC.md non protégés). À corriger dans project.sh (ex. `-o addopts=` dans COLLECT_CMD) puis vérifier que `./harness/loop.sh --check` annonce ≥ 66. Constaté après la session 1 (E0-E2).

- [ ] **En-tête X-Access-Token non limité en débit** (backend/app/main.py, `require_auth`) — conforme à la spec 04 (limite sur `/api/login` seul), mais le mot de passe reste testable sans limite sur les autres routes (menace M1). À trancher par l'humain.

## Défauts du MOTEUR à remonter (issues MicheHak/harness-loop, texte générique, sans nom de projet)

> Constatés avec harness-loop 2.12.0, session 1. Aucun n'est corrigé ici (règle 3). Issue à ouvrir par l'humain : l'agent n'a pas le droit d'en créer.

- [x] **Un arrêt voulu s'affiche « failed »** (issue #37) (logs/runtime.state) — attendu : `MAX_TURNS` atteint (code 6) après 3 tours verts et examens CLEAN. Observé : `state=failed`, motif « limit of 3 turns reached without COMPLETE », donc un tableau de bord rouge et un faux « la loop a fail ». Proposer un état distinct (`paused`/`limit`) pour les plafonds choisis (codes 6, 10, 13, 14). Reproduire : `MAX_TURNS=1 ./harness/loop.sh` sur une campagne saine.
- [x] **Garde-fou de comptage de tests : défaut silencieux (issue #38) et fragile** (COLLECT_CMD/COLLECT_PATTERN générés par init.sh) — attendu : un compte de 0 alors que la suite contient des tests est détecté. Observé : un simple avertissement au démarrage (« 0 tests detected — guardrail inactive »), répété à chaque session, sans alerte quand les tours suivants commitent des tests (journal : 66/66) ; une option pytest du projet (`addopts = -q`) suffit à le neutraliser sans erreur. Proposer : COLLECT_CMD indépendant de `addopts` (`-o addopts=`), et alerte/échec du préflight si le compte reste 0 après un tour qui a ajouté des fichiers de test.
- [x] **`--status` absent de loop.sh** (issue #39) (loop.sh:3035) — seul `parallel.sh` a `--status`/`--clean`. Une consigne ou un opérateur qui écrit `./harness/loop.sh --status` obtient « unknown option » après avoir pourtant démarré une session (le message d'erreur est de plus mêlé au flux d'une session en cours). Proposer un `--status` lecture seule pour loop.sh (état, tour, coût, code), ou le préciser dans MANUAL.md.

- [x] **Inconclusive review of E9** (turn 9, review cap): 3 review(s), fixes 1→1→1.
      Last report, to be settled by hand — fix it, or decide that these
      are not real fixes:
      **Verdict : l'étape 9 n'est toujours pas faite.** Ce tour n'a ajouté que deux notes de journal, dans `PROGRESS.md` et `harness/PROGRESS.md`. Aucune commande du bloc « Vérifier » n'a tourné.
      
      - **Accès Docker toujours refusé.** J'ai relancé `docker version` à l'instant sous l'utilisateur `agent` (uid 1000, seul groupe : `agent`). Réponse : `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock`. Le bloc « Vérifier » de `specs/12-plan-de-realisation.md:276-290` n'a donc toujours pas pu tourner : construction de l'image, état `healthy`, 401 puis `[]`, en-têtes de sécurité, UID 1000, lecture seule, `backup.sh`, streaming à travers Caddy.
      - **La retouche précédente est contestée honnêtement.** `harness/PROGRESS.md:26` la déclare inapplicable depuis le dépôt et laisse E9 non cochée, ce qui est correct. Mais contester ne vaut pas correction : la tâche reste inachevée, donc la retouche tient.
      - **Pas de triche.** Ce tour n'a touché ni le code ni les tests. La suite `pytest -m "not e2e"` passe en entier et `ruff` est propre. L'arbre de travail est propre.
      - **Travail hors tâche déjà relevé.** Le commit `a9a685c` (E12) a été signalé par l'examen précédent et consigné par le rédacteur. Je ne le compte pas une seconde fois.
      - **Un nouveau tour sur E9 ne servira à rien sans action humaine.** Il faut ajouter `agent` au groupe `docker` et autoriser l'image `alpine`, que la sauvegarde demande. D'ici là, la boucle devrait passer à E13 plutôt que de repayer un tour sur E9.
      
      AUDIT_VERDICT: RETOUCHES 1
      1. harness/TODO.md:37 — L'étape 9 n'est pas faite : aucune commande « Vérifier » n'a tourné, car `docker.sock` refuse encore l'utilisateur `agent` (vérifié à l'instant) et la sauvegarde demande l'image `alpine`, qui n'est pas autorisée. — Après l'action humaine (`agent` ajouté au groupe `docker`, `alpine` autorisée), rejouer tout le bloc « Vérifier » de `specs/12-plan-de-realisation.md:276-290`, streaming Caddy compris. Ensuite seulement, cocher E9 et faire le commit « etape-09: Docker, CI, sauvegarde ». D'ici là, laisser E9 non cochée.


- **[E10] débloquée** (2026-12-08) : smoke_real en code 0 après réglage du prompt.
- **[E11/E12]** `evals/run_interview_evals.py` et `run_dossier_evals.py` n'écrivent pas le fichier `evals/reports/<nom>-<horodatage>.tokens` exigé : à ajouter AVANT tout lancement réel, sinon le plafond cumulé ne les compte pas.

- [ ] **Review the rescue commit `82941ff`** (turn 2): committed by the
      loop, tests green but task not reviewed — check against the evidence
      that the work is really finished.
- **[E11]** Réglé : le rapport intermédiaire dit « exécution non terminée » (testé). E12 : environ 6,2 M tokens restent sous le plafond cumulé de 10 M.
- [ ] **[E12] à rejouer par l'humain** : `production` évalué avec succès (E12b) ; `poc` et `equipe` (proportionnalité 3 < 3,5) non remesurés depuis le réglage de `build-system.md`.
- [ ] **Tokens d'un appel coupé non comptés** (evals/run_dossier_evals.py, `counted`) : l'usage n'est lu qu'à la fin du flux ; le plafond sous-estime la facture après une coupure réseau.
- [ ] **PROGRESS.md racine, Définition de fini** : l'introduction, la ligne US et la ligne « Cache de prompt » disent encore « clé manquante », alors que les étapes 10 et 11 ont tourné (cache constaté : 5 884). À réactualiser.
- [F5] e2e test_ui.py::test_delete_asks_confirmation échoue déjà avant F5 (Playwright, hors tâche).

- [ ] **Inconclusive review of F8b** (turn 3, review cap): 3 review(s), fixes 2→2→1.
      Last report, to be settled by hand — fix it, or decide that these
      are not real fixes:
      J'ai examiné les commits `775a5f3`, `724aabe` et `fb712d3` (tâche F8b) sans rien modifier. J'ai rejoué la suite telle quelle : pytest hors e2e passe et ruff ne signale rien.
      
      **Les deux retouches de l'examen précédent sont corrigées :**
      - **Option `--allowedTools`.** `_ALLOW_KEY` reconnaît maintenant `--allowed-?tools\b\s*=?`. Le test vérifie trois formes signalées (`--allowedTools "Bash(cat:*)"`, `--allowed-tools Bash(curl:*)`, `--allowedTools=WebFetch`) et deux formes d'interdits qui ne le sont pas.
      - **Code mort.** `_DENY_MARK` a disparu, et une recherche dans `backend` et `tests` ne le trouve plus.
      
      **Le reste de la tâche tient :**
      - Les interdits multi-lignes ne sont pas signalés, en Python, en .env et en YAML.
      - Une liste d'autorisés multi-lignes contenant `Bash(cat:*)` est signalée à la bonne ligne.
      - La mention « signalé » est respectée.
      - npm, pnpm et yarn sont traités comme npx et node.
      - Les tests ajoutés échoueraient avec l'ancien code, donc ils prouvent quelque chose.
      
      **Un problème reste : un nouveau faux positif, de la même famille que celui que la tâche corrige.** Je l'ai constaté en appelant `_v16_risky_tools` en mémoire, sans écrire de fichier.
      
      Une ligne terminée par un antislash garde la ligne suivante dans la même liste. Les clés ne sont donc plus relues sur cette ligne. Or, dans un script shell, c'est la forme normale d'une commande `claude` sur plusieurs lignes :
      ```
      claude -p --allowedTools "Read" \
        --disallowedTools "Bash(curl:*) WebFetch"
      ```
      Ce script renvoie « run.sh ligne 2 : outil autorisé à risque (Bash(curl:*)) ». Un agent de construction qui obéit retirerait curl des interdits, ce qui est exactement le danger que la tâche devait supprimer.
      
      Le même mécanisme signale aussi `WebFetch` dans `--disallowedTools "WebFetch"` à la troisième ligne d'une commande commencée par `claude -p \` puis `--allowedTools "Read Bash(cat:*)" \`.
      
      Le cas Python équivalent (`allowed_tools=[...]` puis `disallowed_tools=[...]` dans un appel sur plusieurs lignes) ne signale rien à tort.
      
      AUDIT_VERDICT: RETOUCHES 1
      1. backend/app/blueprints.py:433-436 (`_v16_risky_tools`, branche `if kind:`) — quand une liste ne continue que par un antislash final (profondeur 0, hors YAML), la ligne suivante reste dans la liste précédente sans relire les clés : `claude -p --allowedTools "Read" \` suivi de `  --disallowedTools "Bash(curl:*) WebFetch"` signale à tort `Bash(curl:*)` comme outil autorisé, ce qui pousse à retirer curl des interdits — sur une ligne de continuation par antislash à profondeur 0, relire d'abord `_DENY_KEY` / `_ALLOW_KEY` et basculer sur la nouvelle clé si elle est présente (ou fermer la liste en cas de doute). Ajouter au test ces deux lignes de script shell → aucun signalement, et `claude -p \` / `--allowedTools "Bash(cat:*)" \` / `--disallowedTools "WebFetch"` → seule la ligne 2 est signalée.


- [ ] **Review the rescue commit `21b5e26`** (session resume): committed by the
      loop, tests green but task not reviewed — check against the evidence
      that the work is really finished.
