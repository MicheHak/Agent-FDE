# project.sh — TOUT ce que le harness sait du projet hôte. Sourcé par loop.sh.
# Généré par init.sh (pile : other) — à relire, ce sont des propositions.
# Chaque réglage est surchargeable à la volée :  TEST_CMD="…" ./harness/loop.sh

# Nom affiché dans la bannière de démarrage.
PROJECT_NAME="${PROJECT_NAME:-agent-fde}"

# Fournisseur d'agent : `auto` le déduit du nom du binaire. Exemples :
#   AGENT_BIN=claude AGENT_PROVIDER=claude ./harness/loop.sh
#   AGENT_BIN=codex  AGENT_PROVIDER=codex  ./harness/loop.sh
# Les options et les flux JSONL étant différents, loop.sh passe toujours par
# l'adaptateur correspondant ; les arguments supplémentaires vont dans les tableaux ci-dessous.
AGENT_BIN="${AGENT_BIN:-claude}"
AGENT_PROVIDER="${AGENT_PROVIDER:-auto}"
# Topologie de collaboration. `solo` reste compatible avec une machine qui n'a
# qu'un CLI ; les commandes interactives lancent explicitement cross-review.
# REVIEW_PROVIDER ne sert qu'hors solo : en solo, le fournisseur principal
# s'examine lui-même.
COLLAB_MODE="${COLLAB_MODE:-solo}"
REVIEW_PROVIDER="${REVIEW_PROVIDER:-other}"
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
CODEX_BIN="${CODEX_BIN:-codex}"
CLAUDE_REVIEW_MODEL="${CLAUDE_REVIEW_MODEL:-}"
CODEX_REVIEW_MODEL="${CODEX_REVIEW_MODEL:-}"

# Commit par le parent pour Codex, par l'agent pour Claude ; surcharge explicite possible.
COMMIT_MODE="${COMMIT_MODE:-auto}"
RESCUE_MAX="${RESCUE_MAX:-3}"
INFRA_FAILURE_MAX="${INFRA_FAILURE_MAX:-3}"
RESCUE_LOG_MODE="${RESCUE_LOG_MODE:-commits}"
MAX_WALL_MINUTES="${MAX_WALL_MINUTES:-720}"
ALLOW_UNLIMITED="${ALLOW_UNLIMITED:-0}"
CONTEXT_POLICY="${CONTEXT_POLICY:-warn}"
PROVIDER_PREFLIGHT="${PROVIDER_PREFLIGHT:-auto}"
# Secondes accordées à l'arrêt d'un arbre de processus et à sa confirmation ;
# au-delà, code 18 et marqueur logs/stop-unconfirmed (cf. --confirm-stopped).
STOP_TIMEOUT="${STOP_TIMEOUT:-10}"
# La configuration PERSONNELLE de l'opérateur — hooks, plugins, skills et
# serveurs MCP de son poste — reste hors des tours et des examens :
# `isolate` (le défaut). `inherit` la laisse entrer : à réserver au projet
# qui a besoin d'un serveur MCP ou d'un fournisseur réglé dans cette config.
# En isolate, Codex prend son modèle par défaut à lui : fixe MODEL et AUDIT_MODEL.
OPERATOR_CONFIG="${OPERATOR_CONFIG:-isolate}"
AGENT_PREFLIGHT_CMD="${AGENT_PREFLIGHT_CMD:-}"
REVIEW_PREFLIGHT_CMD="${REVIEW_PREFLIGHT_CMD:-}"
# Le bac à sable de Codex peut exécuter l'agent sous un AUTRE compte que le
# propriétaire des fichiers (c'est le cas sous Windows). Git refuse alors TOUTE
# commande dans le dépôt — « detected dubious ownership » — et l'agent devient
# aveugle à son propre statut et à son propre diff, sans que rien ne le dise.
# Mesuré : un examinateur dans cet état a rendu « propre, 0 retouche » trois fois
# de suite. `on` (le défaut) pose `safe.directory` dans l'environnement du shell
# de l'agent — trois variables, rien d'écrit sur la machine, rien qui survive au
# processus. `off` le coupe ; un `shell_environment_policy` posé explicitement
# dans CODEX_EXTRA_ARGS ci-dessous reste prioritaire.
CODEX_GIT_SAFE_DIRECTORY="${CODEX_GIT_SAFE_DIRECTORY:-on}"

