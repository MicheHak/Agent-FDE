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

- [ ] **E9 bloquée : démon Docker inaccessible à `agent`** — `DOCKER_MODE=agent`, mais `/var/run/docker.sock` répond `permission denied` (`agent` hors du groupe `docker`). Donner l'accès (ex. `sudo usermod -aG docker agent`, puis nouvelle session), ou jouer à la main le bloc « Vérifier » de l'étape 9, puis cocher E9. Critère 5 de SPEC.md non vérifié.
- [ ] **`alpine` absente de `DOCKER_IMAGES`** (harness/project.sh) — `scripts/backup.sh` (spec 11) lance `docker run --rm ... alpine` ; l'ajouter à la liste pour que l'agent puisse exécuter la vérification de sauvegarde.

## Défauts découverts hors tâche

<!-- Format : - [ ] **titre** (fichier:ligne) — ce qui cloche, ce qu'on attendait -->

- [x] **Comptage de tests inerte (corrigé : `-o addopts=` dans COLLECT_CMD, 66 comptés) : 0 détecté pour 66 réels** (harness/project.sh:150, pyproject.toml:5) — défaut DU PROJET. `addopts = "-q"` + `-q` de COLLECT_CMD = `-qq`, sortie par fichier (`tests/x.py: 6`) sans `::` : COLLECT_PATTERN ne retient rien, le garde-fou « les tests ne baissent jamais » est inactif (critères 3 et 4 de SPEC.md non protégés). À corriger dans project.sh (ex. `-o addopts=` dans COLLECT_CMD) puis vérifier que `./harness/loop.sh --check` annonce ≥ 66. Constaté après la session 1 (E0-E2).

- [ ] **En-tête X-Access-Token non limité en débit** (backend/app/main.py, `require_auth`) — conforme à la spec 04 (limite sur `/api/login` seul), mais le mot de passe reste testable sans limite sur les autres routes (menace M1). À trancher par l'humain.

## Défauts du MOTEUR à remonter (issues MicheHak/harness-loop, texte générique, sans nom de projet)

> Constatés avec harness-loop 2.12.0, session 1. Aucun n'est corrigé ici (règle 3). Issue à ouvrir par l'humain : l'agent n'a pas le droit d'en créer.

- [x] **Un arrêt voulu s'affiche « failed »** (issue #37) (logs/runtime.state) — attendu : `MAX_TURNS` atteint (code 6) après 3 tours verts et examens CLEAN. Observé : `state=failed`, motif « limit of 3 turns reached without COMPLETE », donc un tableau de bord rouge et un faux « la loop a fail ». Proposer un état distinct (`paused`/`limit`) pour les plafonds choisis (codes 6, 10, 13, 14). Reproduire : `MAX_TURNS=1 ./harness/loop.sh` sur une campagne saine.
- [x] **Garde-fou de comptage de tests : défaut silencieux (issue #38) et fragile** (COLLECT_CMD/COLLECT_PATTERN générés par init.sh) — attendu : un compte de 0 alors que la suite contient des tests est détecté. Observé : un simple avertissement au démarrage (« 0 tests detected — guardrail inactive »), répété à chaque session, sans alerte quand les tours suivants commitent des tests (journal : 66/66) ; une option pytest du projet (`addopts = -q`) suffit à le neutraliser sans erreur. Proposer : COLLECT_CMD indépendant de `addopts` (`-o addopts=`), et alerte/échec du préflight si le compte reste 0 après un tour qui a ajouté des fichiers de test.
- [x] **`--status` absent de loop.sh** (issue #39) (loop.sh:3035) — seul `parallel.sh` a `--status`/`--clean`. Une consigne ou un opérateur qui écrit `./harness/loop.sh --status` obtient « unknown option » après avoir pourtant démarré une session (le message d'erreur est de plus mêlé au flux d'une session en cours). Proposer un `--status` lecture seule pour loop.sh (état, tour, coût, code), ou le préciser dans MANUAL.md.