# Tableaux Bash : chaque élément reste un argument, même avec des espaces.
CODEX_EXTRA_ARGS=()
CODEX_REVIEW_EXTRA_ARGS=()
CODEX_WRITABLE_DIRS=()
CODEX_DISABLED_MCP_SERVERS=()
CLAUDE_EXTRA_ARGS=()
CLAUDE_REVIEW_EXTRA_ARGS=()

# Modèle de l'agent de tour. VIDE = le défaut du CLI, c'est-à-dire un choix que
# personne n'a fait : c'est pourtant le premier levier de coût de la campagne —
# mesuré sur une campagne réelle, 5,9 $ le tour sur le modèle le plus capable,
# et la facture d'un lot de 60 tâches en dépend plus que de tout le reste.
# Le régler ICI plutôt qu'à chaque lancement évite qu'une session lancée à la
# hâte reparte sur autre chose que les précédentes (le monitor affiche le
# modèle du tour en cours, mais après coup).
# Surchargeable à la volée :  MODEL=… ./harness/loop.sh
MODEL="${MODEL:-claude-sonnet-5-5}"

# ── L'EXAMEN ── après chaque tour vérifié, un SECOND agent relit le diff (la
# tâche annoncée et le diff, rien d'autre : ni journal, ni décisions) et rend un
# verdict. Ses retouches deviennent la tâche du tour suivant, et l'on assèche
# jusqu'à ce que ce soit propre. C'est la seule garantie du harness qui porte
# sur le CONTENU du travail — tout le reste vérifie qu'on n'a rien cassé.
# Il double le nombre d'agents lancés : 0 le coupe.
AUDIT="${AUDIT:-1}"

# ⚠ Le réglage qui décide de la valeur de l'examen : le prendre DIFFÉRENT de
# MODEL. Un examinateur qui raisonne comme le rédacteur hérite de ses angles
# morts et signe tout — et un modèle plus léger suffit largement à relire un
# diff. Vide = défaut du CLI.
AUDIT_MODEL="${AUDIT_MODEL:-claude-haiku-5-5}"

# Tours d'assèchement par tâche. Au-delà, les retouches restantes sont
# consignées dans BUGS.md et la campagne avance : un examinateur zélé trouvera
# toujours une virgule, et trois tours payés sur une tâche coûtent plus que la
# retouche ne rapporte.
AUDIT_MAX_ROUNDS="${AUDIT_MAX_ROUNDS:-3}"

# Chaque examen INDISPONIBLE s'inscrit dans logs/review-missing : tant qu'il
# n'est pas vide, une campagne COMPLETE sort en code 22 — relire ces tours à la
# main, puis supprimer le fichier. Et autant d'examens indisponibles D'AFFILÉE
# arrêtent la campagne (code 22) : l'examinateur est en panne. 0 = jamais.
# REVIEW_UNAVAILABLE_MAX="${REVIEW_UNAVAILABLE_MAX:-3}"

# ── LE CHANTIER PARALLÈLE ── `./harness/parallel.sh N` mène plusieurs tâches de
# front : un `git worktree` par tâche marquée `[P]` dans TODO.md, un loop.sh
# normal dans chacun, et une intégration SÉQUENTIELLE vérifiée par la suite
# complète. PARALLEL_MAX borne N quelle que soit la demande : c'est une
# protection de la machine (N suites de tests simultanées) et du quota
# (N agents à la fois). ⚠ La suite doit supporter plusieurs exécutions
# SIMULTANÉES (une par worktree, plus l'intégration) : un port fixe, une base
# partagée ou un STOP_APP qui tue large l'interdisent — à régler ici.
PARALLEL_MAX="${PARALLEL_MAX:-4}"
# Tours au plus par ouvrier : large pour UNE tâche et son examen.
WORKER_MAX_TURNS="${WORKER_MAX_TURNS:-12}"

# Préfixe des messages de commit que la BOUCLE écrit elle-même (sauvetages) :
# le message composé est « <préfixe>: <texte> ». ⚠ Il doit rester compatible
# avec les hooks commit-msg du dépôt hôte — face à du conventional-commits,
# choisir un préfixe de la forme `chore(scope): harness`.
COMMIT_PREFIX="${COMMIT_PREFIX:-harness}"

# Commande jouée par la boucle AVANT CHAQUE vérification de la suite (arrêter
# une application qui verrouille ses propres fichiers, par exemple).
# Best-effort : son échec ne rougit rien. `true` s'il n'y a rien à arrêter.
STOP_APP="${STOP_APP:-true}"

# ⚠ LE réglage vital : code de sortie 0 = tout vert. C'est ce qui vérifie CHAQUE
# tour, autorise un sauvetage et tranche une revendication de fin de campagne.
# Vide (pile inconnue) ⇒ le préflight REFUSE de démarrer, et c'est voulu : une
# commande qui réussit toujours validerait chaque tour sans rien vérifier.
# Le shell qui l'exécute ATTESTE sa fin par un trap EXIT : n'y remplacez pas
# ce trap pour finir par `exit` ni employer `exec` : la fin ne serait plus
# attestée, et la suite lue rouge.
# Base : les specs sont en place. La vraie suite (pytest + ruff) s'ajoute à partir
# de E0 via TEST_CMD_FROM : avant l'étape 0 il n'existe aucun code à tester.
# Le dossier .venv est créé par E0 ; on n'appelle pas `make` (absent de la machine).
TEST_CMD="${TEST_CMD:-test -f specs/AGENTS.md}"

# Suite d'acceptation CACHÉE, jouée par la boucle au seul COMPLETE, une fois
# TEST_CMD vert : rouge ⇒ code 23, travail gardé, rien n'est rendu à l'agent.
# Absente de ses consignes et de celles de l'examinateur, mais ce n'est pas une
# barrière : l'agent lit le disque, ce fichier compris. Pour la garder hors de
# sa vue : des tests HORS du dépôt, et la variable posée dans l'environnement
# du lancement plutôt qu'ici. Vide = coupée.
# ACCEPTANCE_CMD="${ACCEPTANCE_CMD:-}"

# Compilation seule, facultative : uniquement citée dans la consigne de l'agent.
BUILD_CMD="${BUILD_CMD:-}"

# LISTER les tests sans les jouer : garde-fou « leur nombre ne descend jamais »
# (la triche la plus fréquente d'un agent : supprimer un test gênant).
# VIDE = garde-fou désactivé, et la boucle le dit au démarrage.
COLLECT_CMD="${COLLECT_CMD:-[ -x .venv/bin/python ] && .venv/bin/python -m pytest -o addopts= --collect-only -q -m \"not e2e\" 2>/dev/null; true}"

# Une ligne de la sortie ci-dessus retenue par ce motif = UN test. C'est LE
# réglage à vérifier à la main avant de lancer : `./harness/loop.sh --check`
# affiche le compte trouvé. S'il vaut 0 ou s'il compte des lignes de build, le
# garde-fou est inerte ou hystérique.
COLLECT_PATTERN="${COLLECT_PATTERN:-::}"

# Chemins dont un changement rend le comptage possiblement caduc — ailleurs, un
# test ne peut pas disparaître, donc on économise une découverte entière.
# Sert AUSSI à refuser un sauvetage automatique quand un fichier de test a été
# supprimé. EXPRESSION RÉGULIÈRE (ERE), pas un glob.
TEST_PATHS_RE="${TEST_PATHS_RE:-(^|/)tests?/|(^|/)test_[^/]*\\.py$}"

# Chemins de code PRODUIT — sert au SIGNAL « commité sans test neuf » (ligne
# SANS-TEST de logs/turns.tsv), qui ne doit crier que là où un test était
# concevable : un tour de documentation ou de fichiers de build n'a rien à
# tester. Les chemins de test en sont retranchés. VIDE = signaler TOUT commit.
CODE_PATHS_RE="${CODE_PATHS_RE:-^(backend|frontend|scripts|evals)/}"

# Texte libre ajouté à la consigne de CHAQUE tour : les contraintes que l'agent
# doit connaître sans avoir à les découvrir. Court — c'est payé à chaque tour.
# ⚠ Écrire le texte dans l'affectation INTÉRIEURE, jamais dans un ${VAR:-…} :
# une apostrophe SEULE y casse le parseur de bash (« unexpected EOF while
# looking for matching `'` »), et l'erreur pointe la fin du fichier, pas la
# ligne fautive. Un nombre PAIR d'apostrophes passe — d'où un piège qui ne se
# déclenche qu'en réécrivant le texte. Ici, les apostrophes sont libres.
if [ -z "${PROJECT_NOTES:-}" ]; then
  PROJECT_NOTES="Etape du plan = tache E<N> de TODO.md : suis specs/AGENTS.md et la section de l'etape dans specs/12-plan-de-realisation.md (Lire / Produire / Faire / Tests / Verifier). specs/ est gele : ne jamais le modifier. Deux PROGRESS.md : harness/PROGRESS.md est le journal de la campagne (une ligne par tour) ; le PROGRESS.md de la racine est un livrable du produit, cree a l'etape 0, et suit le format de l'etape 0. En cas de conflit entre specs/AGENTS.md et harness/prompt.md, la procedure du harness l'emporte (un tour = une etape, commit message d'etape inclus). make n'est pas installe : lance les commandes des Makefile via leur contenu (.venv/bin/python -m pytest, .venv/bin/ruff). Python 3.12, Docker et Compose v2 sont disponibles. Etapes 10 a 12 : cle API reelle fournie (HARNESS_ANTHROPIC_API_KEY), plafond cumule 15 M tokens (9,2 M deja depenses ; E12b = niveau production seul, au plus 5 M tokens, --levels production --max-tokens-total 5000000). Chaque script facture (scripts/smoke_real.py, evals/run_interview_evals.py, evals/run_dossier_evals.py) ecrit des qu il consomme, et a la fin, un fichier evals/reports/<nom>-<horodatage>.tokens contenant UN entier : les tokens (entree+sortie) factures par cette execution ; la boucle les somme pour son plafond. Respecte les plafonds par etape du plan. Jamais d appel reel hors de ces scripts, jamais la cle dans un fichier du depot."
fi

# L'objectif GELÉ : réécrit par l'agent ⇒ arrêt immédiat (code 2). Ajouter ici
# le document de référence de la campagne (plan, audit, ticket) s'il y en a un.
# ⚠ Chaque fichier listé doit EXISTER : le préflight refuse de démarrer sinon.
PROTECTED_FILES="${PROTECTED_FILES:-harness/SPEC.md $(git ls-files specs 2>/dev/null | tr '\n' ' ')}"

# Fichiers dont le BOM UTF-8 est vital (code 8 s'il saute). Piège rare — laisser
# vide désactive proprement la garde. Ne le remplir que si CE dépôt-là a
# vraiment des fichiers qui cassent sans BOM.
BOM_REQUIRED_FILES="${BOM_REQUIRED_FILES:-}"

# Rappel affiché quand la campagne se termine.
# ⚠ Même règle que PROJECT_NOTES ci-dessus : le texte va dans l'affectation
# intérieure, où une apostrophe seule ne casse rien.
if [ -z "${FINISH_HINT:-}" ]; then
  FINISH_HINT="Reste a la main : fournir ANTHROPIC_API_KEY pour les etapes 10 a 12 (voir harness/BUGS.md), relire PROGRESS.md (Ecarts aux specs, Blocages), cocher specs/13-definition-of-done.md, pousser la branche et ouvrir la PR."
fi

# Vérifications de préflight propres au projet — appelée par loop.sh si elle
# existe. `die "message"` refuse le démarrage. Facultative.
# project_preflight() {
#   command -v node >/dev/null || die "node introuvable"
# }

# Assainissement joué par la boucle AVANT CHAQUE vérification de la suite —
# appelée si elle existe, best-effort (son échec ne rougit rien). C'est ici
# qu'on tue les résidus d'environnement qui fabriquent de FAUX ROUGES :
# workers de test zombies qui verrouillent un fichier, serveur de dev resté
# vivant sur le port de l'application. Vécu : trois arrêts injustifiés et un
# COMPLETE légitime rejeté, uniquement à cause de ces deux causes.
# Rien à nettoyer ici ? « project_preverify() { :; } » le dit en clair, et
# fait taire l'avertissement du préflight.
project_preverify() {
  docker compose down --remove-orphans >/dev/null 2>&1
  pkill -f "uvicorn app.main:app --app-dir backend" 2>/dev/null
  true
}

# Prévenir un humain quand une session s'arrête (fin, arrêt, échec) : appelée une
# fois si elle existe, bornée par PREFLIGHT_TIMEOUT, son échec consigné et ignoré.
# Arguments : code de sortie, phase (completed, stopped, failed), motif, campagne,
# session. Ni le proxy de sortie de l'agent ni la clé des tâches payées ne la suivent.
# project_on_exit() {
#   [ -n "${HARNESS_NOTIFY_URL:-}" ] || return 0
#   curl -fsS -m 10 -d "${4:-$PROJECT_NAME} : $2 (code $1) — $3" "$HARNESS_NOTIFY_URL" >/dev/null
# }

# ⚠ Refus nominal des outils. Avec --dangerously-skip-permissions, la denylist
# est la SEULE barrière : une allowlist ne fait que pré-approuver, elle
# n'interdit rien. Elle dépend de la MACHINE autant que du projet — les serveurs
# MCP branchés ici ne sont pas ceux d'ailleurs. À REVOIR avec `claude mcp list`
# à chaque portage, en préfixant chaque serveur par `mcp__`.
DISALLOWED="${DISALLOWED:-WebFetch WebSearch Artifact CronCreate CronList CronDelete Workflow SendMessage PushNotification RemoteTrigger ToolSearch}"

# Motifs d'outil À ESPACES (impossibles dans DISALLOWED, qui se découpe sur les
# espaces), séparés par « | ». Par défaut : la PUBLICATION est refusée
# MÉCANIQUEMENT — la boucle travaille, l'humain livre après relecture. Un agent
# de clôture a déjà poussé et ouvert une PR sur la foi d'un fichier du projet.
# Les issues aussi : la règle 4 de CLAUDE.md s'adresse à l'humain, pas à
# l'agent (#31). Un projet qui veut que l'agent en ouvre le décide ici.
DISALLOWED_PATTERNS="${DISALLOWED_PATTERNS:-Bash(git push:*)|Bash(gh pr create:*)|Bash(gh pr merge:*)|Bash(gh release:*)|Bash(gh issue create:*)|Bash(gh api:*)}"

# ── Les capacités du projet ── ce que l'agent peut faire AU-DELÀ du défaut (aucun
# réseau, aucun Docker, aucun appel facturé). Toutes COUPÉES par défaut : la
# boucle en tire, à chaque tour, une section de la consigne — prompt.md n'est
# pas à retoucher. Ce que la boucle tient elle-même et ce qui n'est QUE dit à
# l'agent : MANUAL.md, « Les capacités du projet ». Câblées pour Claude.
#
# Hôtes joignables par les commandes de l'agent, séparés par des espaces (nom
# seul : ni schéma, ni port, ni joker). Non vide ⇒ un proxy de sortie local ne
# laisse passer qu'eux ; localhost reste permis. Garde-fou, pas barrière.
ALLOWED_HOSTS="${ALLOWED_HOSTS:-pypi.org files.pythonhosted.org cdn.jsdelivr.net registry-1.docker.io auth.docker.io production.cloudflare.docker.com docker.io index.docker.io api.anthropic.com}"
# Docker : off, harness (la boucle seule : suite de tests, project_preverify),
# agent (l'agent aussi, commandes listées dans sa consigne). Exige une VM
# détectée ; DOCKER_ALLOW_NON_VM=1 l'accepte ailleurs — décision HUMAINE, Docker
# donne root sur la machine à qui écrit les Dockerfile. DOCKER_IMAGES : les
# images permises à `docker run --rm` (mode agent).
DOCKER_MODE="${DOCKER_MODE:-agent}"
DOCKER_IMAGES="${DOCKER_IMAGES:-python:3.12-slim caddy:2 alpine}"
DOCKER_ALLOW_NON_VM="${DOCKER_ALLOW_NON_VM:-0}"
# Appels facturés : les tâches qui reçoivent ANTHROPIC_API_KEY (sous le nom
# HARNESS_ANTHROPIC_API_KEY ; hors d'elles, ni l'agent ni la suite ne la voient),
# les seules commandes qui peuvent facturer, et un plafond de tokens cumulé
# (0 = aucun) que mesure project_paid_api_tokens.
PAID_API_TASKS="${PAID_API_TASKS:-E10 E11 E12 E12b F3 F5 F6}"
PAID_API_SCRIPTS="${PAID_API_SCRIPTS:-scripts/smoke_real.py evals/run_interview_evals.py evals/run_dossier_evals.py}"
PAID_API_MAX_TOKENS="${PAID_API_MAX_TOKENS:-16500000}"
# Obligatoire avec un plafond : un entier sur stdout, les tokens déjà facturés,
# lus dans les rapports des scripts. Sans mesure, la boucle refuse de démarrer.
project_paid_api_tokens() {
  cat evals/reports/*.tokens evals/reports/*/*.tokens 2>/dev/null | awk '{ n += $1 } END { print n + 0 }'
}
# Titre de PROGRESS.md sous lequel l'agent déclare sa tâche bloquée
# (« - **[T7]** cause ») : la boucle s'arrête en code 19. Vide = coupé.
BLOCKERS_SECTION="${BLOCKERS_SECTION:-}"
# Commandes ajoutées à TEST_CMD à partir d'une tâche, « ID=commande » : jouées
# dès que la tâche est celle du tour ou qu'elle est cochée. Tableau Bash, par
# exemple : TEST_CMD_FROM=('T8=./scripts/e2e.sh' 'T9=./scripts/build-images.sh')
TEST_CMD_FROM=('E0=.venv/bin/python -m pytest -m "not e2e" -q && .venv/bin/ruff check .')
