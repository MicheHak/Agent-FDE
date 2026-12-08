#!/usr/bin/env bash
# selftest.sh — éprouve le MOTEUR sur un projet synthétique, avec un faux agent.
# Aucun quota consommé, aucun réseau, aucune trace dans le dépôt hôte : chaque
# cas se joue dans un dépôt git temporaire jetable.
#
# À rejouer après TOUTE modification de `loop.sh` — c'est gratuit, et c'est la
# seule manière de vérifier un garde-fou sans attendre qu'il se déclenche en
# pleine campagne (le moteur a déjà laissé passer trois défauts faute de banc :
# tests jamais joués sur un tour normal, comptage désactivant la compilation,
# dette de relecture pointant sur un commit fantôme).
#
#   ./harness/selftest.sh            # tous les cas
#   ./harness/selftest.sh rescue     # les cas dont le nom contient « rescue »

set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)" || exit 1
FILTER="${1:-}"
ROOT="$(mktemp -d 2>/dev/null || echo "${TMPDIR:-/tmp}/harness-selftest.$$")"
mkdir -p "$ROOT" || exit 1
PASS=0; FAIL=0; SKIP=0
FAILED_CASES=""

cleanup() { [ "${KEEP:-0}" = "1" ] || rm -rf "$ROOT"; }
trap cleanup EXIT

# Même repli que le moteur : `sha256sum` (GNU/Git Bash) ou `shasum` (macOS).
if command -v sha256sum >/dev/null 2>&1; then sha256() { sha256sum "$@"; }
else sha256() { shasum -a 256 "$@"; }
fi

# ── Le projet synthétique : deux « tests » (un fichier = un test), un code
# produit, une campagne de trois tâches. Tout est en shell : instantané.
setup() {   # $1 = nom du cas → dépôt dans $ROOT/$1
  local d="$ROOT/$1"
  # En échec, JAMAIS une chaîne vide : « cd "" » est un no-op, et les cas
  # exécuteraient alors leurs git add/commit dans le dépôt APPELANT — vécu le
  # 24/09/2026, disque plein : un commit parasite « banc : agent lent » a
  # atterri dans le coffre (issue #28). Un chemin-poison INEXISTANT fait
  # échouer chaque cd bruyamment, et le && court-circuite tout.
  setup_fail() { echo "$ROOT/__setup-echoue__/$1"; return 1; }
  mkdir -p "$d/src" "$d/tests" "$d/harness" || { setup_fail "$1"; return 1; }
  (
    cd "$d" || exit 1
    git init -q .
    git config user.email "banc@harness.local"
    git config user.name "Banc du harness"
    git config commit.gpgsign false

    printf 'VERSION=1\n' > src/app.sh
    printf '#!/usr/bin/env bash\ngrep -q "^VERSION=1$" src/app.sh\n' > tests/test_version.sh
    printf '#!/usr/bin/env bash\ntest -f NOTES.md\n' > tests/test_notes.sh
    printf '#!/usr/bin/env bash\nrc=0\nfor t in tests/test_*.sh; do bash "$t" || rc=1; done\nexit $rc\n' > run-tests.sh
    printf '# notes\n' > NOTES.md
    printf '\xef\xbb\xbfcontenu fragile\n' > fragile.txt

    cp "$HERE/loop.sh" "$HERE/digest.py" "$HERE/fake-agent.sh" harness/
    # parallel.sh extrait ses primitives de loop.sh à l'exécution : le banc du
    # chantier parallèle a besoin des deux côte à côte.
    [ -f "$HERE/parallel.sh" ] && cp "$HERE/parallel.sh" harness/ && chmod +x harness/parallel.sh
    # VERSION fait partie du moteur : sans elle, le préflight annoncerait une
    # version « inconnue » et le cas qui le vérifie ne prouverait rien.
    [ -f "$HERE/VERSION" ] && cp "$HERE/VERSION" harness/
    # Le proxy de sortie (ALLOWED_HOSTS) : un fichier du moteur, lui aussi.
    [ -f "$HERE/egress-proxy.py" ] && cp "$HERE/egress-proxy.py" harness/
    chmod +x harness/loop.sh harness/fake-agent.sh

    cat > harness/project.sh <<'EOF'
PROJECT_NAME="${PROJECT_NAME:-banc}"
COMMIT_PREFIX="${COMMIT_PREFIX:-harness}"
STOP_APP="${STOP_APP:-true}"
TEST_CMD="${TEST_CMD:-bash run-tests.sh}"
BUILD_CMD="${BUILD_CMD:-}"
COLLECT_CMD="${COLLECT_CMD-ls tests}"
COLLECT_PATTERN="${COLLECT_PATTERN:-^test_.*\.sh$}"
TEST_PATHS_RE="${TEST_PATHS_RE:-(^|/)tests/}"
CODE_PATHS_RE="${CODE_PATHS_RE:-(^|/)src/}"
PROTECTED_FILES="${PROTECTED_FILES:-harness/SPEC.md}"
BOM_REQUIRED_FILES="${BOM_REQUIRED_FILES:-}"
FINISH_HINT="${FINISH_HINT:-}"
PROJECT_NOTES="${PROJECT_NOTES:-}"
# `-` et non `:-` : le banc doit pouvoir imposer une denylist VIDE depuis
# l'environnement, ce que `:-` traiterait comme « non définie ».
DISALLOWED="${DISALLOWED-WebFetch WebSearch}"
# L'examen est COUPÉ par défaut sur le banc : actif, il lancerait un second
# agent après chaque tour de chaque cas — le fichier d'argv, les scénarios et
# les compteurs de tous les cas existants en seraient décalés. Les cas qui
# l'éprouvent le rallument par l'environnement (AUDIT=1).
AUDIT="${AUDIT:-0}"
EOF
    printf 'Objectif gelé du banc : trois tâches, suite verte.\n' > harness/SPEC.md
    printf '# TODO\n\n- [ ] **[T1]** première\n- [ ] **[T2]** deuxième\n- [ ] **[T3]** troisième\n' > harness/TODO.md
    printf '# Journal\n' > harness/PROGRESS.md
    printf '# Décisions\n' > harness/DECISIONS.md
    printf '# Bugs\n' > harness/BUGS.md
    printf 'Consigne du banc : fais une tâche, teste, commite.\n' > harness/prompt.md
    echo IN_PROGRESS > harness/status.txt

    git add -A >/dev/null 2>&1
    git commit -q -m "banc : état initial" >/dev/null 2>&1
  ) || { setup_fail "$1"; return 1; }
  echo "$d"
}

# Joue la boucle dans le dépôt du cas. Les variables d'environnement du cas se
# passent en préfixe :  ENV="MAX_COST=10" run_loop "$d" "costly"
#
# La sortie s'écrit HORS du dépôt (`<dépôt>.out`, à côté) : dans le dépôt, elle
# rendrait l'arbre sale à chaque tour et déclencherait un sauvetage à tort — ce
# qui a précisément faussé le premier passage du banc, en masquant le garde-fou
# « aucun commit » derrière dix commits de sauvetage.
run_loop() {   # $1 = dépôt, $2 = scénarios ; rend le code de sortie
  (
    cd "$1" || exit 99
    # shellcheck disable=SC2086
    env FAKE_SCENARIOS="$2" AGENT_BIN=./harness/fake-agent.sh \
        MAX_TURNS="${MT:-5}" RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 \
        ${ENV:-} bash ./harness/loop.sh > "$1.out" 2>&1
  )
  return $?
}

ok()   { PASS=$((PASS+1)); printf '  \033[32m✔\033[0m %s\n' "$1"; }
ko()   { FAIL=$((FAIL+1)); FAILED_CASES="$FAILED_CASES\n    - $1"; printf '  \033[31m✘\033[0m %s\n' "$1"; }

# wait_until <borne en s> <commande…> : 0 dès que la commande réussit, 1 à la borne.
# Une boucle en arrière-plan s'attend par SONDAGE, borne LARGE (WAIT_BOUND) : sous
# charge, Git Bash lance ses processus lentement et un délai court tuait une boucle
# saine (#35, code 137, verrou laissé). Un vrai défaut d'arrêt reste rouge, à la borne.
WAIT_BOUND=120
wait_until() {
  _wb="$1"; shift; _wi=0
  until "$@" 2>/dev/null; do
    [ "$_wi" -ge "$_wb" ] && return 1
    sleep 1; _wi=$((_wi + 1))
  done
}
gone() { ! kill -0 "$1" 2>/dev/null; }

# monitor_sees <loop.log> '<expression on S>': the monitor parses loop.log
# sentences with regexes, so a reworded message blinds it without an error.
# This ties a real run's log to what the monitor reads. No node: not checked.
monitor_sees() {
  command -v node >/dev/null 2>&1 || return 0
  node "$HERE/monitor-selftest.cjs" --sees "$1" "$2"
}

# expect <nom> <code attendu> <scénarios> [motif attendu dans la sortie]
# SEES='<expression on S>' expect … : also checks what the monitor reads.
expect() {
  local name="$1" want="$2" scen="$3" pat="${4:-}"
  case "$name" in *"$FILTER"*) ;; *) SKIP=$((SKIP+1)); return ;; esac
  local d; d="$(setup "$name")" || { ko "$name (préparation impossible)"; return; }
  run_loop "$d" "$scen"; local got=$?
  if [ "$got" -ne "$want" ]; then
    ko "$name : code $got attendu $want"
    tail -6 "$d.out" 2>/dev/null | sed 's/^/      /'
    return
  fi
  if [ -n "$pat" ] && ! grep -qE "$pat" "$d.out"; then
    ko "$name : code $want correct mais « $pat » absent de la sortie"
    return
  fi
  if [ -n "${SEES:-}" ] && ! monitor_sees "$d/harness/logs/loop.log" "$SEES"; then
    ko "$name : code $want correct mais le monitor ne lit pas « $SEES » dans loop.log"
    return
  fi
  ok "$name (code $got)"
  LAST_DIR="$d"
}

echo "▶ banc du harness — dépôts jetables dans $ROOT"
echo

# Les DEUX RÈGLES ABSOLUES d'abord : inutile d'éprouver le comportement d'un
# harness qui a déjà cessé d'être générique ou portable.
if [ "$FILTER" = "" ] && [ -f "$HERE/lint.sh" ]; then
  if out="$(bash "$HERE/lint.sh" -q 2>&1)"; then
    ok "regles-absolues (le harness reste générique et portable)"
  else
    ko "regles-absolues : le harness viole une de ses deux règles"
    printf '%s\n' "$out" | sed 's/^/    /'
  fi
fi

echo "── Le tour nominal et la fin de campagne ──"
SEES='S.suite === true && S.tests === 4 && S.cap === 5 && S.planned === 5 && S.spent > 0 && !S.guards.some(g => g.t.includes("DISALLOWED") || g.t.includes("COLLECT_")) && S.stop === null' \
expect "vert-puis-complete"  0 "commit-test commit-test complete" "COMPLETE verified"
# La consigne fait commiter (étape 7) PUIS écrire COMPLETE (étape 8) : un agent qui
# la suit à la lettre laisse status.txt seul. Ce n'est pas un tour coupé — il était
# « sauvé », avec une dette d'examen sur la dernière tâche (#25).
expect "complete-apres-commit" 0 "commit-test commit-test complete-after-commit" "status committed"
case "${LAST_DIR:-}" in *complete-apres-commit*)
  if grep -q 'rescue' "$LAST_DIR.out" || grep -q 'rescue' "$LAST_DIR/harness/BUGS.md"; then
    ko "complete-apres-commit : le COMPLETE écrit après le commit a été pris pour un tour coupé (#25)"
  fi ;;
esac
MT=1 expect "complete-menteur" 6 "complete-liar" "COMPLETE claimed but the tests fail"
# « Tout est coché » est le critère 1 de tout SPEC, et il reposait sur la PAROLE de l'agent :
# une sous-tâche ajoutée non faite + COMPLETE écrit ⇒ campagne close en code 0 avec du
# travail restant (vécu au banc, examen v1.7.0). La boucle compte les cases elle-même.
MT=1 expect "complete-case-ouverte" 6 "complete-troue" "unticked task\(s\)"
# Une campagne déjà close (COMPLETE inscrit, tout coché) ne relance PAS d'agent : la
# boucle vérifie la suite et sort en 0 (retour de campagne : une troisième boucle
# lancée sur une campagne finie, un tour facturé pour rien). Suite rouge ⇒ le
# COMPLETE est faux : IN_PROGRESS, et le premier tour répare.
if [ "$FILTER" = "" ] || case "deja-complete" in *"$FILTER"*) true ;; *) false ;; esac; then
  d="$(setup "deja-complete-ne-lance-rien")"
  ( cd "$d" && sed -i.bak 's/\[ \]/[x]/g' harness/TODO.md && rm -f harness/TODO.md.bak \
      && echo COMPLETE > harness/status.txt \
      && git add -A >/dev/null 2>&1 && git commit -q -m "banc : campagne close" >/dev/null 2>&1 )
  MT=1 run_loop "$d" "commit-test"; got=$?
  if [ "$got" -eq 0 ] && grep -q 'nothing to launch' "$d.out" && ! ls "$d"/harness/logs/turn-1-* >/dev/null 2>&1; then
    ok "deja-complete-ne-lance-rien (code 0, aucun agent lancé)"
  else
    ko "deja-complete-ne-lance-rien : code $got attendu 0, ou un agent a été lancé"
    tail -4 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
  d="$(setup "deja-complete-suite-rouge")"
  ( cd "$d" && sed -i.bak 's/\[ \]/[x]/g' harness/TODO.md && rm -f harness/TODO.md.bak \
      && echo COMPLETE > harness/status.txt && printf 'VERSION=2\n' > src/app.sh \
      && git add -A >/dev/null 2>&1 && git commit -q -m "banc : COMPLETE faux, suite rouge" >/dev/null 2>&1 )
  MT=3 run_loop "$d" "repair complete"; got=$?
  if [ "$got" -eq 0 ] && grep -q 'COMPLETE written but the test suite is RED' "$d.out"; then
    ok "deja-complete-suite-rouge (COMPLETE faux refusé au démarrage, réparé, certifié)"
  else
    ko "deja-complete-suite-rouge : code $got attendu 0, ou refus non annoncé"
    tail -4 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
fi

echo "── Garde-fous anti-triche ──"
expect "test-supprime"       3 "delete-test" "tests have disappeared"
expect "tache-effacee"       4 "delete-todo" "tasks have disappeared"
expect "objectif-reecrit"    2 "touch-protected" "protected file modified"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" ]; then
  # Le code 2 disait « git checkout -- <fichier> » : inopérant quand le tour avait
  # COMMITÉ la réécriture (retour de campagne). Il nomme l'état d'avant le tour.
  if grep -qE 'git checkout [0-9a-f]{7,} -- ' "$LAST_DIR.out"; then
    ok "objectif-reecrit-restauration-nommee (le code 2 donne le sha d'avant le tour)"
  else
    ko "objectif-reecrit-restauration-nommee : $(grep '❌' "$LAST_DIR.out" | tail -1)"
  fi
fi
ENV="BOM_REQUIRED_FILES=fragile.txt" \
expect "bom-perdu"           8 "drop-bom" "UTF-8 BOM lost"

# ... mais un comptage TRONQUÉ n'est pas une suppression. Le run de découverte
# d'un vrai projet se tronque sous charge (vécu quatre fois sur deux campagnes :
# 690 lignes émises sur 773, suite verte, aucun test supprimé → code 3 à tort,
# session morte). Ici le 2e appel à COLLECT_CMD ment, le 3e dit vrai : la boucle
# doit rejouer et continuer. La collecte ment UNE fois, au premier appel qui
# suit le travail de l'agent (le test qu'il vient d'ajouter sert de repère : le
# cas ne dépend donc pas du nombre d'appels que fait le démarrage). Le marqueur
# vit HORS du dépôt, sinon il salirait l'arbre.
if [ "$FILTER" = "" ] || case "compte" in *"$FILTER"*) true ;; *) false ;; esac; then
  d="$(setup "compte-tronque")"
  printf '#!/usr/bin/env bash\nif [ -f tests/test_feature1.sh ] && [ ! -f ../collect-menti ]; then\n  : > ../collect-menti\n  ls tests | head -1\nelse\n  ls tests\nfi\n' > "$d/collect-flaky.sh"
  printf 'COLLECT_CMD="bash collect-flaky.sh"\n' >> "$d/harness/project.sh"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : collecte tronquée" >/dev/null 2>&1 )
  MT=1 run_loop "$d" "commit-test"; got=$?
  if [ "$got" -eq 6 ] && grep -q 'single re-run before the verdict' "$d.out" \
     && ! grep -q 'tests have disappeared' "$d.out"; then
    ok "compte-tronque (comptage en baisse rejoué, pas de code 3)"
  else
    ko "compte-tronque : code $got — un comptage tronqué passe encore pour une suppression"
    tail -6 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
fi

echo "── Régression commitée ──"
SEES='S.suite === false' expect "suite-rouge-2-tours" 11 "break break" "suite RED after this turn"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" ]; then
  # La sortie de la suite rejouée par la BOUCLE partait dans /dev/null : le code 11 disait
  # « rouge deux fois », jamais pourquoi, et il fallait rejouer TEST_CMD à la main.
  if ls "$LAST_DIR"/harness/logs/verify-*.log >/dev/null 2>&1 && grep -q 'verify-' "$LAST_DIR.out"; then
    ok "verification-journalisee (sortie de la suite dans logs/verify-*.log, nommée par l'arrêt)"
  else
    ko "verification-journalisee : aucun logs/verify-*.log, ou l'arrêt code 11 ne le nomme pas"
  fi
fi
# Le tour suivant RÉPARE : le compteur doit retomber à zéro, pas s'accumuler.
expect "suite-rouge-reparee"  0 "break repair complete" "suite RED after this turn \(1/2\)"

echo "── Sauvetage d'un tour coupé ──"
SEES='S.rescues === 1' MT=1 expect "rescue-vert"     6 "dirty-green" "rescue committed"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" -o "${FILTER}" = "rescue" ]; then
  # La dette de relecture doit désigner un commit RÉEL (bug du 30/07 : l'amend
  # changeait le sha juste après l'avoir écrit dans BUGS.md).
  sha="$(grep -oE 'rescue commit `[0-9a-f]{7,}`' "$LAST_DIR/harness/BUGS.md" 2>/dev/null | grep -oE '[0-9a-f]{7,}' | head -1)"
  if [ -n "$sha" ] && git -C "$LAST_DIR" log --format=%h | grep >/dev/null -e "^$sha"; then
    ok "rescue-dette-tracable (le sha de BUGS.md existe dans git log)"
  else
    ko "rescue-dette-tracable : sha « ${sha:-absent} » introuvable dans git log"
  fi
  # « prefix: texte », SANS espace avant les deux-points : un hook commit-msg
  # conventional-commits rejette « prefix : » — 3 sauvetages perdus le 01/08.
  if git -C "$LAST_DIR" log --format=%s | grep >/dev/null -e '^harness: rescue'; then
    ok "rescue-message-compatible-hooks (« prefix: », sans espace avant les deux-points)"
  else
    # Diagnostic COMPLET : un seul sujet filtré ne dit pas lequel manque ni
    # pourquoi — imprimer TOUS les sujets du dépôt du cas.
    ko "rescue-message-compatible-hooks : sujets = $(git -C "$LAST_DIR" log --format='«%s»' | tr '\n' ' ')"
  fi
fi
expect "rescue-refuse-test-supprime" 3 "delete-test-dirty" "tests have disappeared"
# Un tour coupé APRÈS avoir coché sa case : le sauvetage commitait la case cochée et le
# tour suivant passait à la tâche d'après — personne n'avait relu (retour de campagne).
# La boucle décoche ce que le chantier a coché, le dit, et l'inscrit dans BUGS.md.
MT=1 expect "rescue-decoche-la-case" 6 "dirty-green-ticked" "UNTICKED"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" -o "${FILTER}" = "rescue" ]; then
  x=""
  git -C "$LAST_DIR" show HEAD:harness/TODO.md | grep >/dev/null -e '^- \[ \] \*\*\[T1\]\*\*' || x="$x case-restee-cochee"
  git -C "$LAST_DIR" show HEAD:src/app.sh | grep >/dev/null -e 'FEATURE_ORPHELIN' || x="$x travail-non-sauve"
  grep -q 'UNTICKED' "$LAST_DIR/harness/BUGS.md" 2>/dev/null || x="$x dette-muette"
  [ -z "$x" ] && ok "rescue-decoche-la-case (travail commité, case rendue au tour suivant, dette nommée)" \
              || ko "rescue-decoche-la-case :$x"
fi
# Garde-fou « tests supprimés » désactivé (COLLECT_CMD vide) : c'est le SEUL
# chemin qui mène au code 9 — ailleurs le code 3 ou le code 11 arrive avant.
ENV="COLLECT_CMD=" \
SEES='S.redLeft === 2 && S.guards.filter(g => g.t.includes("COLLECT_")).length === 2' expect "chantier-rouge-2-tours" 9 "delete-test-dirty delete-test-dirty" "red work tree left in place"

# ── Reprise de session : ce qu'un sauvetage n'a PAS le droit d'absorber ──────
# Le sauvetage de DÉMARRAGE était joué AVANT le calcul des bases (empreinte du SPEC,
# compte des tests, compte des tâches) : un objectif réécrit ou un TODO amputé par un
# tour coupé était COMMITÉ par la boucle et devenait la référence ; un test supprimé
# entrait dans la base et sa suppression passait au tour suivant sans un mot. Les
# codes 2, 3 et 4 se contournaient à chaque frontière de session — et
# /start-harness-loop recommande justement `--rescue` sur un arbre sale.
if [ "$FILTER" = "" ] || case "reprise" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Reprise de session : ce qu'un sauvetage n'absorbe jamais ──"
  d="$(setup "reprise-refuse-objectif-reecrit")"
  echo "objectif réécrit par un tour coupé" >> "$d/harness/SPEC.md"
  run_loop "$d" "nothing"; got=$?
  if [ "$got" -eq 2 ] && ! git -C "$d" show HEAD:harness/SPEC.md | grep >/dev/null -e 'réécrit'; then
    ok "reprise-refuse-objectif-reecrit (code 2, SPEC.md jamais commité par la boucle)"
  else
    ko "reprise-refuse-objectif-reecrit : code $got attendu 2 — dernier commit : $(git -C "$d" log -1 --format=%s)"
  fi
  d="$(setup "reprise-refuse-test-supprime")"
  rm -f "$d/tests/test_version.sh"
  MT=1 run_loop "$d" "commit-test"; got=$?
  if [ "$got" -eq 3 ] && git -C "$d" ls-files tests | grep >/dev/null -e test_version; then
    ok "reprise-refuse-test-supprime (code 3, la suppression n'entre pas dans la base)"
  else
    ko "reprise-refuse-test-supprime : code $got attendu 3 — tests dans HEAD : $(git -C "$d" ls-files tests | tr '\n' ' ')"
  fi
  d="$(setup "reprise-refuse-tache-effacee")"
  grep -v 'T3' "$d/harness/TODO.md" > "$d/harness/TODO.tmp" && mv "$d/harness/TODO.tmp" "$d/harness/TODO.md"
  run_loop "$d" "nothing"; got=$?
  if [ "$got" -eq 4 ]; then
    ok "reprise-refuse-tache-effacee (code 4)"
  else
    ko "reprise-refuse-tache-effacee : code $got attendu 4 — dernier commit : $(git -C "$d" log -1 --format=%s)"
  fi
  # L'empreinte de l'objectif gelé ne vivait qu'en mémoire : réécrit et COMMITÉ entre
  # deux sessions, le SPEC passait sans un mot — la seule fenêtre où le gel ne tenait
  # pas (retour de campagne). Scellé sur disque au premier tour, vérifié à chaque session.
  d="$(setup "gel-survit-a-la-session")"
  MT=1 run_loop "$d" "commit-test"; s1=$?
  ( cd "$d" && echo "objectif réécrit entre deux sessions" >> harness/SPEC.md \
      && git add -A >/dev/null 2>&1 && git commit -q -m "réécriture du SPEC entre deux sessions" >/dev/null 2>&1 )
  MT=1 run_loop "$d" "commit-test"; got=$?
  if [ "$s1" -eq 6 ] && [ "$got" -eq 2 ] && grep -q 'BETWEEN two sessions' "$d.out" && [ -s "$d/harness/logs/gel.sha" ]; then
    ok "gel-survit-a-la-session (SPEC commité entre deux sessions ⇒ code 2 au démarrage)"
  else
    ko "gel-survit-a-la-session : session 1 code $s1, session 2 code $got (attendu 6 puis 2)"
    tail -3 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
  # …mais une NOUVELLE campagne (le titre du TODO change) re-scelle sans crier : c'est
  # le chemin de /new-harness-campaign, qui réécrit SPEC.md légitimement.
  d="$(setup "gel-nouvelle-campagne-rescelle")"
  printf '# TODO — campagne « alpha »\n\n- [ ] **[T1]** une\n' > "$d/harness/TODO.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : campagne alpha" >/dev/null 2>&1 )
  MT=1 run_loop "$d" "nothing"; s1=$?
  printf '# TODO — campagne « beta »\n\n- [ ] **[T1]** une\n' > "$d/harness/TODO.md"
  printf 'Objectif gelé de beta.\n' > "$d/harness/SPEC.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : campagne beta" >/dev/null 2>&1 )
  MT=1 run_loop "$d" "nothing"; got=$?
  if [ "$s1" -eq 6 ] && [ "$got" -eq 6 ] && grep -q 're-sealed' "$d.out"; then
    ok "gel-nouvelle-campagne-rescelle (autre campagne ⇒ nouveau sceau, pas de code 2)"
  else
    ko "gel-nouvelle-campagne-rescelle : codes $s1 / $got (attendu 6 / 6), ou « re-scellé » absent"
    tail -3 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
fi

# ── Le répertoire de travail n'appartient pas à la boucle ───────────────────
# Un seul HEAD par répertoire : une autre session qui bascule de branche faisait
# commiter la boucle ailleurs sans un mot (retour de campagne : trois diagnostics
# faux avant de trouver la cause). Et l'arrêt d'une boucle n'était sûr que par PID —
# introuvable dans `ps`, où les sous-shells portent la même ligne de commande.
if [ "$FILTER" = "" ] || case "repertoire" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Le répertoire de travail : branche surveillée, verrou parlant, --stop ──"
  d="$(setup "repertoire-branche-changee")"
  MT=2 run_loop "$d" "switch-branch commit-test"; got=$?
  x=""
  [ "$got" -eq 12 ] || x="$x code=$got"
  grep -q 'the branch changed' "$d.out" || x="$x motif-absent"
  git -C "$d" log --format=%s | grep >/dev/null -e 'rescue' && x="$x sauvetage-commite-sur-la-mauvaise-branche"
  [ "$(git -C "$d" symbolic-ref -q --short HEAD)" = "branche-parasite" ] || x="$x branche-touchee-par-la-boucle"
  [ -z "$x" ] && ok "repertoire-branche-changee (code 12 au retour de l'agent, rien commité ailleurs)" \
              || { ko "repertoire-branche-changee :$x"; tail -3 "$d.out" | sed 's/^/      /'; }

  # Le verrou porte le PID du chef, la branche et l'heure ; `--stop` s'en sert.
  d="$(setup "repertoire-stop-par-le-verrou")"
  printf '#!/usr/bin/env bash\nsleep 4\nexec ./harness/fake-agent.sh "$@"\n' > "$d/harness/slow.sh"
  chmod +x "$d/harness/slow.sh"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : agent lent" >/dev/null 2>&1 )
  ( cd "$d" && exec env AGENT_BIN=./harness/slow.sh FAKE_SCENARIOS="commit-test commit-test commit-test" \
      MAX_TURNS=3 RETRY_WAIT=0 bash ./harness/loop.sh > "$d.out" 2>&1 ) &
  bg_pid=$!
  # `session=` s'écrit dans .lock/info APRÈS la pose des traps : verrou complet.
  wait_until "$WAIT_BOUND" grep -q '^session=' "$d/harness/.lock/info"
  sleep 1
  x=""
  grep -q '^pid=[0-9]' "$d/harness/.lock/info" 2>/dev/null || x="$x pid-absent"
  grep -q '^branche=' "$d/harness/.lock/info" 2>/dev/null || x="$x branche-absente"
  grep -q '^depuis=' "$d/harness/.lock/info" 2>/dev/null || x="$x heure-absente"
  ( cd "$d" && bash ./harness/loop.sh --stop > "$d.stop" 2>&1 ) || x="$x stop-code=$?"
  grep -q 'stop sent to the loop' "$d.stop" || x="$x stop-muet"
  grep -q 'verifying the test suite' "$d.out" && x="$x tour-verifie-malgre-stop"
  wait_until "$WAIT_BOUND" gone "$bg_pid" || { kill -9 "$bg_pid" 2>/dev/null; x="$x boucle-survivante-${WAIT_BOUND}s"; }
  wait "$bg_pid" 2>/dev/null; got=$?
  [ "$got" -eq 130 ] || x="$x code=$got"
  grep -q 'TURN 2' "$d.out" && x="$x tour-2-lance"
  [ -d "$d/harness/.lock" ] && x="$x verrou-laisse"
  [ -z "$x" ] && ok "repertoire-stop-par-le-verrou (PID/branche/heure dans .lock/info, --stop ⇒ l'agent finit, 130 sans vérification, verrou rendu)" \
              || { ko "repertoire-stop-par-le-verrou :$x"; tail -3 "$d.stop" 2>/dev/null | sed 's/^/      /'; }

  # Verrou ORPHELIN (PID mort) : refus PARLANT au lancement, levée par --stop.
  d="$(setup "repertoire-verrou-orphelin")"
  ( sleep 0 ) & dead=$!; wait "$dead" 2>/dev/null
  mkdir -p "$d/harness/.lock"
  printf 'pid=%s\ndepuis=2026-01-01 00:00:00\nbranche=main\nsession=0101-0000\n' "$dead" > "$d/harness/.lock/info"
  MT=1 run_loop "$d" "nothing"; got=$?
  x=""
  [ "$got" -eq 1 ] || x="$x code=$got"
  grep -q 'ORPHANED' "$d.out" || x="$x non-decrit"
  ( cd "$d" && bash ./harness/loop.sh --stop > "$d.stop" 2>&1 ) || x="$x stop-code=$?"
  [ -d "$d/harness/.lock" ] && x="$x verrou-non-leve"
  [ -z "$x" ] && ok "repertoire-verrou-orphelin (décrit au lancement, levé par --stop)" \
              || { ko "repertoire-verrou-orphelin :$x"; tail -2 "$d.stop" 2>/dev/null | sed 's/^/      /'; }
fi

echo "── Signal de relecture SANS-TEST ──"
MT=1 expect "sans-test-signale"  6 "commit-notest" "WITHOUT a new test"
MT=1 expect "doc-ne-crie-pas"    6 "commit-doc"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" ]; then
  if grep -q 'SANS-TEST' "$LAST_DIR/harness/logs/turns.tsv" 2>/dev/null; then
    ko "doc-ne-crie-pas : un tour documentaire a déclenché SANS-TEST"
  else
    ok "doc-ne-crie-pas (aucune ligne SANS-TEST sur un tour documentaire)"
  fi
fi
# Comptage coupé (COLLECT_CMD vide — c'est le cas de toute pile `make`) : le compte vaut 0
# et ne bouge jamais, donc SANS-TEST criait sur CHAQUE commit de code, même quand le tour
# venait d'ajouter un fichier de test. Un signal qui crie à chaque tour ne se lit plus.
ENV="COLLECT_CMD=" MT=1 expect "sans-test-muet-sans-comptage" 6 "commit-test"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" ]; then
  if grep -q 'SANS-TEST' "$LAST_DIR/harness/logs/turns.tsv" 2>/dev/null; then
    ko "sans-test-muet-sans-comptage : SANS-TEST sur un tour qui a AJOUTÉ un test (comptage coupé)"
  else
    ok "sans-test-muet-sans-comptage (comptage coupé, test ajouté ⇒ silence)"
  fi
fi
# …et la contre-épreuve : sans comptage, du code sans AUCUN fichier de test touché crie encore.
ENV="COLLECT_CMD=" MT=1 expect "sans-test-signale-sans-comptage" 6 "commit-notest" "WITHOUT a new test"

echo "── Capteur de poids du chemin de lecture (CONTEXT_BUDGET) ──"
# Sur-budget : la campagne du banc pèse quelques centaines d'octets — un budget
# de 100 doit faire crier le capteur, SANS rien bloquer (le tour se déroule et
# commite normalement, seul le message change).
ENV="CONTEXT_BUDGET=100" \
MT=1 expect "contexte-obese-signale" 6 "commit-test" "mandatory reading path"
# Sous le budget par défaut, il doit se taire : un signal qui crie tout le
# temps ne se lit plus (leçon SANS-TEST).
MT=1 expect "contexte-sous-budget" 6 "commit-test"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" ]; then
  if grep -q 'mandatory reading path' "$LAST_DIR.out" 2>/dev/null; then
    ko "contexte-silencieux-sous-budget : le capteur crie sous le budget"
  else
    ok "contexte-silencieux-sous-budget"
  fi
fi

echo "── Ce que la boucle passe vraiment au CLI ──"
# La consigne doit contenir l'état injecté ET les commandes du projet : sans
# elles, `prompt.md` devrait les recopier — deux endroits à tenir à jour.
# ⚠ `ENV` est éclaté sur les espaces par `run_loop` : pas d'espace dans ces
# valeurs, sinon le mot suivant serait pris pour une commande.
ENV="PROJECT_NOTES=note-de-projet-injectee BUILD_CMD=faux-build" \
MT=1 expect "consigne-injectee" 6 "commit-test"
if [ -n "${LAST_DIR:-}" ] && [ "$FILTER" = "" ]; then
  p="$(ls "$LAST_DIR"/harness/logs/turn-1-*.prompt.md 2>/dev/null | head -1)"
  manque=""
  grep -q 'bash run-tests.sh' "$p" 2>/dev/null      || manque="$manque TEST_CMD"
  grep -q 'faux-build' "$p" 2>/dev/null             || manque="$manque BUILD_CMD"
  grep -q 'note-de-projet-injectee' "$p" 2>/dev/null || manque="$manque PROJECT_NOTES"
  grep -q '\[T1\]' "$p" 2>/dev/null                 || manque="$manque tâche-courante"
  grep -q 'appels d.outils' "$p" 2>/dev/null        || manque="$manque budget"
  [ -z "$manque" ] && ok "consigne-contient-tout (commandes, notes, tâche, budget)" \
                   || ko "consigne-injectee : manque$manque"
fi
# Un drapeau suivi de RIEN avale l'option suivante. Vérifié sur l'argv REÇU.
if [ "$FILTER" = "" ] || case "argv-denylist" in *"$FILTER"*) true ;; *) false ;; esac; then
  d="$(setup "argv-denylist")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="" bash ./harness/loop.sh >"$d.out" 2>&1 )
  if grep -q -- '--disallowedTools' "$d/harness/logs/.fake-argv" 2>/dev/null; then
    ko "argv-denylist-vide : --disallowedTools passé sans valeur (avale l'option suivante)"
  elif grep -q -- '--output-format' "$d/harness/logs/.fake-argv" 2>/dev/null; then
    ok "argv-denylist-vide (drapeau omis, --output-format intact)"
  else
    ko "argv-denylist-vide : argv non capturé"
  fi
  d="$(setup "argv-denylist-pleine")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="WebFetch WebSearch" bash ./harness/loop.sh >"$d.out" 2>&1 )
  if grep -A2 -- '--disallowedTools' "$d/harness/logs/.fake-argv" 2>/dev/null | grep >/dev/null -e 'WebFetch'; then
    ok "argv-denylist-pleine (chaque outil refusé arrive en argument distinct)"
  else
    ko "argv-denylist-pleine : la denylist n'atteint pas le CLI"
  fi
  # Refuser l'USAGE d'un MCP ne l'empêche pas d'être CHARGÉ : mesuré, dix
  # serveurs montés et maintenus pendant les 780 s d'un tour, tous refusés
  # nommément. `--strict-mcp-config` est la seule prise côté Claude. En `auto`
  # (le défaut) le moteur suit ce que le projet a déjà déclaré ; il ne se pose
  # PAS quand le projet ne refuse aucun mcp__*, sinon on couperait les MCP de
  # quelqu'un qui les veut.
  d="$(setup "argv-strict-mcp")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="WebFetch mcp__pixellab" bash ./harness/loop.sh >"$d.out" 2>&1 )
  x=""
  grep -qxF -- '--strict-mcp-config' "$d/harness/logs/.fake-argv" 2>/dev/null || x="$x absent-alors-que-mcp-refuse"
  grep -q 'MCP servers not loaded' "$d.out" || x="$x preflight-muet"
  d="$(setup "argv-strict-mcp-sans-mcp")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="WebFetch" OPERATOR_CONFIG=inherit bash ./harness/loop.sh >"$d.out" 2>&1 )
  grep -qxF -- '--strict-mcp-config' "$d/harness/logs/.fake-argv" 2>/dev/null && x="$x pose-sans-raison"
  d="$(setup "argv-strict-mcp-off")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="mcp__pixellab" CLAUDE_STRICT_MCP=off bash ./harness/loop.sh >"$d.out" 2>&1 )
  grep -qxF -- '--strict-mcp-config' "$d/harness/logs/.fake-argv" 2>/dev/null && x="$x off-ignore"
  grep -q 'loading is paid for' "$d.out" || x="$x off-sans-avertissement"
  [ -z "$x" ] && ok "argv-strict-mcp (posé si DISALLOWED refuse un mcp__*, jamais sinon, off annoncé)" \
              || ko "argv-strict-mcp :$x"

  # La config PERSONNELLE de l'opérateur (hooks, plugins, skills, MCP) reste
  # hors des tours et des examens par défaut ; inherit la ramène (#31).
  d="$(setup "argv-isolation")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="WebFetch" bash ./harness/loop.sh >"$d.out" 2>&1 )
  x=""
  grep -A1 -xF -- '--setting-sources' "$d/harness/logs/.fake-argv" 2>/dev/null | grep -qxF 'project,local' || x="$x reglages-de-l-operateur"
  grep -qxF -- '--strict-mcp-config' "$d/harness/logs/.fake-argv" 2>/dev/null || x="$x mcp-du-compte"
  grep -q 'operator config set aside for Claude' "$d.out" || x="$x preflight-muet"
  d="$(setup "argv-isolation-inherit")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="WebFetch" OPERATOR_CONFIG=inherit bash ./harness/loop.sh >"$d.out" 2>&1 )
  grep -qxF -- '--setting-sources' "$d/harness/logs/.fake-argv" 2>/dev/null && x="$x inherit-ignore"
  [ -f "$d/harness/logs/.fake-argv" ] || x="$x inherit-sans-tour"
  [ -z "$x" ] && ok "argv-isolation (réglages et MCP de l'opérateur écartés, inherit les ramène)" \
              || ko "argv-isolation :$x"

  # Les motifs À ESPACES (Bash(git push:*)…) : impossibles dans DISALLOWED
  # (découpé sur les espaces), ils passent par DISALLOWED_PATTERNS séparés par
  # « | » et doivent arriver au CLI en UN argument chacun, intacts.
  d="$(setup "argv-patterns")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="WebFetch" DISALLOWED_PATTERNS='Bash(git push:*)|Bash(gh pr create:*)' \
      bash ./harness/loop.sh >"$d.out" 2>&1 )
  if grep -qxF -- 'Bash(git push:*)' "$d/harness/logs/.fake-argv" 2>/dev/null \
     && grep -qxF -- 'Bash(gh pr create:*)' "$d/harness/logs/.fake-argv" 2>/dev/null; then
    ok "argv-patterns (motifs à espaces intacts, un argument chacun)"
  else
    ko "argv-patterns : les motifs n'atteignent pas le CLI entiers"
    grep -A4 -- '--disallowedTools' "$d/harness/logs/.fake-argv" 2>/dev/null | sed 's/^/      /'
  fi
  # DISALLOWED vide + motifs seuls : le drapeau doit quand même être posé.
  d="$(setup "argv-patterns-seuls")"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      DISALLOWED="" DISALLOWED_PATTERNS='Bash(git push:*)' bash ./harness/loop.sh >"$d.out" 2>&1 )
  if grep -q -- '--disallowedTools' "$d/harness/logs/.fake-argv" 2>/dev/null \
     && grep -qxF -- 'Bash(git push:*)' "$d/harness/logs/.fake-argv" 2>/dev/null; then
    ok "argv-patterns-seuls (drapeau posé même sans DISALLOWED)"
  else
    ko "argv-patterns-seuls"
  fi

  # Le tag [model:…] d'une tâche choisit le modèle de SON tour ; sans tag, le
  # MODEL global s'applique — les tâches mécaniques ne paient plus le tarif
  # des tâches dures.
  d="$(setup "modele-par-tache")"
  printf '# TODO — campagne « banc »\n\n- [ ] **[T1]** mécanique [model:sonnet-banc]\n- [ ] **[T2]** dure\n' > "$d/harness/TODO.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : todo modèle" >/dev/null 2>&1 )
  ( cd "$d" && FAKE_SCENARIOS=commit-test AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      MODEL=global-banc bash ./harness/loop.sh >"$d.out" 2>&1 )
  if grep -A1 -x -- '--model' "$d/harness/logs/.fake-argv" 2>/dev/null | grep >/dev/null -e 'sonnet-banc'; then
    ok "modele-par-tache (le tag [model:…] gagne sur MODEL global)"
  else
    ko "modele-par-tache : --model reçu = $(grep -A1 -x -- '--model' "$d/harness/logs/.fake-argv" 2>/dev/null | tail -1)"
  fi
  # …et la tâche du tour est écrite dans turns.tsv (task=T1) : coût par tâche,
  # mapping exact du tableau de bord.
  if grep -q 'task=T1' "$d/harness/logs/turns.tsv" 2>/dev/null; then
    ok "turns-tsv-porte-la-tache (task=T1)"
  else
    ko "turns-tsv-porte-la-tache : $(tail -1 "$d/harness/logs/turns.tsv" 2>/dev/null)"
  fi
  # …et la durée de la vérification aussi (issue #33) : note VERIFY à 4 colonnes,
  # durée sur la ligne du verdict vert de loop.log.
  x=""
  grep -qE '	T1	VERIFY	duree=[0-9]+s verdict=vert runs=1 contexte=turn-1$' "$d/harness/logs/turns.tsv" 2>/dev/null || x="$x note-VERIFY-absente"
  grep -qE 'suite green \(verified by the loop, not by the agent\) — [0-9]+ s$' "$d/harness/logs/loop.log" 2>/dev/null || x="$x duree-du-vert-absente"
  [ -z "$x" ] && ok "duree-verification-tracee (note VERIFY, durée du vert dans loop.log)" \
              || ko "duree-verification-tracee :$x"
  d="$(setup "modele-global-sans-tag")"
  ( cd "$d" && FAKE_SCENARIOS=commit-test AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 \
      MODEL=global-banc bash ./harness/loop.sh >"$d.out" 2>&1 )
  if grep -A1 -x -- '--model' "$d/harness/logs/.fake-argv" 2>/dev/null | grep >/dev/null -e 'global-banc'; then
    ok "modele-global-sans-tag (MODEL s'applique quand la tâche n'a pas de tag)"
  else
    ko "modele-global-sans-tag"
  fi

  # Le SPEC d'une campagne PRÉCÉDENTE (vécu : campagne mobile jouée avec le
  # SPEC backend) : le préflight doit le voir quand le TODO nomme sa campagne.
  d="$(setup "spec-perime")"
  printf '# TODO — campagne « campagne-notre »\n\n- [ ] **[T1]** x\n' > "$d/harness/TODO.md"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  if grep -q 'does not mention' "$d.out"; then
    ok "preflight-spec-perime (SPEC muet sur la campagne du TODO → signalé)"
  else
    ko "preflight-spec-perime : rien signalé"
  fi
  printf '\ncampagne-notre\n' >> "$d/harness/SPEC.md"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out2" 2>&1 )
  if ! grep -q 'does not mention' "$d.out2"; then
    ok "preflight-spec-conforme (SPEC citant la campagne → silence)"
  else
    ko "preflight-spec-conforme : faux positif"
  fi
fi

echo "── Incidents d'agent et d'API ──"
ENV="AGENT_CONTINUE_MAX=1" \
SEES='S.resumes === 1' expect "reprise-de-session"  0 "max-turns commit-test complete" "resuming session"
ENV="API_RETRY_MAX=2" \
SEES='S.retries === 2' expect "api-transitoire"     7 "api-error api-error api-error" "transient API error"
# Quota épuisé ≠ erreur passagère : deux 429 encaissés par des attentes
# LONGUES (hors comptabilité API_RETRY_MAX), puis le tour aboutit — la
# campagne se termine au lieu de mourir en code 7 au milieu de la nuit.
ENV="API_RETRY_MAX=1 QUOTA_RETRY_WAIT=1 QUOTA_RETRY_MAX=2" \
expect "quota-patiente"      0 "quota-error quota-error commit-test complete" "long wait"
# ... mais la patience est BORNÉE : quota_waits épuisé ⇒ code 7 comme avant.
ENV="API_RETRY_MAX=1 QUOTA_RETRY_WAIT=1 QUOTA_RETRY_MAX=1" \
expect "quota-borne"         7 "quota-error quota-error quota-error" "API unavailable"
# Le libellé NU de la fenêtre d'abonnement (« usage limit reached », sans code
# HTTP) : il ne matche aucun motif réseau. Tant que le test du quota était
# imbriqué sous le transitoire, il n'était jamais atteint — donc aucune attente,
# et la nuit s'arrêtait là. Le motif attendu est ce qui discrimine : sans le
# correctif, la campagne finit quand même 0, mais SANS avoir attendu.
ENV="QUOTA_RETRY_WAIT=1 QUOTA_RETRY_MAX=2" \
expect "quota-libelle-nu"    0 "quota-nu commit-test complete" "long wait"
# Une attente de quota ne doit RIEN prélever sur le budget de rejeu d'une erreur
# transitoire : ici un seul rejeu est autorisé, et il doit rester disponible
# APRÈS l'attente. Avant le compteur dédié, l'attente faisait monter `attempt`
# et le 529 suivant sortait en code 7 sans un seul rejeu.
ENV="API_RETRY_MAX=1 QUOTA_RETRY_WAIT=1 QUOTA_RETRY_MAX=2" \
expect "quota-puis-transitoire" 0 "quota-error api-error commit-test complete" "long wait"
ENV="FAIL_MAX=2" \
expect "agent-plante"        7 "crash crash" "agent error"
expect "aucun-commit"        5 "nothing nothing nothing" "turns without a commit"
ENV="MAX_COST=10" \
SEES='S.costCap === 10' expect "plafond-de-cout"    10 "costly" "cost cap reached"
# Codex a son propre argv et publie des jetons, pas nécessairement des dollars.
# Le faux flux reprend les événements officiels thread.started / item.completed /
# turn.completed afin d'éprouver l'adaptateur et le digest sans réseau.
if [ "$FILTER" = "" ] || case "adaptateur-codex" in *"$FILTER"*) true ;; *) false ;; esac; then
  d="$(setup "adaptateur-codex")"
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex MAX_TOKENS=5000" MT=1 \
    run_loop "$d" "complete"; got=$?
  av="$d/harness/logs/.fake-argv"; x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  [ "$(grep -cx 'exec' "$av" 2>/dev/null)" = 1 ] || x="$x exec-absent-ou-duplique"
  grep -qx -- '--json' "$av" 2>/dev/null || x="$x json-absent"
  grep -qx 'workspace-write' "$av" 2>/dev/null || x="$x sandbox-absent"
  grep -qx 'approval_policy="never"' "$av" 2>/dev/null || x="$x approbation-non-bornee"
  grep -qx '<PROMPT_STDIN>' "$av" 2>/dev/null || x="$x prompt-pas-sur-stdin"
  grep -q -- '--output-format\|--max-turns' "$av" 2>/dev/null && x="$x drapeau-claude-present"
  grep -q 'provider=openai.*total_tokens=1000' "$d/harness/logs/turn-1-"*.log 2>/dev/null || x="$x digest-codex"
  grep -q '^state=completed$' "$d/harness/logs/runtime.state" 2>/dev/null || x="$x etat-terminal"
  grep -q '^provider=codex$' "$d/harness/logs/runtime.state" 2>/dev/null || x="$x fournisseur-etat"
  [ ! -d "$d/harness/.lock" ] || x="$x verrou-reste"
  [ -z "$x" ] && ok "adaptateur-codex (argv natif, JSONL normalisé, état terminal)" \
                || ko "adaptateur-codex :$x"
fi
ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex FAIL_MAX=1" \
expect "echec-terminal-codex" 7 "reported-failure" "agent error"
if [ "$FILTER" = "" ] || case "identifiant-sous-tache" in *"$FILTER"*) true ;; *) false ;; esac; then
  for provider in claude codex; do
    d="$(setup "identifiant-sous-tache-$provider")"
    printf '# TODO\n\n- [ ] **[T16.1]** sous-tâche\n' > "$d/harness/TODO.md"
    git -C "$d" add harness/TODO.md
    git -C "$d" commit -qm 'banc : sous-tâche'
    ENV="AGENT_PROVIDER=$provider FAKE_STREAM_PROVIDER=$provider" MT=1 run_loop "$d" "complete"; got=$?
    if [ "$got" -eq 0 ] && grep -q 'task=T16\.1' "$d/harness/logs/turns.tsv"; then
      ok "identifiant-sous-tache-$provider (attribution T16.1)"
    else
      ko "identifiant-sous-tache-$provider (code=$got, attribution absente)"
    fi
  done
fi
ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex MAX_TOKENS=500" \
expect "plafond-de-jetons-codex" 13 "costly" "token cap reached"
# Claude compte son cache À PART de input_tokens : 600 + 100 écrits + 200 lus + 100
# en sortie font 1000, dont 700 seulement étaient vus — le plafond de 950 ne
# mordait pas au premier tour (#27).
ENV="MAX_TOKENS=950" MT=1 \
expect "plafond-de-jetons-claude-cache" 13 "costly" "token cap reached"
# `modelUsage` compte aussi le second modèle du CLI, que `usage` oublie ; le coût
# l'inclut déjà, les jetons doivent suivre la même base (#30). 10+100+200 et 5
# pour le principal, 40 et 3 pour le second : 358, pas 315.
if [ "$FILTER" = "" ] || case "jetons-modelusage" in *"$FILTER"*) true ;; *) false ;; esac; then
  mu="$ROOT/modelusage.jsonl"
  printf '%s\n' '{"type":"result","subtype":"success","usage":{"input_tokens":10,"cache_creation_input_tokens":100,"cache_read_input_tokens":200,"output_tokens":5},"modelUsage":{"principal":{"inputTokens":10,"outputTokens":5,"cacheReadInputTokens":200,"cacheCreationInputTokens":100},"second":{"inputTokens":40,"outputTokens":3}}}' > "$mu"
  mu_py=python3; command -v python3 >/dev/null 2>&1 && python3 -c '' 2>/dev/null || mu_py=python
  mu_line="$("$mu_py" "$HERE/digest.py" "$mu" 2>&1 | grep '^HARNESS_RESULT')"
  case "$mu_line" in
    *"cached_tokens=200 output_tokens=8 total_tokens=358"*) ok "jetons-modelusage (le second modèle du CLI est compté)" ;;
    *) ko "jetons-modelusage : $mu_line" ;;
  esac
fi
ENV="MAX_TOKENS=500 FAKE_OMIT_USAGE=1" \
expect "plafond-de-jetons-indisponible" 13 "costly" "(no|any) token measurement"
ENV="MAX_WALL_MINUTES=0.0001" \
expect "plafond-de-duree" 14 "costly" "maximum session duration reached"
# Le tour qui FINIT la campagne en crevant le plafond : la certification est
# gratuite (aucun token), elle doit passer AVANT l'arrêt code 10 — sinon il
# faut repayer une session entière juste pour rejouer les tests (1,61 $ vécu).
ENV="MAX_COST=10" \
expect "complete-certifie-avant-plafond" 0 "complete-costly" "COMPLETE verified"
# Relever le plafond SANS arrêter la boucle : un fichier logs/MAX_COST lu en tête du
# tour suivant, appliqué, consommé (retour de campagne : à deux tâches de la fin, le
# code 10 obligeait à arrêter et relancer). 30 $ de plafond, 25 $ le tour : sans la
# consigne le tour 2 sort en 10 ; avec 100 $ à chaud, trois tours passent.
if [ "$FILTER" = "" ] || case "plafond-a-chaud" in *"$FILTER"*) true ;; *) false ;; esac; then
  d="$(setup "plafond-a-chaud")"
  mkdir -p "$d/harness/logs" && printf '100\n' > "$d/harness/logs/MAX_COST"
  ENV="MAX_COST=30" MT=3 run_loop "$d" "costly costly costly"; got=$?
  if [ "$got" -eq 6 ] && grep -q 'changed on the fly: 30 → 100' "$d.out" && [ ! -f "$d/harness/logs/MAX_COST" ]; then
    ok "plafond-a-chaud (MAX_COST 30 → 100 en cours de session, consigne consommée)"
  else
    ko "plafond-a-chaud : code $got attendu 6, ou consigne non appliquée / non consommée"
    tail -4 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
  # Une consigne illisible s'ignore en le disant ; le plafond ne bouge pas.
  d="$(setup "plafond-a-chaud-illisible")"
  mkdir -p "$d/harness/logs" && printf 'beaucoup\n' > "$d/harness/logs/MAX_COST"
  ENV="MAX_COST=30" MT=3 run_loop "$d" "costly costly costly"; got=$?
  if [ "$got" -eq 10 ] && grep -q 'unreadable' "$d.out"; then
    ok "plafond-a-chaud-illisible (ignorée en le disant, code 10 au tour 2)"
  else
    ko "plafond-a-chaud-illisible : code $got attendu 10, ou consigne avalée en silence"
  fi
fi
# TURN_TIMEOUT n'avait AUCUN cas : le rc 124 était bien vu, mais deux tours coupés
# d'affilée sortaient en code 7 « quota, auth ou bug ? » (le dernier ❌ — celui que le
# tableau de bord affiche comme motif d'arrêt), et le `die` tombait AVANT le sauvetage
# du second tour coupé. L'agent lent laisse une trace à chaque tour : elle doit être
# sauvée les DEUX fois, la seconde juste avant l'arrêt.
if [ "$FILTER" = "" ] || case "timeout" in *"$FILTER"*) true ;; *) false ;; esac; then
  if command -v timeout >/dev/null 2>&1 || command -v gtimeout >/dev/null 2>&1; then
    d="$(setup "timeout-diagnostic")"
    printf '#!/usr/bin/env bash\necho "note laissée par un tour coupé" >> NOTES.md\nsleep 6\nexec ./harness/fake-agent.sh "$@"\n' > "$d/harness/slow.sh"
    chmod +x "$d/harness/slow.sh"
    ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : agent lent" >/dev/null 2>&1 )
    ( cd "$d" && env AGENT_BIN=./harness/slow.sh FAKE_SCENARIOS="commit-test commit-test" \
        TURN_TIMEOUT=2 MAX_TURNS=2 RETRY_WAIT=0 bash ./harness/loop.sh > "$d.out" 2>&1 ); got=$?
    x=""
    [ "$got" -eq 7 ] || x="$x code=$got"
    grep '❌' "$d.out" | tail -1 | grep >/dev/null -e 'TURN_TIMEOUT' || x="$x motif-d-arret-faux"
    [ "$(git -C "$d" log --format=%s | grep -c '^harness: rescue')" -ge 2 ] || x="$x second-tour-non-sauve-avant-l-arret"
    [ -z "$x" ] && ok "timeout-diagnostic (code 7 nommant TURN_TIMEOUT, les deux tours coupés sauvés)" \
                || { ko "timeout-diagnostic :$x"; grep '❌' "$d.out" | tail -1 | sed 's/^/      /'; }
  else
    SKIP=$((SKIP+1)); printf '  · timeout absent — TURN_TIMEOUT non éprouvé\n'
  fi
fi

echo "── Crochets du projet avant chaque vérification ──"
# STOP_APP est documentée « jouée avant toute vérification » : elle doit
# laisser une trace À CHAQUE vérification. Le témoin vit HORS du dépôt (dans
# le dépôt, il salirait l'arbre et déclencherait un sauvetage à tort).
rm -f "$ROOT/stop-temoin"
ENV="STOP_APP=date>>../stop-temoin" \
MT=1 expect "stop-app-tour-vert" 6 "commit-test"
if [ "$FILTER" = "" ] || case "stop-app" in *"$FILTER"*) true ;; *) false ;; esac; then
  if [ -s "$ROOT/stop-temoin" ]; then
    ok "stop-app-invoquee (trace laissée avant la vérification)"
  else
    ko "stop-app-invoquee : témoin absent — STOP_APP n'est jamais jouée"
  fi
fi
# project_preverify : même contrat, en fonction — l'assainissement du projet
# (tuer un worker zombie, un serveur de dev) avant chaque vérification.
if [ "$FILTER" = "" ] || case "preverify" in *"$FILTER"*) true ;; *) false ;; esac; then
  # Le crochet ABSENT est le cas coûteux : quatre arrêts injustifiés, parce que
  # l'avertissement vivait dans un commentaire de project.sh — là où on ne le
  # relit plus une fois la campagne lancée. Le préflight le dit maintenant.
  d="$(setup "preverify-absente")"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 ); got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x check=$got"
  grep -q 'project_preverify not declared' "$d.out" || x="$x preflight-muet"
  grep -q 'FALSE REDS' "$d.out" || x="$x cause-non-nommee"
  d="$(setup "preverify-declaree-silencieuse")"
  printf 'project_preverify() { :; }\n' >> "$d/harness/project.sh"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  grep -q 'project_preverify not declared' "$d.out" && x="$x crie-alors-que-declaree"
  [ -z "$x" ] && ok "preverify-absente-annoncee (garde-fou inactif annoncé, muet une fois déclaré)" \
              || ko "preverify-absente-annoncee :$x"
  d="$(setup "preverify-invoquee")"
  printf 'project_preverify() { date >> ../preverify-temoin; }\n' >> "$d/harness/project.sh"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : preverify" >/dev/null 2>&1 )
  MT=1 run_loop "$d" "commit-test"
  if [ -s "$ROOT/preverify-temoin" ]; then
    ok "preverify-invoquee (le crochet du projet est joué avant la vérification)"
  else
    ko "preverify-invoquee : témoin absent — project_preverify n'est jamais jouée"
  fi
fi

# ── Vérification rejouée : un flake ne survit pas à deux runs ──────────────
# Une suite qui échoue au 1er run et passe au 2e est un FLAKE (worker zombie,
# verrou résiduel) : la boucle doit continuer, le dire, et le noter dans
# turns.tsv. Une VRAIE régression, elle, échoue les deux runs (cas break plus
# haut : toujours code 11). Le marqueur du flake vit HORS du dépôt.
if [ "$FILTER" = "" ] || case "flake" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Vérification rejouée (VERIFY_RETRIES) ──"
  d="$(setup "verif-flake")"
  printf '#!/usr/bin/env bash\nif [ -f ../verif-flake.marqueur ]; then exit 0; fi\ntouch ../verif-flake.marqueur\nexit 1\n' > "$d/flaky.sh"
  printf 'TEST_CMD="bash run-tests.sh && bash flaky.sh"\n' >> "$d/harness/project.sh"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : suite flaky" >/dev/null 2>&1 )
  MT=3 run_loop "$d" "commit-test complete"; got=$?
  if [ "$got" -eq 0 ] && grep -q 'FLAKE' "$d.out" && grep -q 'FLAKE' "$d/harness/logs/turns.tsv" 2>/dev/null \
     && monitor_sees "$d/harness/logs/loop.log" 'S.flakes >= 1'; then
    ok "flake-rejoue-et-signale (campagne poursuivie, tag FLAKE en supervision et turns.tsv)"
  else
    ko "flake-rejoue-et-signale : code $got attendu 0, ou tag FLAKE absent"
    tail -6 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
  # Issue #30 : le rejeu est INTÉGRAL — son coût est annoncé (politique de rejeu, durée du
  # run rouge, rejeux restants) et le réglage qui l'évite, rappelé.
  x=""
  grep -q 'verification (turn 1) — full re-run(s) if red: 1' "$d.out" || x="$x politique-non-annoncee"
  grep -qE 'suite red \(run 1, [0-9]+ s\) — re-runs left: 1' "$d.out" || x="$x duree-ou-rejeux-restants-absents"
  grep -q 'VERIFY_RETRIES=0 (project.sh) skips this full re-run' "$d.out" || x="$x rappel-VERIFY_RETRIES-absent"
  [ -z "$x" ] && ok "rejeu-cout-annonce (politique annoncée, durée, rejeux restants, rappel VERIFY_RETRIES=0)" \
              || ko "rejeu-cout-annonce :$x"

  # VERIFY_RETRIES=0 restaure l'ancien comportement : le flake compte rouge.
  d="$(setup "verif-flake-off")"
  printf '#!/usr/bin/env bash\nif [ -f ../verif-flake-off.marqueur ]; then exit 0; fi\ntouch ../verif-flake-off.marqueur\nexit 1\n' > "$d/flaky.sh"
  printf 'TEST_CMD="bash run-tests.sh && bash flaky.sh"\n' >> "$d/harness/project.sh"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : suite flaky" >/dev/null 2>&1 )
  ENV="VERIFY_RETRIES=0" MT=1 run_loop "$d" "commit-test"
  if grep -q 'suite RED after this turn' "$d.out" && ! grep -q 'FLAKE' "$d.out" \
     && grep -q 'no re-run left' "$d.out" && ! grep -q 'skips this full re-run' "$d.out"; then
    ok "flake-desactivable (VERIFY_RETRIES=0 = ancien comportement, rouge au 1er run)"
  else
    ko "flake-desactivable : rejeu joué malgré VERIFY_RETRIES=0, ou rouge non signalé"
    tail -4 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi
  # VERIFY_RETRIES invalide : `1+1` bouclait sans fin (le `[ -gt ]` échoue, rien
  # ne sort), `08` cassait `$(( ))` (octal invalide). Suite toujours rouge, runs comptés
  # HORS du dépôt : `1+1` → aucun rejeu (1 run, averti), `08` → 8 rejeux (9 runs).
  for vr in "1+1:1" "08:9"; do
    v="${vr%%:*}"; want="${vr##*:}"; n="verif-retries-$want"
    d="$(setup "$n")"
    printf '#!/usr/bin/env bash\nprintf "x\\n" >> ../%s.runs\nexit 1\n' "$n" > "$d/rouge.sh"
    printf 'TEST_CMD="bash rouge.sh"\n' >> "$d/harness/project.sh"
    ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : suite rouge" >/dev/null 2>&1 )
    ENV="VERIFY_RETRIES=$v" MT=1 run_loop "$d" "commit-test"
    runs="$(wc -l < "$ROOT/$n.runs" 2>/dev/null | tr -d ' ')"
    x=""
    [ "${runs:-0}" = "$want" ] || x="$x runs=${runs:-0}-attendu-$want"
    grep -q 'suite RED after this turn' "$d.out" || x="$x rouge-non-signale"
    if [ "$v" = "1+1" ]; then
      grep -q 'VERIFY_RETRIES="1+1" is not an integer' "$d.out" || x="$x avertissement-absent"
    fi
    [ -z "$x" ] && ok "verify-retries-invalide-$v (la boucle se termine, $want run(s) de TEST_CMD)" \
                || { ko "verify-retries-invalide-$v :$x"; tail -4 "$d.out" 2>/dev/null | sed 's/^/      /'; }
  done
fi

# ── L'EXAMEN ── un second agent relit le tour, ses retouches deviennent la tâche
# du tour suivant, et l'on assèche jusqu'au CLEAN. C'est la seule garantie du
# moteur qui porte sur le CONTENU du travail : tout le reste vérifie qu'on n'a
# rien cassé, jamais que la tâche annoncée est faite. Le faux examinateur rend
# un verdict scripté (FAKE_AUDIT_SCENARIOS), donc aucun quota n'est consommé.
if [ "$FILTER" = "" ] || case "examen" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── L'examen du tour et son assèchement (AUDIT) ──"
  # $1 = nom du cas, $2 = scénarios de tour, $3 = scénarios d'examen,
  # $4 = MAX_TURNS, $5… = variables d'environnement supplémentaires.
  run_examen() {
    local d nom scen aud mt
    nom="$1"; scen="$2"; aud="$3"; mt="$4"; shift 4
    d="$(setup "$nom")" || return 1
    ( cd "$d" && env FAKE_SCENARIOS="$scen" FAKE_AUDIT_SCENARIOS="$aud" \
        AGENT_BIN=./harness/fake-agent.sh AUDIT=1 MAX_TURNS="$mt" \
        RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 "$@" \
        bash ./harness/loop.sh > "$d.out" 2>&1 )
    EXAMEN_RC=$?; EXAMEN_DIR="$d"
    return 0
  }

  # Un tour propre passe, et l'INDICATEUR est écrit : sans lui, on ne sait pas
  # ce que la tâche a coûté d'examens ni combien de retouches y ont été trouvées.
  run_examen "examen-clean" "commit-test complete" "audit-clean audit-clean" 3
  x=""
  [ "$EXAMEN_RC" -eq 0 ] || x="$x code=$EXAMEN_RC"
  grep -q 'REVIEW.*CLEAN' "$EXAMEN_DIR.out" || x="$x verdict-absent-de-la-supervision"
  grep -q 'verdict=clean' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null || x="$x audit.tsv-muet"
  grep -q 'examen=1/' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null || x="$x compteur-de-tours-absent"
  grep -q 'AUDIT' "$EXAMEN_DIR/harness/logs/turns.tsv" 2>/dev/null || x="$x turns.tsv-sans-tag-AUDIT"
  grep -qE 'AUDIT	task=.* duree=[0-9]+s$' "$EXAMEN_DIR/harness/logs/turns.tsv" 2>/dev/null || x="$x AUDIT-sans-duree"
  grep -qE 'REVIEW.*CLEAN.* · [0-9]+ s$' "$EXAMEN_DIR.out" || x="$x duree-examen-absente-de-la-supervision"
  [ -z "$x" ] && ok "examen-clean-laisse-passer (verdict CLEAN, indicateur écrit, durée comprise)" \
              || ko "examen-clean-laisse-passer :$x"

  # Le même contrat doit couvrir l'examinateur Codex : prompt sur stdin,
  # sandbox lecture seule et métriques token normalisées dans les journaux.
  run_examen "examen-codex" "commit-test complete" "audit-clean audit-clean" 3 \
             AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex FAKE_TOKEN_USAGE=1000 \
             MAX_TOKENS=10000
  x=""
  [ "$EXAMEN_RC" -eq 0 ] || x="$x code=$EXAMEN_RC"
  av="$EXAMEN_DIR/harness/logs/.fake-argv-audit"
  grep -A1 -x -- '--sandbox' "$av" 2>/dev/null | grep >/dev/null -x -e 'read-only' || x="$x sandbox-audit-absent"
  grep -qx '<PROMPT_STDIN>' "$av" 2>/dev/null || x="$x prompt-stdin-absent"
  grep -q 'provider=openai' "$EXAMEN_DIR/harness/logs/turns.tsv" 2>/dev/null || x="$x fournisseur-absent"
  grep -q 'total_tokens=1000' "$EXAMEN_DIR/harness/logs/turns.tsv" 2>/dev/null || x="$x tokens-absents"
  [ -z "$x" ] && ok "examen-codex (adaptateur, lecture seule, tokens)" \
              || ko "examen-codex :$x"

  # L'IA qui lance reste rédactrice ; `other` choisit vraiment l'autre
  # fournisseur pour l'examen et le runtime expose son logo pendant ce rôle.
  run_examen "examen-croise" "commit-test complete" "audit-clean audit-clean" 3 \
             COLLAB_MODE=cross-review REVIEW_AGENT_BIN=./harness/fake-agent.sh \
             MAX_TOKENS=10000 MAX_COST=50
  x=""
  [ "$EXAMEN_RC" -eq 0 ] || x="$x code=$EXAMEN_RC"
  ls "$EXAMEN_DIR"/harness/logs/audit-1-*-codex.log >/dev/null 2>&1 || x="$x avis-codex-absent"
  grep -q 'provider=openai' "$EXAMEN_DIR"/harness/logs/audit-1-*-codex.log 2>/dev/null || x="$x flux-reviewer-incorrect"
  grep -q 'collaboration: cross-review.*main=claude.*reviewer=codex' "$EXAMEN_DIR.out" || x="$x roles-non-annonces"
  # Codex ne publie pas de dollars : son examen n'est pas gratuit pour autant (#34).
  grep -q 'codex publishes no dollar cost: MAX_COST does not count' "$EXAMEN_DIR.out" || x="$x preflight-muet"
  grep -q 'review (codex) call published no dollar cost' "$EXAMEN_DIR.out" || x="$x cout-tu"
  grep -q 'unpriced call(s))' "$EXAMEN_DIR.out" || x="$x bilan-sans-appels-non-chiffres"
  grep -q 'cost_usd=?' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null || x="$x faux-zero-dans-audit.tsv"
  grep -qE '	REVIEW	model=.*cost_usd=\?.*total_tokens=[0-9]' "$EXAMEN_DIR/harness/logs/turns.tsv" 2>/dev/null || x="$x examen-absent-de-turns.tsv"
  grep -q '^reviewer: codex · model: ' "$EXAMEN_DIR"/harness/logs/audit-1-*-codex.log 2>/dev/null || x="$x modele-absent-du-compte-rendu"
  [ -z "$x" ] && ok "examen-croise (Claude rédige, Codex examine)" \
              || ko "examen-croise :$x"

  # En double examen, les deux avis existent et un rapport combiné devient la
  # source unique transmise au tour de correction.
  run_examen "examen-double" "commit-test commit-test complete" "audit-2 audit-clean audit-clean audit-clean" 4 \
             COLLAB_MODE=dual-review REVIEW_AGENT_BIN=./harness/fake-agent.sh \
             MAX_TOKENS=10000
  x=""
  [ "$EXAMEN_RC" -eq 0 ] || x="$x code=$EXAMEN_RC"
  ls "$EXAMEN_DIR"/harness/logs/audit-1-*-codex.log >/dev/null 2>&1 || x="$x avis-codex-absent"
  ls "$EXAMEN_DIR"/harness/logs/audit-1-*-claude.log >/dev/null 2>&1 || x="$x avis-claude-absent"
  c="$(ls "$EXAMEN_DIR"/harness/logs/audit-1-*-combined.rapport.md 2>/dev/null | head -1)"
  grep -q '^# Avis codex' "$c" 2>/dev/null || x="$x rapport-codex-absent"
  grep -q '^# Avis claude' "$c" 2>/dev/null || x="$x rapport-claude-absent"
  grep -q 'dual review: codex=retouches (2).*claude=clean (0).*retouches (2)' "$EXAMEN_DIR.out" || x="$x agregation-muette"
  p="$(ls "$EXAMEN_DIR"/harness/logs/turn-2-*.prompt.md 2>/dev/null | head -1)"
  grep -q 'would pass without the code too' "$p" 2>/dev/null || x="$x rapport-agrege-non-transmis"
  [ -z "$x" ] && ok "examen-double (deux fournisseurs, avis agrégés)" \
              || ko "examen-double :$x"

  # LE CAS CENTRAL : l'examen refuse, le tour suivant est un tour de CORRECTION
  # (il ne prend AUCUNE nouvelle case), le rapport lui arrive INTACT dans sa
  # consigne, et l'assèchement s'arrête au CLEAN. L'indicateur porte alors
  # l'historique des retouches, tour par tour.
  run_examen "examen-assechement" "commit-test commit-test complete" \
             "audit-2 audit-clean audit-clean" 4
  x=""; p="$(ls "$EXAMEN_DIR"/harness/logs/turn-2-*.prompt.md 2>/dev/null | head -1)"
  [ "$EXAMEN_RC" -eq 0 ] || x="$x code=$EXAMEN_RC"
  grep -q '2 fix(es)' "$EXAMEN_DIR.out" || x="$x retouches-non-annoncees"
  grep -q 'Tour de CORRECTION' "$p" 2>/dev/null || x="$x consigne-sans-tour-de-correction"
  # Le CORPS du rapport, pas seulement le verdict : c'est lui que le tour doit
  # corriger, et c'est le chemin `digest.py --reponse` qu'on éprouve ici.
  grep -q 'would pass without the code too' "$p" 2>/dev/null || x="$x rapport-non-transmis"
  grep -q 'Prochaine tâche non cochée' "$p" 2>/dev/null && x="$x nouvelle-tache-proposee"
  grep -q 'fixes 2→0' "$EXAMEN_DIR.out" || x="$x historique-des-retouches-absent"
  # Le coût du tour de correction reste imputé à la tâche EXAMINÉE, pas à la
  # suivante : sa case est cochée, la lecture naïve du TODO se tromperait.
  grep 'T2' "$EXAMEN_DIR/harness/logs/turns.tsv" 2>/dev/null | grep >/dev/null -e 'task=T1' \
    || x="$x cout-impute-a-la-mauvaise-tache"
  [ -z "$x" ] && ok "examen-assechement (retouches → tour de correction → CLEAN, 2→0)" \
              || ko "examen-assechement :$x"
  # L'examen de rang 2 ne recevait que le diff du tour de CORRECTION : ni le travail
  # d'origine, ni la liste des retouches demandées. Retouche 1 corrigée, retouche 2
  # ignorée ⇒ CLEAN sur un diff propre, « 2→0 » au journal, retouche 2 perdue. « L'examen
  # suivant tranchera sur pièces » exige les pièces : le rapport précédent et le diff de
  # la tâche ENTIÈRE, depuis son premier tour.
  ap2="$(ls "$EXAMEN_DIR"/harness/logs/audit-2-*.prompt.md 2>/dev/null | head -1)"
  x=""
  grep -q 'would pass without the code too' "$ap2" 2>/dev/null || x="$x rapport-precedent-absent"
  grep -q '^+FEATURE_1=1' "$ap2" 2>/dev/null || x="$x diff-d-origine-absent"
  [ -z "$x" ] && ok "examen-rang2-recoit-le-dossier (rapport précédent + diff depuis le premier tour)" \
              || ko "examen-rang2-recoit-le-dossier :$x"

  # L'assèchement est BORNÉ : un examinateur zélé trouverait toujours quelque
  # chose. Au plafond, le reste devient une dette nommée dans BUGS.md et la
  # campagne AVANCE — elle ne meurt pas, et elle ne boucle pas non plus.
  run_examen "examen-plafond" "commit-test commit-test commit-test complete" \
             "audit-2 audit-2 audit-clean audit-clean" 5 AUDIT_MAX_ROUNDS=2
  x=""
  [ "$EXAMEN_RC" -eq 0 ] || x="$x code=$EXAMEN_RC"
  grep -q 'ABANDONED' "$EXAMEN_DIR.out" || x="$x abandon-non-annonce"
  grep -q 'Inconclusive review' "$EXAMEN_DIR/harness/BUGS.md" 2>/dev/null || x="$x dette-absente-de-BUGS.md"
  grep -q 'fixes 2→2' "$EXAMEN_DIR.out" || x="$x historique-absent"
  monitor_sees "$EXAMEN_DIR/harness/logs/loop.log" 'S.auditGiveUp === 1 && S.auditFixes >= 1 && S.audits >= 3' || x="$x monitor-aveugle"
  [ -z "$x" ] && ok "examen-plafond (abandon au plafond, dette dans BUGS.md, campagne poursuivie)" \
              || ko "examen-plafond :$x"

  # Fin de session (MAX_TURNS, plafond de coût, tout `die`, un signal) avec des retouches
  # EN ATTENTE : l'état ne vivait qu'en mémoire — la case restait cochée, le rapport était
  # effacé au lancement suivant, BUGS.md muet, et le tour d'après prenait la tâche suivante.
  # Avec les sessions courtes que les commandes recommandent (MAX_TURNS=3), l'assèchement
  # était faux à chaque frontière. Le reste part dans BUGS.md, comme au plafond.
  run_examen "examen-en-attente-survit-a-la-session" "commit-test" "audit-2" 1
  x=""
  [ "$EXAMEN_RC" -eq 6 ] || x="$x code=$EXAMEN_RC"
  grep -q 'Inconclusive review' "$EXAMEN_DIR/harness/BUGS.md" 2>/dev/null || x="$x dette-absente-de-BUGS.md"
  grep -q 'would pass without' "$EXAMEN_DIR/harness/BUGS.md" 2>/dev/null || x="$x rapport-absent-de-BUGS.md"
  [ -z "$(git -C "$EXAMEN_DIR" status --porcelain)" ] || x="$x BUGS.md-non-commite"
  [ -z "$x" ] && ok "examen-en-attente-survit-a-la-session (retouches consignées dans BUGS.md, commitées)" \
              || ko "examen-en-attente-survit-a-la-session :$x"

  # Une campagne ne se DÉCLARE PAS finie avec des retouches en attente sur sa
  # dernière tâche : c'est le tour où plus personne ne repasse derrière.
  run_examen "examen-refuse-complete" "complete commit-test complete" \
             "audit-1 audit-clean audit-clean" 4
  x=""; p2="$(ls "$EXAMEN_DIR"/harness/logs/turn-2-*.prompt.md 2>/dev/null | head -1)"
  [ "$EXAMEN_RC" -eq 0 ] || x="$x code=$EXAMEN_RC"
  grep -q 'COMPLETE claimed while the review' "$EXAMEN_DIR.out" || x="$x complete-accepte-malgre-les-retouches"
  # …et le tour de correction doit SAVOIR que la campagne était revendiquée
  # finie : sinon il corrige, ne re-revendique rien, et la campagne tourne
  # jusqu'au plafond de tours sur une campagne pourtant terminée.
  grep -q 'revendiquée terminée' "$p2" 2>/dev/null || x="$x correction-ignore-la-revendication"
  grep -q 'COMPLETE verified' "$EXAMEN_DIR.out" || x="$x complete-jamais-certifie-apres-correction"
  [ -z "$x" ] && ok "examen-refuse-un-COMPLETE-avec-retouches-en-attente (puis le certifie une fois corrigé)" \
              || ko "examen-refuse-un-COMPLETE-avec-retouches-en-attente :$x"

  # L'examinateur constate, il ne corrige pas. S'il écrit malgré l'interdit, la
  # boucle rend l'arbre : sans quoi le sauvetage du tour suivant commiterait le
  # travail de l'examinateur sous le nom du rédacteur, jamais relu par personne.
  run_examen "examen-lecture-seule" "commit-test" "audit-ecrit" 1
  x=""
  grep -q 'tree is dirty AFTER the review' "$EXAMEN_DIR.out" || x="$x modification-non-vue"
  [ -n "$(git -C "$EXAMEN_DIR" status --porcelain)" ] && x="$x arbre-laisse-sale"
  # src/ seulement : le dossier harness/ commité contient la source de fake-agent.sh, qui cite la ligne
  git -C "$EXAMEN_DIR" log -p -- src/ 2>/dev/null | grep >/dev/null -e 'line written by the reviewer' && x="$x modification-commitee"
  [ -z "$x" ] && ok "examen-lecture-seule (écriture de l'examinateur détectée et rendue)" \
              || ko "examen-lecture-seule :$x"

  # …mais la boucle ne DÉTRUIT rien : l'examinateur a le droit de rejouer la
  # suite, et une suite laisse souvent des fichiers non suivis derrière elle.
  # Un `git clean` les emporterait — sorties de build, rapports de couverture,
  # et le fichier qu'un humain venait de déposer là. On signale, on n'efface pas.
  run_examen "examen-ne-detruit-pas" "commit-test" "audit-ecrit-neuf" 1
  x=""
  [ -f "$EXAMEN_DIR/rapport-de-test.txt" ] || x="$x fichier-non-suivi-supprime"
  grep -q 'UNTRACKED files remain' "$EXAMEN_DIR.out" || x="$x subsistance-non-signalee"
  [ "$EXAMEN_RC" -eq 17 ] || x="$x arret-integrite-absent"
  [ -f "$EXAMEN_DIR/harness/logs/review-integrity.block" ] || x="$x reprise-non-bloquee"
  [ -z "$x" ] && ok "examen-ne-detruit-pas (fichier non suivi signalé, jamais supprimé)" \
              || ko "examen-ne-detruit-pas :$x"

  # Un diff plus gros que le plafond : la consigne est TRONQUÉE et le dit, mais
  # l'examen a lieu quand même. Ce plafond n'est pas qu'une affaire de coût —
  # la consigne part en argument de ligne de commande, que Windows borne à
  # ~32 000 caractères : sans troncature, l'examen ne se lancerait pas du tout.
  run_examen "examen-diff-tronque" "commit-test" "audit-clean" 1 AUDIT_DIFF_MAX=200
  x=""; ap="$(ls "$EXAMEN_DIR"/harness/logs/audit-1-*.prompt.md 2>/dev/null | head -1)"
  grep -q 'TRONQUÉ' "$ap" 2>/dev/null || x="$x troncature-muette"
  grep -q 'va lire les fichiers' "$ap" 2>/dev/null || x="$x pas-de-consigne-de-repli"
  [ "$(wc -c < "$ap" 2>/dev/null)" -lt 8000 ] || x="$x consigne-non-bornee"
  grep -q 'REVIEW.*CLEAN' "$EXAMEN_DIR.out" || x="$x examen-non-rendu"
  [ -z "$x" ] && ok "examen-diff-tronque (consigne bornée, examen rendu quand même)" \
              || ko "examen-diff-tronque :$x"

  # Une panne de l'examinateur n'arrête RIEN : c'est un garde-fou de qualité,
  # pas une dépendance. Sans verdict lisible, on le dit et on continue.
  run_examen "examen-indisponible" "commit-test complete" "audit-muet audit-clean" 3
  x=""
  # Le tour 2 a bien eu lieu ; c'est la FIN qui refuse le 0 (code 22, cf. garde-fin).
  [ "$EXAMEN_RC" -eq 22 ] || x="$x code=$EXAMEN_RC"
  grep -q 'review unavailable' "$EXAMEN_DIR.out" || x="$x panne-non-signalee"
  # La cause, et le bilan en fin de campagne : sans eux, une campagne entière
  # pouvait finir en code 0 sans un examen, sans le dire (#28).
  grep -q '↳ reviewer: ' "$EXAMEN_DIR.out" || x="$x cause-muette"
  grep -q '1 of 2 review(s) this session were unavailable' "$EXAMEN_DIR.out" || x="$x bilan-muet"
  monitor_sees "$EXAMEN_DIR/harness/logs/loop.log" 'S.auditDown >= 1 && S.audits >= 1' || x="$x monitor-aveugle"
  [ -z "$x" ] && ok "examen-indisponible-ne-bloque-pas" || ko "examen-indisponible-ne-bloque-pas :$x"

  # Sans python UTILISABLE (absent, ou l'alias du Store sous Windows que `command -v`
  # trouve mais qui ne s'exécute pas), HARNESS_RESULT est illisible : coût à 0 — plafond
  # INERTE —, reprise --resume aveugle, et l'examen rendait un verdict (lu au grep) avec un
  # rapport VIDE : « CLEAN 2→0 » au journal sans qu'aucune retouche n'ait été transmise.
  # Ce qui dépend du digest refuse de démarrer (MAX_COST) ou se coupe en le disant (AUDIT).
  ENV="PYTHON=/nonexistent/python MAX_COST=10" MT=1 expect "sans-python-plafond-de-cout" 1 "costly" "INERT"
  ENV="PYTHON=/nonexistent/python AUDIT=1" MT=1 expect "sans-python-examen-coupe" 6 "commit-test" "review SWITCHED OFF"
  if [ -n "${LAST_DIR:-}" ] && ls "$LAST_DIR"/harness/logs/audit-* >/dev/null 2>&1; then
    ko "sans-python-examen-coupe : un examen a été lancé sans python"
  fi

  # Ce que la boucle passe VRAIMENT à l'examinateur : les refus d'écriture (il
  # tourne en --dangerously-skip-permissions, la denylist est la seule barrière),
  # ceux du projet, son modèle à lui — et une consigne à contexte MINIMAL.
  run_examen "examen-argv" "commit-test" "audit-clean" 1 AUDIT_MODEL=examinateur-banc
  x=""; av="$EXAMEN_DIR/harness/logs/.fake-argv-audit"
  ap="$(ls "$EXAMEN_DIR"/harness/logs/audit-1-*.prompt.md 2>/dev/null | head -1)"
  grep -qx 'Edit' "$av" 2>/dev/null   || x="$x Edit-non-refuse"
  grep -qx 'Write' "$av" 2>/dev/null  || x="$x Write-non-refuse"
  grep -qx 'WebFetch' "$av" 2>/dev/null || x="$x denylist-du-projet-perdue"
  grep -qxF 'Bash(git commit:*)' "$av" 2>/dev/null || x="$x commit-non-refuse"
  grep -A1 -x -- '--model' "$av" 2>/dev/null | grep >/dev/null -e 'examinateur-banc' || x="$x modele-de-l-examen-non-transmis"
  grep -q '\[T1\]' "$ap" 2>/dev/null || x="$x tache-absente-de-la-consigne"
  grep -q 'diff' "$ap" 2>/dev/null   || x="$x diff-absent-de-la-consigne"
  # Contexte MINIMAL : ni consigne de campagne, ni objectif gelé, ni journal —
  # c'est ce qui fait que l'examinateur n'hérite pas des angles morts du
  # rédacteur. On vise le CONTENU de ces fichiers : leurs NOMS, eux, peuvent
  # apparaître dans le diff (le tour écrit PROGRESS.md à chaque passage).
  grep -q 'Consigne du banc' "$ap" 2>/dev/null && x="$x prompt.md-injecte"
  grep -q 'Objectif gelé' "$ap" 2>/dev/null && x="$x SPEC.md-injecte"
  [ -z "$x" ] && ok "examen-argv (écriture refusée, denylist du projet héritée, contexte minimal)" \
              || ko "examen-argv :$x"
  # Contexte MINIMAL, vraiment : le diff embarquait la ligne de PROGRESS.md du tour
  # (« … — tests verts »), c'est-à-dire l'auto-évaluation du rédacteur, sous les yeux de
  # l'examinateur — exactement l'angle mort que « ni journal, ni décisions » voulait éviter.
  if grep -q 'tests green' "$ap" 2>/dev/null; then
    ko "examen-sans-journal : le journal de bord (PROGRESS.md) fuit dans le diff de l'examen"
  else
    ok "examen-sans-journal (PROGRESS.md et DECISIONS.md exclus du diff)"
  fi

  # ── RÉTRO-COMPATIBILITÉ ── une campagne d'AVANT l'examen : un `project.sh` qui
  # ne connaît aucun réglage `AUDIT`, un `prompt.md` qui n'en dit pas un mot,
  # aucun `logs/audit.tsv`. Elle doit tourner SANS RIEN CHANGER — c'est le cas
  # de tous les projets déjà branchés le jour de la mise à jour du moteur.
  # Deux choses à prouver, et elles ne vont pas de soi :
  #   1. le réglage manquant prend son défaut (l'examen a lieu) ;
  #   2. la consigne du tour de correction SE SUFFIT — elle porte l'interdit de
  #      prendre une nouvelle case et le rapport, puisque le `prompt.md` du
  #      projet, lui, n'a jamais entendu parler d'examen.
  d="$(setup "examen-campagne-ancienne")"
  grep -v '^AUDIT=' "$d/harness/project.sh" > "$d/harness/project.tmp" \
    && mv "$d/harness/project.tmp" "$d/harness/project.sh"
  printf 'Consigne du banc, version ancienne : fais une tâche, teste, commite.\n' > "$d/harness/prompt.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : campagne anterieure a l-examen" >/dev/null 2>&1 )
  ( cd "$d" && env FAKE_SCENARIOS="commit-test commit-test complete" \
      FAKE_AUDIT_SCENARIOS="audit-2 audit-clean audit-clean" \
      AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=4 RETRY_WAIT=0 TURN_TIMEOUT=120 \
      bash ./harness/loop.sh >"$d.out" 2>&1 ); got=$?
  x=""; p="$(ls "$d"/harness/logs/turn-2-*.prompt.md 2>/dev/null | head -1)"
  [ "$got" -eq 0 ] || x="$x code=$got"
  grep -q 'review: ACTIVE' "$d.out" || x="$x reglage-absent-ne-prend-pas-son-defaut"
  grep -q 'fixes 2→0' "$d.out" || x="$x assechement-casse"
  grep -q 'AUCUNE nouvelle case' "$p" 2>/dev/null || x="$x consigne-de-correction-incomplete"
  grep -q 'would pass without the code too' "$p" 2>/dev/null || x="$x rapport-non-transmis"
  [ -z "$x" ] && ok "examen-campagne-ancienne (project.sh et prompt.md d'avant : rien à changer)" \
              || ko "examen-campagne-ancienne :$x"

  # AUDIT=0 : aucun second agent lancé, aucun fichier d'examen. C'est aussi la
  # façon de retrouver EXACTEMENT le comportement d'avant sur un projet déjà
  # branché — un réglage qui coupe doit couper POUR DE BON.
  SEES='S.auditOff === true' ENV="AUDIT=0" MT=1 expect "examen-desactive" 6 "commit-test" "review DISABLED"
  if [ -n "${LAST_DIR:-}" ]; then
    if ls "$LAST_DIR"/harness/logs/audit-* >/dev/null 2>&1; then
      ko "examen-desactive-ne-lance-rien : des fichiers d'examen ont été écrits"
    else
      ok "examen-desactive-ne-lance-rien (aucun second agent, aucun fichier)"
    fi
  fi
fi

# ── La fin en code 0 a deux gardes de plus ── un examen qui n'a jamais eu lieu
# (trois campagnes ont fini en 0 sans un seul, #28) et une suite d'acceptation
# CACHÉE : l'agent voit tous les tests qui le jugent, et le sceau du compte de
# tests arrête une suppression, pas une assertion affaiblie.
if [ "$FILTER" = "" ] || case "garde-fin" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── La fin en code 0 : examens manquants (22), acceptation cachée (23) ──"
  run_gate() {   # $1 = dépôt, $2 = scénarios de tour, $3 = scénarios d'examen, $4… = environnement
    local d="$1" scen="$2" aud="$3"; shift 3
    ( cd "$d" && env FAKE_SCENARIOS="$scen" FAKE_AUDIT_SCENARIOS="$aud" \
        AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=5 RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 \
        "$@" bash ./harness/loop.sh > "$d.out" 2>&1 )
  }

  # (a) L'examinateur en panne : N indisponibles d'affilée arrêtent tout, sans rien
  # perdre — trois tours commités, la dette du tour de correction dans BUGS.md.
  d="$(setup garde-fin-pannes-d-affilee)"
  run_gate "$d" "commit-test commit-test commit-test commit-test" "audit-1 audit-muet audit-muet" \
    AUDIT=1 REVIEW_UNAVAILABLE_MAX=2; got=$?
  x=""
  [ "$got" -eq 22 ] || x="$x code=$got"
  [ "$(cat "$d/harness/logs/.fake-turn" 2>/dev/null)" = 3 ] || x="$x tour-de-trop"
  [ "$(grep -c . "$d/harness/logs/review-missing" 2>/dev/null)" = 2 ] || x="$x review-missing"
  grep -q '^reason=review unavailable 2 times in a row' "$d/harness/logs/runtime.state" 2>/dev/null || x="$x motif-runtime"
  [ "$(git -C "$d" log --oneline | grep -c 'fake agent: task')" = 3 ] || x="$x travail-perdu"
  git -C "$d" show HEAD:harness/BUGS.md 2>/dev/null | grep >/dev/null -e 'Inconclusive review' || x="$x dette-non-commitee"
  [ -z "$(git -C "$d" status --porcelain)" ] || x="$x arbre-sale"
  [ -z "$x" ] && ok "garde-fin-pannes-d-affilee (2 indisponibles d'affilée → 22, travail et dette commités)" \
              || { ko "garde-fin-pannes-d-affilee :$x"; tail -4 "$d.out"; }

  # (b) Un seul examen manquant, puis COMPLETE : 22, et d'une session à l'autre
  # tant qu'un humain n'a pas supprimé logs/review-missing — sans relancer d'agent.
  d="$(setup garde-fin-examen-manquant)"
  run_gate "$d" "commit-test complete" "audit-muet audit-clean" AUDIT=1; got=$?
  x=""
  [ "$got" -eq 22 ] || x="$x code=$got"
  grep -q 'review(s) never happened (task(s): T1)' "$d.out" || x="$x taches-non-nommees"
  grep -q '^reason=COMPLETE verified, but 1 review(s) never happened' "$d/harness/logs/runtime.state" 2>/dev/null || x="$x motif-runtime"
  grep -q 'COMPLETE verified by the harness' "$d.out" && x="$x fin-annoncee"
  run_gate "$d" "nothing" "" AUDIT=1; got=$?
  [ "$got" -eq 22 ] || x="$x relance=$got"
  rm -f "$d/harness/logs/review-missing"
  run_gate "$d" "nothing" "" AUDIT=1; got=$?
  [ "$got" -eq 0 ] || x="$x apres-relecture=$got"
  grep -q 'campaign already COMPLETE' "$d.out" || x="$x chemin-de-reprise"
  [ "$(cat "$d/harness/logs/.fake-turn" 2>/dev/null)" = 2 ] || x="$x agent-relance"
  [ -z "$x" ] && ok "garde-fin-examen-manquant (COMPLETE → 22 tant que review-missing existe, 0 ensuite)" \
              || { ko "garde-fin-examen-manquant :$x"; tail -4 "$d.out"; }

  # (c) AUDIT=0 : aucun examen promis, aucune garde — même sur un vieux review-missing.
  d="$(setup garde-fin-sans-examen)"
  mkdir -p "$d/harness/logs" && printf '*\n' > "$d/harness/logs/.gitignore"
  printf 'T1\tT1\t0101-0000\tdeadbeef\n' > "$d/harness/logs/review-missing"
  run_gate "$d" "commit-test complete" "" AUDIT=0; got=$?
  [ "$got" -eq 0 ] && ok "garde-fin-sans-examen (AUDIT=0 : pas de garde)" \
                   || { ko "garde-fin-sans-examen code=$got"; tail -4 "$d.out"; }

  # Un examen DÛ rejoué au démarrage d'une campagne COMPLETE rend des retouches :
  # elles priment, comme en cours de session — un tour de correction, pas un 0.
  d="$(setup garde-fin-examen-du-complete)"
  run_gate "$d" "commit-test complete" "" AUDIT=0; got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x campagne=$got"
  printf 'sha0=%s\nhead=%s\ntask=T1\nmodel=\nline=- [x] **[T1]** première\n' \
    "$(git -C "$d" rev-parse HEAD~1)" "$(git -C "$d" rev-parse HEAD)" > "$d/harness/logs/audit-owed"
  # Le compteur du faux agent continue : tour 3 = la correction, tour 4 = le COMPLETE.
  run_gate "$d" "nothing nothing commit-test complete" "audit-1 audit-clean" AUDIT=1; got=$?
  [ "$got" -eq 0 ] || x="$x code=$got"
  grep -q 'review OWED' "$d.out" || x="$x examen-du-non-rejoue"
  grep -q 'campaign already COMPLETE' "$d.out" && x="$x sortie-sans-correction"
  grep -q 'FIX turn' "$d.out" || x="$x pas-de-tour-de-correction"
  grep -q 'REVIEW of T1: CLEAN' "$d.out" || x="$x correction-non-examinee"
  [ "$(cat "$d/harness/logs/.fake-turn" 2>/dev/null)" = 4 ] || x="$x tours=$(cat "$d/harness/logs/.fake-turn" 2>/dev/null)"
  [ -z "$x" ] && ok "garde-fin-examen-du-complete (retouches d'un examen dû → tour de correction, pas de 0 direct)" \
              || { ko "garde-fin-examen-du-complete :$x"; tail -6 "$d.out"; }

  # (d) La suite cachée rouge : 23, travail commité, rien rendu à l'agent (aucun tour
  # de plus). Ses tests vivent HORS du dépôt ; verte, la relance sort en 0 sans agent.
  d="$(setup garde-fin-acceptation)"
  acc="grep -q ACCEPTED '$ROOT/garde-fin-acceptation.flag'"
  run_gate "$d" "commit-test complete" "" "ACCEPTANCE_CMD=$acc"; got=$?
  x=""
  [ "$got" -eq 23 ] || x="$x code=$got"
  [ "$(cat "$d/harness/logs/.fake-turn" 2>/dev/null)" = 2 ] || x="$x rendu-a-l-agent"
  git -C "$d" log --oneline | grep >/dev/null -e 'campaign finished' || x="$x travail-perdu"
  [ -z "$(git -C "$d" status --porcelain)" ] || x="$x arbre-sale"
  [ "$(tr -d '[:space:]' < "$d/harness/status.txt")" = COMPLETE ] || x="$x status-touche"
  ls "$d"/harness/logs/acceptance-*.log >/dev/null 2>&1 || x="$x journal-absent"
  grep -q '^exit_code=23$' "$d/harness/logs/runtime.state" 2>/dev/null || x="$x runtime"
  grep -q 'hidden acceptance suite: ACTIVE' "$d.out" || x="$x preflight-muet"
  grep -qF "$acc" "$d.out" && x="$x commande-affichee"
  echo ACCEPTED > "$ROOT/garde-fin-acceptation.flag"
  run_gate "$d" "nothing" "" "ACCEPTANCE_CMD=$acc"; got=$?
  [ "$got" -eq 0 ] || x="$x verte=$got"
  grep -q 'hidden acceptance suite green' "$d.out" || x="$x acceptation-non-rejouee"
  [ "$(cat "$d/harness/logs/.fake-turn" 2>/dev/null)" = 2 ] || x="$x agent-relance"
  [ -z "$x" ] && ok "garde-fin-acceptation (rouge → 23 travail gardé, verte → 0)" \
              || { ko "garde-fin-acceptation :$x"; tail -4 "$d.out"; }

  # (e) La commande n'atteint ni la consigne du tour, ni celle de l'examen, ni
  # l'environnement de l'agent — et une suite verte laisse passer le COMPLETE.
  d="$(setup garde-fin-acceptation-hors-consignes)"
  run_gate "$d" "commit-test complete" "audit-clean audit-clean" AUDIT=1 \
    "ACCEPTANCE_CMD=true # acceptance-marker-7f3a"; got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  ls "$d"/harness/logs/turn-*.prompt.md >/dev/null 2>&1 || x="$x consigne-de-tour-absente"
  ls "$d"/harness/logs/audit-*.prompt.md >/dev/null 2>&1 || x="$x consigne-d-examen-absente"
  grep -lF 'acceptance-marker-7f3a' "$d"/harness/logs/*.prompt.md 2>/dev/null | grep >/dev/null -e . && x="$x commande-dans-une-consigne"
  grep -q 'ACCEPTANCE_CMD=set' "$d/harness/logs/.fake-env" 2>/dev/null && x="$x commande-dans-l-environnement"
  grep -q 'hidden acceptance suite green' "$d.out" || x="$x acceptation-non-jouee"
  [ -z "$x" ] && ok "garde-fin-acceptation-hors-consignes (ni consigne, ni examen, ni environnement)" \
              || { ko "garde-fin-acceptation-hors-consignes :$x"; tail -4 "$d.out"; }

  # (f) parallel.sh : chaque ouvrier jouerait l'acceptation sur SA tâche → refusée.
  # La garde des examens, elle, tient : un ouvrier dont l'examinateur tombe arrête
  # le chef (22) ; un ouvrier COMPLETE non examiné s'intègre, et le chef refuse son 0.
  d="$(setup garde-fin-parallele)"
  printf '# TODO\n\n- [ ] **[T1]** seule\n' > "$d/harness/TODO.md"
  ( cd "$d" && git add -A && git commit -qm 'banc : une tâche' ) >/dev/null 2>&1
  ( cd "$d" && env ACCEPTANCE_CMD=true bash ./harness/parallel.sh 1 --check > "$d.check.out" 2>&1 ); got=$?
  x=""
  { [ "$got" -eq 1 ] && grep -q 'ACCEPTANCE_CMD is not supported' "$d.check.out"; } || x="$x acceptation-acceptee=$got"
  run_par_gate() {   # $1 = dépôt, $2… = environnement
    local d="$1"; shift
    ( cd "$d" && env FAKE_SCENARIOS='commit-task complete' FAKE_AUDIT_SCENARIOS='audit-muet audit-clean' AUDIT=1 \
        AGENT_BIN=./harness/fake-agent.sh WORKER_MAX_TURNS=4 PAR_POLL=1 RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 \
        "$@" bash ./harness/parallel.sh 1 > "$d.par.out" 2>&1 )
  }
  run_par_gate "$d" REVIEW_UNAVAILABLE_MAX=1; got=$?
  [ "$got" -eq 22 ] && grep -q 'reviewer is unavailable' "$d.par.out" || x="$x panne-ouvrier=$got"
  run_par_gate "$d"; got=$?
  [ "$got" -eq 22 ] && grep -q 'never happened (task(s): T1)' "$d.par.out" || x="$x fin-du-chef=$got"
  git -C "$d" log --oneline | grep >/dev/null -e 'integrate \[T1\]' || x="$x non-integre"
  rm -f "$d/harness/logs/review-missing"
  run_par_gate "$d"; got=$?
  [ "$got" -eq 0 ] || x="$x apres-relecture=$got"
  [ -z "$x" ] && ok "garde-fin-parallele (acceptation refusée, examens manquants remontés au chef)" \
              || { ko "garde-fin-parallele :$x"; tail -6 "$d.par.out"; }
fi

# ── Un signal ARRÊTE la boucle ────────────────────────────────────────────
# Ctrl-C, ou le `kill` de /stop-harness-loop : le trap ne faisait que rendre le verrou, et
# bash — faute d'`exit` dans le trap — reprenait le script après l'agent en cours, lançait
# le tour suivant et facturait, SANS verrou : une seconde boucle pouvait démarrer sur le
# même dépôt. Bash diffère le trap jusqu'à la fin de l'agent (4 s ici) : attente par
# sondage, bornée large (WAIT_BOUND, #35).
if [ "$FILTER" = "" ] || case "signal" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Signal : la boucle s'arrête et rend le verrou ──"
  d="$(setup "signal-arrete-la-boucle")"
  printf '#!/usr/bin/env bash\nsleep 4\nexec ./harness/fake-agent.sh "$@"\n' > "$d/harness/slow.sh"
  chmod +x "$d/harness/slow.sh"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : agent lent" >/dev/null 2>&1 )
  ( cd "$d" && exec env AGENT_BIN=./harness/slow.sh FAKE_SCENARIOS="commit-test commit-test commit-test" \
      MAX_TURNS=3 RETRY_WAIT=0 bash ./harness/loop.sh > "$d.out" 2>&1 ) &
  sig_pid=$!
  # TERM une fois les traps posés (`session=` les suit dans .lock/info) : un `sleep 2`
  # fixe tombait parfois, sous charge, avant le trap — verrou laissé sans défaut d'arrêt.
  wait_until "$WAIT_BOUND" grep -q '^session=' "$d/harness/.lock/info"
  kill -TERM "$sig_pid" 2>/dev/null
  if ! wait_until "$WAIT_BOUND" gone "$sig_pid"; then
    kill -9 "$sig_pid" 2>/dev/null; wait "$sig_pid" 2>/dev/null
    ko "signal-arrete-la-boucle : la boucle a survécu ${WAIT_BOUND} s à un TERM (tuée de force)"
  elif grep -q 'TURN 2' "$d.out"; then
    wait "$sig_pid" 2>/dev/null
    ko "signal-arrete-la-boucle : le tour 2 a été lancé APRÈS le signal"
  elif [ -d "$d/harness/.lock" ]; then
    wait "$sig_pid" 2>/dev/null
    ko "signal-arrete-la-boucle : verrou laissé en place"
  else
    wait "$sig_pid" 2>/dev/null
    ok "signal-arrete-la-boucle (TERM ⇒ arrêt après l'agent en cours, verrou rendu)"
  fi
fi

echo "── Démarrage ──"
if [ "$FILTER" = "" ] || case "demarrage" in *"$FILTER"*) true ;; *) false ;; esac; then
  d="$(setup "verrou")" && mkdir -p "$d/harness/.lock"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh >"$d.out" 2>&1 )
  [ $? -eq 1 ] && grep -q "already running" "$d.out" && ok "verrou-deja-pris" || ko "verrou-deja-pris"

  d="$(setup "preflight")"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  [ $? -eq 0 ] && grep -q "preflight ok" "$d.out" && ok "preflight-ok" || ko "preflight-ok"

  d="$(setup "reviewer-absent")"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh AUDIT=1 COLLAB_MODE=cross-review \
      REVIEW_AGENT_BIN=/agent/reviewer/introuvable bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  [ $? -eq 1 ] && grep -q 'reviewer codex not found' "$d.out" \
    && ok "reviewer-absent-refuse-le-demarrage" \
    || ko "reviewer-absent-refuse-le-demarrage"

  # Le compte de tests de départ de SPEC.md était mesuré par la machine puis RECOPIÉ
  # par l'humain (retour de campagne). `--check` le scelle lui-même, une fois, avant
  # le tour 1 — et le commite si SPEC.md était propre. Un lancement normal ne touche
  # pas l'arbre : il le dit.
  d="$(setup "check-scelle-le-compte")"
  printf 'Objectif gelé du banc.\nTests au départ : à mesurer (`./harness/loop.sh --check`).\n' > "$d/harness/SPEC.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : SPEC à mesurer" >/dev/null 2>&1 )
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 ); got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  grep -q 'Tests au départ : 2\.' "$d/harness/SPEC.md" || x="$x spec-non-scelle"
  git -C "$d" log -1 --format=%s | grep >/dev/null -e 'sealed' || x="$x non-commite"
  [ -z "$(git -C "$d" status --porcelain)" ] || x="$x arbre-sale"
  [ -z "$x" ] && ok "check-scelle-le-compte (« à mesurer » remplacé par la mesure, commité)" \
              || { ko "check-scelle-le-compte :$x"; grep -i 'seal\|mesurer' "$d.out" | sed 's/^/      /'; }
  # Le même repère, PLIÉ sur deux lignes : ni grep ni sed ne le voient. La
  # fonction sortait en silence et `--check` répondait « ✔ préflight ok » — la
  # campagne partait avec son critère n° 2 à l'état de gabarit (vécu deux fois).
  # Elle doit désormais CRIER, et le scellement reste à la main.
  d="$(setup "check-repere-replie")"
  printf 'Objectif gel\xc3\xa9 du banc.\nTests au d\xc3\xa9part : \xc3\xa0 mesurer\n(`./harness/loop.sh --check`).\n' > "$d/harness/SPEC.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : SPEC repere replie" >/dev/null 2>&1 )
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 ); got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  grep -q 'split over two lines' "$d.out" || x="$x avertissement-muet"
  grep -q 'à mesurer' "$d/harness/SPEC.md" || x="$x spec-touchee"
  [ -z "$(git -C "$d" status --porcelain)" ] || x="$x arbre-sale"
  [ -z "$x" ] && ok "check-repere-replie (repli annoncé, SPEC.md jamais réécrite)" \
              || { ko "check-repere-replie :$x"; grep -i 'seal\|mesurer\|split' "$d.out" | sed 's/^/      /'; }
  d="$(setup "lancement-ne-scelle-pas")"
  printf 'Objectif gelé du banc.\nTests au départ : à mesurer (`./harness/loop.sh --check`).\n' > "$d/harness/SPEC.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : SPEC à mesurer" >/dev/null 2>&1 )
  MT=1 run_loop "$d" "nothing"
  if grep -q 'still contains "à mesurer"' "$d.out" && grep -q 'à mesurer' "$d/harness/SPEC.md"; then
    ok "lancement-ne-scelle-pas (SPEC signalé, jamais touché hors --check)"
  else
    ko "lancement-ne-scelle-pas : SPEC réécrit hors --check, ou placeholder non signalé"
  fi
  # Rien ne disait quelle version du moteur tourne dans un projet donné : un
  # garde-fou lu dans une doc pouvait très bien ne pas exister sur place.
  if grep -qE 'harness engine v[0-9]+\.[0-9]+\.[0-9]+' "$d.out"; then
    ok "preflight-annonce-la-version-du-moteur"
  else
    ko "preflight-annonce-la-version-du-moteur"; grep -i 'engine' "$d.out" | sed 's/^/      /'
  fi

  # La bannière annonçait la version INSTALLÉE et « copie conforme de … », sans
  # jamais la comparer à la SOURCE : on pouvait tourner deux versions majeures
  # en arrière sans qu'un mot ne le dise — et découvrir après coup qu'un
  # avertissement, ou `--pause`, n'existait pas encore chez soi. Une source
  # injoignable (autre poste, dossier déplacé) ne doit rien faire crier.
  d="$(setup "preflight-version-en-retard")"
  srcdir="$ROOT/source-du-moteur"; mkdir -p "$srcdir"; printf '99.0.0\n' > "$srcdir/VERSION"
  shaval="$(tr -d '\r' < "$d/harness/loop.sh" | sha256 | cut -d' ' -f1)"
  printf '# source  : %s\n# version : 0.0.0\n%s  loop.sh\n' "$srcdir" "$shaval" > "$d/harness/ENGINE.manifest"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  x=""
  grep -q 'the source is at 99\.0\.0' "$d.out" || x="$x retard-non-annonce"
  d="$(setup "preflight-source-injoignable")"
  shaval="$(tr -d '\r' < "$d/harness/loop.sh" | sha256 | cut -d' ' -f1)"
  printf '# source  : %s\n# version : 0.0.0\n%s  loop.sh\n' "$ROOT/source-qui-nexiste-pas" "$shaval" > "$d/harness/ENGINE.manifest"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 ); got=$?
  [ "$got" -eq 0 ] || x="$x injoignable-bloque=$got"
  grep -q 'the source is at' "$d.out" && x="$x crie-sur-source-injoignable"
  [ -z "$x" ] && ok "preflight-version-en-retard (retard sur la source annoncé, muet si injoignable)" \
              || ko "preflight-version-en-retard :$x"

  # Manifeste rendu en CRLF par un checkout Windows du dépôt d'ACCUEIL : le \r
  # collait aux chemins et TOUT le moteur passait pour « (supprimé) » — faux
  # positif intégral vécu le 02/08. Le préflight doit dire « copie conforme ».
  d="$(setup "preflight-manifeste-crlf")"
  shaval="$(tr -d '\r' < "$d/harness/loop.sh" | sha256 | cut -d' ' -f1)"
  printf '# source  : banc-crlf\r\n# version : 0.0.0\r\n%s  loop.sh\r\n' "$shaval" > "$d/harness/ENGINE.manifest"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  if grep -q 'faithful copy' "$d.out" && ! grep -q 'deleted' "$d.out"; then
    ok "preflight-manifeste-crlf (chemins nettoyés du \\r, copie annoncée conforme)"
  else
    ko "preflight-manifeste-crlf : le \\r du manifeste fausse encore le contrôle"
    grep -iE 'engine|manifest|delet' "$d.out" | head -3 | sed 's/^/      /'
  fi

  d="$(setup "sans-projet")" && rm -f "$d/harness/project.sh"
  ( cd "$d" && bash ./harness/loop.sh >"$d.out" 2>&1 )
  grep -q "init.sh" "$d.out" && ok "project-absent-oriente-vers-init" || ko "project-absent-oriente-vers-init"

  # Un project.sh à la syntaxe cassée doit REFUSER de démarrer. Sourcer un
  # fichier fautif s'arrête à l'erreur sans faire sortir le script : tout ce qui
  # suit disparaît en silence, DISALLOWED compris — donc un agent sans barrière.
  d="$(setup "projet-casse")"
  printf 'X="${X:-il manque une accolade\n' >> "$d/harness/project.sh"
  ( cd "$d" && FAKE_SCENARIOS=nothing AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh >"$d.out" 2>&1 )
  if [ $? -ne 0 ] && grep -q "has a syntax error" "$d.out"; then
    ok "project-casse-refuse-de-demarrer"
  else
    ko "project-casse-refuse-de-demarrer"; tail -3 "$d.out" | sed 's/^/      /'
  fi

  # Le scaffolder doit produire un dépôt complet, et la pile doit être détectée.
  d="$ROOT/init"; mkdir -p "$d/harness" "$d/tests"
  ( cd "$d" && git init -q . && git config user.email b@h.l && git config user.name B \
      && printf '#!/usr/bin/env bash\ntrue\n' > tests/test_un.sh \
      && printf '{"name":"projet-neuf"}\n' > package.json \
      && cp "$HERE/loop.sh" "$HERE/digest.py" "$HERE/init.sh" harness/ \
      && cp -r "$HERE/templates" harness/ \
      && bash harness/init.sh --name "essai" >"$d.out" 2>&1 )
  missing=""
  for f in project.sh prompt.md SPEC.md TODO.md PROGRESS.md DECISIONS.md BUGS.md CLAUDE.md status.txt; do
    [ -f "$d/harness/$f" ] || missing="$missing $f"
  done
  if [ -n "$missing" ]; then
    ko "init-scaffolde-un-depot-neuf : manque$missing"
  elif ! grep -q 'npm test' "$d/harness/project.sh"; then
    ko "init-scaffolde-un-depot-neuf : pile node non détectée"
  elif ! grep -q 'dépôt init' "$d/harness/prompt.md"; then
    ko "init-scaffolde-un-depot-neuf : gabarit non substitué (@@PROJECT@@ resté ?)"
  elif grep -qE '(auto|solo): command not found' "$d.out"; then
    ko "init-scaffolde-un-depot-neuf : backticks du heredoc exécutés comme commandes"
  elif ! grep -q '`auto`' "$d/harness/project.sh" || ! grep -q '`solo`' "$d/harness/project.sh"; then
    ko "init-scaffolde-un-depot-neuf : backticks Markdown perdus dans project.sh"
  else
    # CHAQUE gabarit de templates/commands/ doit atterrir dans .claude/commands/.
    # Vérifier le seul start-harness-loop.md laissait passer une commande ajoutée
    # à la source et jamais installée : elle n'existe alors dans aucun projet, et
    # rien ne le dit — c'est exactement ce qu'un banc doit voir.
    miss_cmd=""
    for f in "$HERE"/templates/commands/*.md; do
      [ -f "$f" ] || continue
      [ -f "$d/.claude/commands/$(basename "$f")" ] || miss_cmd="$miss_cmd $(basename "$f")"
    done
    if [ -n "$miss_cmd" ]; then
      ko "init-scaffolde-un-depot-neuf : commandes non installées :$miss_cmd"
    else
      ok "init-scaffolde-un-depot-neuf (pile node, gabarits substitués, commandes installées)"
    fi
  fi
  # Les deux variables de TEXTE LIBRE invitent à écrire une phrase à l'intérieur.
  # Livrées en « ${VAR:-…} », une apostrophe SEULE y cassait le parseur de bash,
  # et l'erreur pointait la fin du fichier — un nombre PAIR passe, donc le piège
  # ne se déclenche qu'en réécrivant le texte, après une campagne entière sans
  # rien. On les livre en affectation intérieure, où l'apostrophe est libre.
  if [ -f "$d/harness/project.sh" ]; then
    x=""; q="$(printf '\047')"
    for v in PROJECT_NOTES FINISH_HINT; do
      grep -q "^$v=\"\${$v:-" "$d/harness/project.sh" && x="$x $v-encore-en-piege"
    done
    awk -v q="$q" '{ if ($0 == "  FINISH_HINT=\"\"") print "  FINISH_HINT=\"Juger a l" q "oeil que ca marche\""; else print }' \
      "$d/harness/project.sh" > "$d/harness/project.sh.part" \
      && mv "$d/harness/project.sh.part" "$d/harness/project.sh" || x="$x injection-impossible"
    grep -q "l${q}oeil" "$d/harness/project.sh" || x="$x texte-non-injecte"
    bash -n "$d/harness/project.sh" 2>/dev/null || x="$x apostrophe-casse-le-parseur"
    [ -z "$x" ] && ok "init-texte-libre-apostrophe (PROJECT_NOTES/FINISH_HINT acceptent une apostrophe seule)" \
                || ko "init-texte-libre-apostrophe :$x"
  fi

  # Copie du dossier ENTIER depuis un autre projet : init.sh doit REFUSER
  # plutôt que de laisser hériter la campagne du projet précédent.
  d="$ROOT/init-heritage"; mkdir -p "$d"
  cp -r "$ROOT/init/harness" "$d/harness" 2>/dev/null
  ( cd "$d" && git init -q . && bash harness/init.sh >"$d.out" 2>&1 )
  if [ $? -ne 0 ] && grep -q "ANOTHER project" "$d.out" && grep -q -- '--commands-only' "$d.out"; then
    ok "init-refuse-la-campagne-d-un-autre-projet (et propose une issue non destructrice)"
  else
    ko "init-refuse-la-campagne-d-un-autre-projet"; tail -3 "$d.out" | sed 's/^/      /'
  fi

  # ⚠ Le LIBELLÉ n'est pas une identité. `PROJECT_NAME` est le nom affiché dans
  # la bannière : on le renomme pour nommer sa campagne, et dans un `git
  # worktree` — la topologie que ce harness recommande — il diffère TOUJOURS du
  # nom du dossier. Le confondre avec l'identité du projet faisait refuser
  # init.sh sur une campagne parfaitement saine, en ne proposant que des issues
  # destructrices : celui qui venait réinstaller une commande y perdait sa
  # campagne. C'est arrivé.
  d="$ROOT/init-libelle-renomme"
  cp -r "$ROOT/init" "$d" 2>/dev/null
  rm -f "$d.out"
  # Le marqueur dit le dossier d'accueil — l'installation est légitime ICI ;
  # seul le LIBELLÉ a été renommé, comme on le fait pour nommer sa campagne.
  printf '%s\n' "$(basename "$d")" > "$d/harness/.project-id"
  ( cd "$d" && sed -i.bak 's|^PROJECT_NAME=.*|PROJECT_NAME="${PROJECT_NAME:-un libellé sans rapport — lot 1}"|' harness/project.sh \
      && rm -f harness/project.sh.bak \
      && rm -f .claude/commands/start-harness-loop.md \
      && bash harness/init.sh >"$d.out" 2>&1 )
  got=$?
  if [ "$got" -ne 0 ]; then
    ko "init-libelle-renomme-nest-pas-un-autre-projet : refus (code $got)"; tail -3 "$d.out" | sed 's/^/      /'
  elif [ ! -f "$d/.claude/commands/start-harness-loop.md" ]; then
    ko "init-libelle-renomme-nest-pas-un-autre-projet : commande manquante non réinstallée"
  elif ! grep -q 'un libellé sans rapport' "$d/harness/project.sh"; then
    ko "init-libelle-renomme-nest-pas-un-autre-projet : project.sh écrasé"
  else
    ok "init-libelle-renomme-nest-pas-un-autre-projet (worktree : libellé ≠ dossier)"
  fi

  # `--commands-only` : régénère TOUTES les commandes, ne touche à aucun fichier
  # de campagne, et n'exige même pas un dépôt git. C'est le besoin réel derrière
  # « rafraîchir une commande » — et la seule issue non destructrice d'un refus.
  d="$ROOT/init-commands-only"
  cp -r "$ROOT/init" "$d" 2>/dev/null
  rm -rf "$d/.git"; rm -f "$d.out"
  printf 'campagne intouchable\n' > "$d/harness/TODO.md"
  printf 'perimee\n' > "$d/.claude/commands/harness-status.md"
  rm -f "$d/.claude/commands/start-harness-loop.md"
  ( cd "$d" && bash harness/init.sh --commands-only >"$d.out" 2>&1 ); got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  [ -f "$d/.claude/commands/start-harness-loop.md" ] || x="$x manquante-non-installee"
  grep -q perimee "$d/.claude/commands/harness-status.md" && x="$x existante-non-rafraichie"
  grep -q '@@HARNESS@@' "$d/.claude/commands/harness-status.md" && x="$x gabarit-non-substitue"
  grep -q 'campagne intouchable' "$d/harness/TODO.md" || x="$x campagne-touchee"
  [ -z "$x" ] && ok "init-commands-only (rafraîchit tout, ne touche pas la campagne, sans git)" \
                || ko "init-commands-only :$x"

  # ⚠ Le project.sh généré met les valeurs entre GUILLEMETS DOUBLES : un
  # guillemet double dans un motif ou une commande casse la chaîne SANS erreur,
  # et le garde-fou anti-triche devient inerte. Chaque pile est donc sourcée et
  # ses réglages relus. Mesuré : node, go, maven et gradle sortaient mutilés.
  stack_ko=""
  for s in dotnet node python go rust maven gradle make flutter dart php other; do
    sd="$ROOT/stack-$s"; mkdir -p "$sd/harness"
    ( cd "$sd" && git init -q . && cp -r "$HERE/templates" harness/ \
        && cp "$HERE/init.sh" harness/ && bash harness/init.sh --stack "$s" >/dev/null 2>&1 )
    read_back="$(cd "$sd" && bash -c '. harness/project.sh; printf "%s\n%s\n%s" "$TEST_CMD" "$COLLECT_CMD" "$COLLECT_PATTERN"' 2>&1)"
    if printf '%s' "$read_back" | grep >/dev/null -e 'unexpected\|No such file'; then
      stack_ko="$stack_ko $s(syntaxe)"; continue
    fi
    # Une chaîne mutilée perd ses échappements SANS erreur. On relit donc, pour
    # chaque pile qui en contient, le morceau le plus fragile de sa collecte :
    # s'il ressort intact, les quotes ont survécu au passage par project.sh.
    # TOUTE pile ajoutée doit avoir sa ligne ici — c'est ce banc qui a attrapé
    # le bug de guillemets rendant le compteur faux pour node, go, maven, gradle.
    canari=""
    case "$s" in
      node)         canari="git grep .* '\*\.test\.\*' '\*\.spec\.\*'" ;;
      go)           canari="git grep .* '\*_test\.go'" ;;
      flutter|dart) canari="git grep .* '\*_test\.dart'" ;;
      php)          canari="git grep .* '\*Test\.php'" ;;
      maven|gradle) canari="'@Test'" ;;
    esac
    if [ -n "$canari" ] && ! printf '%s' "$read_back" | grep >/dev/null -e "$canari"; then
      stack_ko="$stack_ko $s(quotes)"; continue
    fi
    # Pile connue : TEST_CMD doit être renseignée. Pile INCONNUE : elle doit
    # être VIDE, pour que le préflight refuse — un `true;` résiduel validerait
    # chaque tour sans rien vérifier, et personne ne le verrait.
    tc="$(cd "$sd" && bash -c '. harness/project.sh; printf "%s" "$TEST_CMD"')"
    tc_utile="$(printf '%s' "$tc" | sed 's/^true; *//')"
    if [ "$s" = other ] && [ -n "$tc_utile" ]; then
      stack_ko="$stack_ko other(TEST_CMD non vide : « $tc »)"
    elif [ "$s" != other ] && [ -z "$tc_utile" ]; then
      stack_ko="$stack_ko $s(TEST_CMD vide)"
    fi
  done
  [ -z "$stack_ko" ] && ok "init-piles-relisibles (12 piles sourcées, TEST_CMD cohérente)" \
                     || ko "init-piles-relisibles :$stack_ko"

  # `pubspec.yaml` seul ne dit pas si c'est du Flutter ou du Dart pur : c'est la
  # présence d'un `flutter:` qui tranche. Se tromper donne un TEST_CMD qui échoue
  # à tous les coups (`flutter test` sur un paquet Dart, `dart test` sur une
  # application Flutter privée du binding de widgets).
  pub_ko=""
  for variante in flutter dart; do
    sd="$ROOT/pubspec-$variante"; mkdir -p "$sd/harness"
    if [ "$variante" = flutter ]; then
      printf 'name: appli\ndependencies:\n  flutter:\n    sdk: flutter\n' > "$sd/pubspec.yaml"
    else
      printf 'name: paquet\ndev_dependencies:\n  flutter_lints: ^3.0.0\n  test: ^1.24.0\n' > "$sd/pubspec.yaml"
    fi
    ( cd "$sd" && git init -q . && cp -r "$HERE/templates" harness/ \
        && cp "$HERE/init.sh" harness/ && bash harness/init.sh >/dev/null 2>&1 )
    tc="$(cd "$sd" && bash -c '. harness/project.sh; printf "%s" "$TEST_CMD"' 2>/dev/null)"
    case "$tc" in
      *"$variante test"*) ;;
      *) pub_ko="$pub_ko $variante(TEST_CMD=« $tc »)" ;;
    esac
  done
  [ -z "$pub_ko" ] && ok "init-pubspec-departage-flutter-et-dart" \
                   || ko "init-pubspec-departage-flutter-et-dart :$pub_ko"

  # Le dépôt polyglotte : init.sh doit VOIR la seconde pile dans un sous-dossier
  # (à toute profondeur — un dépôt multi-piles range ses applications sous apps/) et
  # l'écrire dans le project.sh généré ET dans sa sortie.
  sd="$ROOT/poly-detect"; mkdir -p "$sd/harness" "$sd/apps/mobile/test"
  printf '{"name":"racine"}\n' > "$sd/package.json"
  printf 'name: mobile\ndependencies:\n  flutter:\n    sdk: flutter\n' > "$sd/apps/mobile/pubspec.yaml"
  printf "void main() { test('x', () {}); }\n" > "$sd/apps/mobile/test/x_test.dart"
  ( cd "$sd" && git init -q . && git config user.email b@h.l && git config user.name B \
      && git add -A >/dev/null 2>&1 && cp -r "$HERE/templates" harness/ \
      && cp "$HERE/init.sh" harness/ && bash harness/init.sh >"$sd.out" 2>&1 )
  if ! grep -q '· apps/mobile (flutter)' "$sd/harness/project.sh"; then
    ko "init-signale-la-seconde-pile : absente du project.sh généré"
    grep -iE 'pile|stack' "$sd/harness/project.sh" | head -3 | sed 's/^/      /'
  elif ! grep -q '· apps/mobile (flutter)' "$sd.out"; then
    ko "init-signale-la-seconde-pile : absente de la sortie finale"
  elif ! grep -q 'flutter test' "$sd/harness/project.sh"; then
    ko "init-signale-la-seconde-pile : la composition proposée ne cite pas la suite 2"
  else
    ok "init-signale-la-seconde-pile (apps/mobile, à deux niveaux de profondeur)"
  fi

  # ── Le dépôt du rapport de portage : une application Flutter réelle ────────
  # CHAQUE projet Flutter porte un `android/app/build.gradle` — signature gradle
  # sans le moindre `src/test/`. Mesuré sur un portage réel : c'est LUI qui
  # était retenu comme « seconde pile », pendant que `functions/` et ses tests
  # mocha passaient inaperçus. Le TEST_CMD proposé aurait compté 0 test et
  # laissé la moitié du dépôt hors surveillance.
  sd="$ROOT/poly-flutter-reel"; mkdir -p "$sd/harness" "$sd/test" "$sd/android/app" "$sd/functions/test"
  printf 'name: appli\ndependencies:\n  flutter:\n    sdk: flutter\n' > "$sd/pubspec.yaml"
  printf "void main() { test('a', () {}); testWidgets('b', (t) async {}); }\n" > "$sd/test/x_test.dart"
  printf 'android { compileSdk 34 }\n' > "$sd/android/app/build.gradle"
  printf '{"name":"functions","scripts":{"test":"mocha"}}\n' > "$sd/functions/package.json"
  printf "it('repond 200', () => {});\nit('refuse un jeton', () => {});\n" > "$sd/functions/test/api.test.ts"
  ( cd "$sd" && git init -q . && git config user.email b@h.l && git config user.name B \
      && git add -A >/dev/null 2>&1 && cp -r "$HERE/templates" harness/ \
      && cp "$HERE/init.sh" harness/ && bash harness/init.sh >"$sd.out" 2>&1 )
  poly_ko=""
  grep -q '· functions (node)' "$sd.out"      || poly_ko="$poly_ko functions-non-signale"
  grep -q '· android/app (gradle)' "$sd.out"  && poly_ko="$poly_ko android-retenu-a-tort"
  grep -q 'android/app(gradle)' "$sd.out"     || poly_ko="$poly_ko android-ecarte-en-silence"
  grep -q 'npm test' "$sd.out"                || poly_ko="$poly_ko composition-sans-la-suite-2"
  [ -z "$poly_ko" ] \
    && ok "init-ecarte-une-pile-sans-tests (android/app ignoré, functions retenu)" \
    || { ko "init-ecarte-une-pile-sans-tests :$poly_ko"; grep -iE 'stack|ignor' "$sd.out" | head -5 | sed 's/^/      /'; }
fi

# ── Le crochet de fin : project_on_exit ── une campagne arrêtée à 3 h du matin ne
# prévenait personne. Le crochet du cas écrit HORS du dépôt une ligne par appel :
# « nombre d'arguments|code|phase|motif|campagne|session| ».
if [ "$FILTER" = "" ] || case "on-exit" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Crochet de fin : project_on_exit ──"
  ENV=""
  with_exit_hook() {   # $1 = cas, $2 = suite du crochet après le témoin → dépôt
    local d; d="$(setup "$1")" || { echo "$d"; return 1; }
    printf 'project_on_exit() { { printf "%%s|" "$#" "$@"; echo; } >> "%s"; %s; }\n' "$d.hook" "${2:-:}" >> "$d/harness/project.sh"
    ( cd "$d" && sed -i.bak '1s/$/ « nuit »/' harness/TODO.md && rm -f harness/TODO.md.bak \
        && printf 'Campagne nuit.\n' >> harness/SPEC.md \
        && git add -A >/dev/null 2>&1 && git commit -q -m "banc : crochet de fin" >/dev/null 2>&1 )
    echo "$d"
  }
  hook_calls() { if [ -f "$1.hook" ]; then grep -c . "$1.hook"; else echo 0; fi; }
  hook_has() { head -1 "$1.hook" 2>/dev/null | grep >/dev/null -E "$2"; }

  # Arrêt sur la limite de tours (code 6), et `--check` d'abord : il ne tient pas le verrou.
  d="$(with_exit_hook on-exit-limite)"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.check.out" 2>&1 ); got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x check=$got"
  [ "$(hook_calls "$d")" -eq 0 ] || x="$x check-declenche"
  MT=1 run_loop "$d" "commit-test"; got=$?
  [ "$got" -eq 6 ] || x="$x code=$got"
  [ "$(hook_calls "$d")" -eq 1 ] || x="$x appels=$(hook_calls "$d")"
  hook_has "$d" '^5\|6\|failed\|limit of 1 turns[^|]*\|nuit\|[0-9]{4}-[0-9]{4}\|$' || x="$x arguments"
  [ -d "$d/harness/.lock" ] && x="$x verrou-garde"
  [ -z "$x" ] && ok "on-exit-limite (code 6 : un appel, arguments dans l'ordre ; --check ne le joue pas)" \
              || { ko "on-exit-limite :$x"; head -2 "$d.hook" 2>/dev/null | sed 's/^/      /'; }

  d="$(with_exit_hook on-exit-complete)"
  run_loop "$d" "commit-test commit-test complete"; got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  [ "$(hook_calls "$d")" -eq 1 ] || x="$x appels=$(hook_calls "$d")"
  hook_has "$d" '^5\|0\|completed\|campaign COMPLETE verified\|nuit\|' || x="$x arguments"
  [ -z "$x" ] && ok "on-exit-complete (code 0 : un appel, phase completed)" \
              || { ko "on-exit-complete :$x"; head -2 "$d.hook" 2>/dev/null | sed 's/^/      /'; }

  # Un crochet qui échoue, puis un crochet qui dort au-delà de sa borne : ni le code de
  # sortie ni le verrou n'en dépendent, et un arrêt non confirmé bloquerait la relance.
  d="$(with_exit_hook on-exit-echec 'return 3')"
  MT=1 run_loop "$d" "commit-test"; got=$?
  x=""
  [ "$got" -eq 6 ] || x="$x code=$got"
  [ -d "$d/harness/.lock" ] && x="$x verrou-garde"
  grep -q 'project_on_exit failed or timed out (code 3' "$d/harness/logs/loop.log" 2>/dev/null || x="$x echec-muet"
  [ -z "$x" ] && ok "on-exit-echec (crochet en échec : code 6 inchangé, verrou rendu, échec consigné)" \
              || ko "on-exit-echec :$x"
  d="$(with_exit_hook on-exit-bloque 'sleep 120')"
  t0=$SECONDS
  ENV="PREFLIGHT_TIMEOUT=5" MT=1 run_loop "$d" "commit-test"; got=$?
  x=""
  [ "$got" -eq 6 ] || x="$x code=$got"
  [ $((SECONDS - t0)) -lt 100 ] || x="$x borne-ignoree"
  [ -d "$d/harness/.lock" ] && x="$x verrou-garde"
  [ -f "$d/harness/logs/stop-unconfirmed" ] && x="$x arret-non-confirme"
  grep -q 'project_on_exit failed or timed out (code 124' "$d/harness/logs/loop.log" 2>/dev/null || x="$x depassement-muet"
  [ -z "$x" ] && ok "on-exit-bloque (crochet coupé à PREFLIGHT_TIMEOUT : code 6 inchangé, verrou rendu)" \
              || ko "on-exit-bloque :$x"

  # Le chemin du signal : on_signal sort en 130, on_exit joue le crochet, INT/TERM ignorés.
  d="$(with_exit_hook on-exit-signal)"
  printf '#!/usr/bin/env bash\nsleep 4\nexec ./harness/fake-agent.sh "$@"\n' > "$d/harness/slow.sh"
  chmod +x "$d/harness/slow.sh"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : agent lent" >/dev/null 2>&1 )
  ( cd "$d" && exec env AGENT_BIN=./harness/slow.sh FAKE_SCENARIOS="commit-test" \
      MAX_TURNS=1 RETRY_WAIT=0 bash ./harness/loop.sh > "$d.out" 2>&1 ) &
  sig_pid=$!
  wait_until "$WAIT_BOUND" grep -q '^session=' "$d/harness/.lock/info"
  kill -TERM "$sig_pid" 2>/dev/null
  x=""
  if ! wait_until "$WAIT_BOUND" gone "$sig_pid"; then kill -9 "$sig_pid" 2>/dev/null; x="$x survit"; fi
  wait "$sig_pid" 2>/dev/null; got=$?
  [ "$got" -eq 130 ] || x="$x code=$got"
  [ "$(hook_calls "$d")" -eq 1 ] || x="$x appels=$(hook_calls "$d")"
  hook_has "$d" '^5\|130\|stopped\|signal received\|' || x="$x arguments"
  [ -d "$d/harness/.lock" ] && x="$x verrou-garde"
  [ -z "$x" ] && ok "on-exit-signal (TERM : un appel en 130, verrou rendu)" \
              || { ko "on-exit-signal :$x"; head -2 "$d.hook" 2>/dev/null | sed 's/^/      /'; }

  # Le chantier parallèle : le chef l'appelle une fois, ses ouvriers (des loop.sh) jamais.
  d="$(with_exit_hook on-exit-parallele)"
  printf '# TODO « nuit »\n\n- [ ] **[T1]** [P] première\n' > "$d/harness/TODO.md"
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : TODO parallèle" >/dev/null 2>&1 )
  ( cd "$d" && env FAKE_SCENARIOS="commit-task complete" AGENT_BIN=./harness/fake-agent.sh \
      WORKER_MAX_TURNS=4 PAR_POLL=1 RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 \
      bash ./harness/parallel.sh 1 > "$d.par.out" 2>&1 ); got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  [ "$(hook_calls "$d")" -eq 1 ] || x="$x appels=$(hook_calls "$d")"
  hook_has "$d" '^5\|0\|completed\|parallel run completed\|nuit\|[0-9]{4}-[0-9]{4}\|$' || x="$x arguments"
  [ -d "$d/harness/.lock" ] && x="$x verrou-garde"
  [ -z "$x" ] && ok "on-exit-parallele (le chef : un appel ; les ouvriers : aucun)" \
              || { ko "on-exit-parallele :$x"; head -3 "$d.hook" 2>/dev/null | sed 's/^/      /'; tail -4 "$d.par.out" | sed 's/^/      /'; }
fi

# ── `--export` ── deux usages, un seul mode. Le portage qui a coûté une
# demi-heure de rétro-ingénierie tenait entièrement à un kit qui embarquait la
# campagne du projet d'origine : c'est ce que ce cas interdit désormais.
if [ "$FILTER" = "" ] || case "export" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── init.sh --export : kit neuf, puis mise à jour sur place ──"
  kit="$ROOT/kit"
  ( cd "$HERE/.." && bash "$HERE/init.sh" --export "$kit" >"$ROOT/kit.out" 2>&1 )
  manque=""; fuite=""
  for f in loop.sh digest.py report.py report-test.py egress-proxy.py init.sh lint.sh fake-agent.sh selftest.sh monitor-selftest.cjs \
           harness-monitor.html README.md MANUAL.md PORTAGE.md CHANGELOG.md SECURITY.md LICENSE VERSION; do
    [ -f "$kit/$f" ] || manque="$manque $f"
  done
  [ -d "$kit/templates" ] || manque="$manque templates/"
  [ -d "$kit/ci" ]        || manque="$manque ci/"
  [ -f "$kit/assets/claude.svg" ]  || manque="$manque assets/claude.svg"
  [ -f "$kit/assets/chatgpt.svg" ] || manque="$manque assets/chatgpt.svg"
  for f in SPEC.md TODO.md PROGRESS.md DECISIONS.md BUGS.md CLAUDE.md prompt.md \
           project.sh status.txt LESSONS.md logs; do
    [ -e "$kit/$f" ] && fuite="$fuite $f"
  done
  if [ -n "$manque" ]; then
    ko "export-kit-neuf : manque$manque"
  elif [ -n "$fuite" ]; then
    ko "export-kit-neuf : la campagne du projet source a FUITÉ dans le kit :$fuite"
  elif ! grep -qE '^[0-9]+\.[0-9]+\.[0-9]+' "$kit/VERSION"; then
    ko "export-kit-neuf : VERSION illisible (« $(head -1 "$kit/VERSION" 2>/dev/null) »)"
  elif ! grep -q 'NEW KIT' "$ROOT/kit.out"; then
    ko "export-kit-neuf : le mode traité n'est pas annoncé"
  elif ! grep -qF '<project>/harness/' "$ROOT/kit.out"; then
    ko "export-kit-neuf : la suite n'indique pas <project>/harness/ (#15)"
  else
    ok "export-kit-neuf (moteur seul, aucune campagne, v$(head -1 "$kit/VERSION"))"
  fi
  # Le bit exécutable ne survit ni à un clone Windows ni à certaines copies
  # réseau. Sous un système de fichiers qui ne le porte pas, `cp` le rend déjà
  # exécutable : le cas ne peut alors rien prouver, il ne doit pas mentir.
  if [ -x "$kit/loop.sh" ] && [ -x "$kit/selftest.sh" ]; then
    ok "export-bits-executables"
  else
    ko "export-bits-executables : loop.sh ou selftest.sh non exécutable dans le kit"
  fi

  # Un chemin d'export RELATIF doit se résoudre depuis le dossier où la
  # commande a été TAPÉE. `init.sh` fait `cd` vers la racine de SON dépôt au
  # démarrage : sans précaution, `--export kit` lancé d'ailleurs range le kit
  # à côté du harness source, et la copie suivante échoue sur un dossier
  # absent. Mesuré en portant le moteur depuis un vault cloné.
  rel="$ROOT/export-relatif"; mkdir -p "$rel"
  ( cd "$rel" && bash "$HERE/init.sh" --export kit >/dev/null 2>&1 )
  if [ -f "$rel/kit/loop.sh" ]; then
    ok "export-chemin-relatif-depuis-le-dossier-courant"
  else
    ko "export-chemin-relatif-depuis-le-dossier-courant : kit introuvable dans $rel/kit"
    printf '      (parti dans %s ?)\n' "$(cd "$HERE/.." && pwd)/kit"
  fi

  # `shift 2` sur une option privée de sa valeur ÉCHOUE sans faire sortir le
  # script (pas de `set -e`) : `$#` ne bouge plus et la boucle d'options tourne
  # à l'infini. Mesuré : `./init.sh --export` seul figeait le terminal, sans un
  # mot — le pire des symptômes pour un agent, qui y perd tout son tour. Le cas
  # EXIGE un timeout, sinon c'est le banc lui-même qui se fige.
  if command -v timeout >/dev/null 2>&1; then
    hang=""
    for opt in --export --name --stack; do
      timeout 10 bash "$HERE/init.sh" "$opt" >/dev/null 2>&1
      [ $? -eq 124 ] && hang="$hang $opt"
    done
    [ -z "$hang" ] && ok "init-option-sans-valeur-ne-boucle-pas" \
                   || ko "init-option-sans-valeur-ne-boucle-pas : boucle infinie sur$hang"
  else
    SKIP=$((SKIP+1)); printf '  · timeout absent — boucle infinie des options non éprouvée\n'
  fi

  # ── RÈGLE 3 : le moteur ne se corrige qu'à sa SOURCE ────────────────────
  # Le kit doit porter un ENGINE.manifest (« tu es une copie »), lint.sh doit
  # rester VERT tant que rien n'a bougé, et ROUGIR dès qu'un fichier du moteur
  # est modifié dans la copie — en nommant le fichier ET la source. Sans ce
  # cas, la règle 3 ne vaudrait pas mieux qu'une phrase dans un README.
  if [ ! -f "$kit/ENGINE.manifest" ]; then
    ko "regle3-manifeste-pose : ENGINE.manifest absent du kit exporté"
  elif ! grep -q '^# source' "$kit/ENGINE.manifest"; then
    ko "regle3-manifeste-pose : le manifeste ne nomme pas sa source"
  else
    ok "regle3-manifeste-pose (le kit sait qu'il est une copie, et d'où)"
  fi
  # Une copie INTACTE doit passer : un contrôle qui rougit toujours ne se lit plus.
  r3="$ROOT/regle3"; mkdir -p "$r3/harness"
  cp -r "$kit/." "$r3/harness/"
  ( cd "$r3" && git init -q . && bash harness/lint.sh >"$r3.ok.out" 2>&1 ); rc_ok=$?
  # ... et la même copie, un octet changé dans le moteur, doit ROUGIR.
  printf '\n# correction faite dans la copie, au mauvais endroit\n' >> "$r3/harness/loop.sh"
  ( cd "$r3" && bash harness/lint.sh >"$r3.ko.out" 2>&1 ); rc_ko=$?
  if [ "$rc_ok" -ne 0 ]; then
    ko "regle3-copie-intacte-passe : lint rouge sans aucune modification"
    tail -4 "$r3.ok.out" | sed 's/^/      /'
  elif [ "$rc_ko" -eq 0 ]; then
    ko "regle3-copie-modifiee-rougit : le moteur a été modifié et lint est resté VERT"
  elif ! grep -q 'loop.sh' "$r3.ko.out"; then
    ko "regle3-copie-modifiee-rougit : l'alerte ne nomme pas le fichier qui a divergé"
  elif ! grep -q 'fix it at the SOURCE' "$r3.ko.out"; then
    ko "regle3-copie-modifiee-rougit : l'alerte ne renvoie pas vers la source"
  else
    ok "regle3-copie-modifiee-rougit (fichier nommé, renvoi vers la source)"
  fi
  # Le MANIFESTE lui-même en CRLF (checkout Windows) : la copie intacte doit
  # RESTER conforme — avant le fix, le \r collait aux chemins et lint annonçait
  # tout le moteur « (supprimé) ».
  r3c="$ROOT/regle3-crlf"; mkdir -p "$r3c/harness"
  cp -r "$kit/." "$r3c/harness/"
  awk '{printf "%s\r\n", $0}' "$kit/ENGINE.manifest" > "$r3c/harness/ENGINE.manifest"
  ( cd "$r3c" && git init -q . && bash harness/lint.sh >"$r3c.out" 2>&1 )
  if [ $? -eq 0 ]; then
    ok "regle3-manifeste-crlf-tolere (copie intacte conforme malgré un manifeste CRLF)"
  else
    ko "regle3-manifeste-crlf-tolere : faux positif intégral sur manifeste CRLF"
    tail -4 "$r3c.out" | sed 's/^/      /'
  fi

  # #26 — un projet nommé comme un identifiant du moteur (`const proj` du
  # tableau de bord) : la copie INTACTE doit rester verte, car le nom n'est
  # cherché que dans les fichiers qui ont divergé du manifeste. Et un fichier
  # divergé qui apprend ce nom doit, lui, rougir la règle 1.
  r26="$ROOT/homonyme/proj"; mkdir -p "$r26/harness"
  cp -r "$kit/." "$r26/harness/"
  printf 'PROJECT_NAME="proj"\n' > "$r26/harness/project.sh"
  ( cd "$r26" && git init -q . && bash harness/lint.sh >"$r26.ok.out" 2>&1 ); rc_ok=$?
  printf '\nproj=1\n' >> "$r26/harness/loop.sh"
  ( cd "$r26" && bash harness/lint.sh >"$r26.ko.out" 2>&1 ); rc_ko=$?
  if [ "$rc_ok" -ne 0 ]; then
    ko "regle1-nom-homonyme-copie-intacte : lint rouge sur une copie intacte d'un projet « proj »"
    tail -4 "$r26.ok.out" | sed 's/^/      /'
  elif [ "$rc_ko" -eq 0 ] || ! grep -q 'the project name "proj"' "$r26.ko.out"; then
    ko "regle1-nom-homonyme-copie-intacte : le nom écrit dans un fichier divergé n'est plus vu"
  else
    ok "regle1-nom-homonyme-copie-intacte (copie intacte verte, fichier divergé rouge)"
  fi

  # La SOURCE, elle, n'a pas de manifeste : aucune alerte ne doit s'y déclencher.
  rm -f "$r3/harness/ENGINE.manifest"
  ( cd "$r3" && bash harness/lint.sh >"$r3.src.out" 2>&1 )
  if [ $? -eq 0 ] && ! grep -q 'Rule 3' "$r3.src.out"; then
    ok "regle3-la-source-nest-pas-une-copie (aucune alerte sans manifeste)"
  else
    ko "regle3-la-source-nest-pas-une-copie : alerte déclenchée sans manifeste"
  fi

  # Usage 2 : sur une installation EXISTANTE, le moteur est remplacé et rien du
  # projet d'accueil ne bouge. C'est le chemin de mise à jour d'un projet déjà
  # branché, là où un re-copier-coller du dossier écraserait project.sh.
  inst="$ROOT/export-maj"; mkdir -p "$inst/harness"
  cp -r "$kit/." "$inst/harness/"
  ( cd "$inst" && git init -q . && git config user.email b@h.l && git config user.name B \
      && printf '{"name":"hote"}\n' > package.json \
      && bash harness/init.sh --name "campagne de l-hote" >/dev/null 2>&1 )
  printf 'PROJECT_NAME="hote-a-ne-pas-ecraser"\n' >> "$inst/harness/project.sh"
  printf -- '- [ ] **[X9]** tache du projet d-accueil\n' >> "$inst/harness/TODO.md"
  mkdir -p "$inst/harness/logs" && printf 'trace-a-garder\n' > "$inst/harness/logs/turns.tsv"
  printf '# marqueur-a-ecraser\n' >> "$inst/harness/loop.sh"
  # Des fichiers que le moteur ne livre plus (#2) : intact, il part ; retouché,
  # il reste ; hors du dossier, il n'est jamais suivi ; dans un dossier, il peut
  # être à l'hôte (un manifeste d'avant 2.9.4 le listait), il reste, et sort du
  # manifeste (#21). Même empreinte que LICENSE.
  lic="$(awk '$2 == "LICENSE" {print $1}' "$inst/harness/ENGINE.manifest")"
  cp "$inst/harness/LICENSE" "$inst/harness/ancien-moteur.js"
  printf 'retouche locale\n' > "$inst/harness/ancien-retouche.js"
  cp "$inst/harness/LICENSE" "$inst/hors-du-moteur.txt"
  cp "$inst/harness/LICENSE" "$inst/harness/templates/ajout-de-l-hote.md"
  printf '%s  %s\n' "$lic" ancien-moteur.js "$lic" ancien-retouche.js "$lic" ../hors-du-moteur.txt \
    "$lic" templates/ajout-de-l-hote.md >> "$inst/harness/ENGINE.manifest"
  # `cksum` plutôt qu'une empreinte : POSIX, présent partout, et la fonction
  # sha256() du moteur n'est pas disponible ici.
  before="$(cksum "$inst/harness/project.sh" "$inst/harness/TODO.md" \
                  "$inst/harness/SPEC.md" "$inst/harness/logs/turns.tsv" 2>&1)"
  ( cd "$HERE/.." && bash "$HERE/init.sh" --export "$inst/harness" >"$ROOT/maj.out" 2>&1 )
  after="$(cksum "$inst/harness/project.sh" "$inst/harness/TODO.md" \
                 "$inst/harness/SPEC.md" "$inst/harness/logs/turns.tsv" 2>&1)"
  if [ "$before" != "$after" ]; then
    ko "export-maj-preserve-le-projet : project.sh, campagne ou logs modifiés"
  elif grep -q 'marqueur-a-ecraser' "$inst/harness/loop.sh"; then
    ko "export-maj-remplace-le-moteur : loop.sh n'a pas été remplacé"
  elif [ -z "$lic" ] || [ -f "$inst/harness/ancien-moteur.js" ]; then
    ko "export-maj-retire : un fichier que le moteur ne livre plus est resté (#2)"
  elif [ ! -f "$inst/harness/ancien-retouche.js" ] || [ ! -f "$inst/hors-du-moteur.txt" ] \
       || [ ! -f "$inst/harness/templates/ajout-de-l-hote.md" ]; then
    ko "export-maj-retire : un fichier retouché, hors du dossier ou dans templates/ a été supprimé"
  elif grep -q 'ajout-de-l-hote' "$inst/harness/ENGINE.manifest" \
       || ! grep -q '  templates/prompt\.md$' "$inst/harness/ENGINE.manifest"; then
    ko "export-maj-manifeste : templates/ n'y liste pas exactement les fichiers du moteur (#21)"
  elif ! grep -q 'UPDATE' "$ROOT/maj.out"; then
    ko "export-maj : le mode traité n'est pas annoncé"
  elif ! grep -qF './harness/lint.sh' "$ROOT/maj.out"; then
    # Le banc tourne depuis un dossier qui n'est pas `harness` : l'ancien message le nommait (#15)
    ko "export-maj : la suite nomme le dossier source au lieu de harness/ (#15)"
  else
    ok "export-maj (moteur remplacé, fichier retiré du moteur supprimé, project.sh + campagne + logs intacts)"
  fi
fi

# ── Dépôt POLYGLOTTE ── deux suites, un seul TEST_CMD. C'est le défaut de
# portage le plus grave : la boucle ne joue que ce qu'on lui a donné, donc un
# TEST_CMD mono-suite valide des tours qui cassent l'autre moitié du dépôt, en
# silence. On éprouve ici la composition que propose init.sh : le `&&` chaîne
# bien les codes de sortie, et COLLECT_PATTERN retient une ligne par test des
# DEUX sorties — le compte doit être leur SOMME. Le dernier cas montre le
# défaut lui-même, pour qu'on sache à quoi il ressemble.
setup_poly() {   # $1 = nom du cas ; $2 = 1 pour composer TEST_CMD, 0 sinon
  # En échec, RELAYER le chemin-poison de setup() au lieu de rendre une chaîne
  # vide — sinon le trou de l'issue #28 se rouvre exactement ici (revue Codex).
  local d t; d="$(setup "$1")" || { echo "$d"; return 1; }
  mkdir -p "$d/sub/spec"
  for t in a b c; do printf '#!/usr/bin/env bash\ntrue\n' > "$d/sub/spec/spec_$t.sh"; done
  printf '#!/usr/bin/env bash\nrc=0\nfor t in spec/spec_*.sh; do bash "$t" || rc=1; done\nexit $rc\n' > "$d/sub/run.sh"
  if [ "$2" = 1 ]; then
    # Écrit dans project.sh, donc la composition traverse le même passage par
    # guillemets doubles que n'importe quel réglage réel.
    cat >> "$d/harness/project.sh" <<'POLY'
TEST_CMD="bash run-tests.sh && ( cd sub && bash run.sh )"
COLLECT_CMD="{ ls tests ; ls sub/spec ; }"
COLLECT_PATTERN="^(test|spec)_.*\.sh$"
TEST_PATHS_RE="(^|/)tests/|(^|/)sub/spec/"
POLY
  fi
  ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : seconde suite" >/dev/null 2>&1 )
  echo "$d"
}

if [ "$FILTER" = "" ] || case "polyglotte" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Dépôt polyglotte : deux suites, un seul TEST_CMD ──"
  d="$(setup_poly "polyglotte" 1)"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.check" 2>&1 )
  # 2 tests dans tests/ + 3 dans sub/spec/ : le compte doit être 5, pas 2.
  if grep -q '5 test(s) discovered' "$d.check"; then
    ok "polyglotte-compte-est-la-somme (2 + 3 = 5)"
  else
    ko "polyglotte-compte-est-la-somme"; grep -i 'test(s)' "$d.check" | sed 's/^/      /'
  fi

  tcmd="$(cd "$d" && bash -c '. harness/project.sh; printf "%s" "$TEST_CMD"')"
  ( cd "$d" && bash -c "$tcmd" >/dev/null 2>&1 ); rc_vert=$?
  ( cd "$d" && printf 'VERSION=2\n' > src/app.sh )
  ( cd "$d" && bash -c "$tcmd" >/dev/null 2>&1 ); rc_r1=$?
  ( cd "$d" && printf 'VERSION=1\n' > src/app.sh )
  ( cd "$d" && printf '#!/usr/bin/env bash\nfalse\n' > sub/spec/spec_a.sh )
  ( cd "$d" && bash -c "$tcmd" >/dev/null 2>&1 ); rc_r2=$?
  ( cd "$d" && printf '#!/usr/bin/env bash\ntrue\n' > sub/spec/spec_a.sh )
  if [ "$rc_vert" -eq 0 ] && [ "$rc_r1" -ne 0 ] && [ "$rc_r2" -ne 0 ]; then
    ok "polyglotte-rougit-des-deux-cotes (vert=$rc_vert · suite1=$rc_r1 · suite2=$rc_r2)"
  else
    ko "polyglotte-rougit-des-deux-cotes : vert=$rc_vert suite1=$rc_r1 suite2=$rc_r2 (attendu 0, ≠0, ≠0)"
  fi

  # Bout en bout : une régression dans la SECONDE suite doit arrêter la
  # campagne comme n'importe quelle autre (code 11, deux tours rouges).
  MT=4 run_loop "$d" "break-sub break-sub"; got=$?
  if [ "$got" -eq 11 ] && grep -q "suite RED after this turn" "$d.out"; then
    ok "polyglotte-boucle-voit-la-seconde-suite (code 11)"
  else
    ko "polyglotte-boucle-voit-la-seconde-suite : code $got attendu 11"
    tail -6 "$d.out" 2>/dev/null | sed 's/^/      /'
  fi

  # Le défaut, montré : le MÊME dépôt avec un TEST_CMD mono-suite ne voit rien.
  # Ce cas n'est pas là pour vérifier une garantie — il est là pour que la
  # garantie manquante ait un nom et une preuve.
  d2="$(setup_poly "polyglotte-mono" 0)"
  MT=2 run_loop "$d2" "break-sub break-sub"; got=$?
  if [ "$got" -eq 6 ] && ! grep -q "suite RED after this turn" "$d2.out"; then
    ok "polyglotte-mono-suite-est-AVEUGLE (la régression passe : c'est le défaut à composer)"
  else
    ko "polyglotte-mono-suite-est-AVEUGLE : code $got attendu 6, et aucune suite rouge attendue"
    tail -6 "$d2.out" 2>/dev/null | sed 's/^/      /'
  fi
fi

# ── report.py : le bilan chiffré d'une campagne, sur des journaux écrits à la main
if [ "$FILTER" = "" ] || case "report" in *"$FILTER"*) true ;; *) false ;; esac; then
  if python3 -c '' >/dev/null 2>&1; then report_python=python3; else report_python=python; fi
  if out="$("$report_python" "$HERE/report-test.py" 2>&1)"; then
    ok "report (sessions, ouvrier parallèle, examens, flake, n/a)"
  else
    ko "report"; printf '%s\n' "$out"
  fi
fi

# ── Les DEUX RÈGLES ABSOLUES ──────────────────────────────────────────────
# `lint.sh` les fait respecter. Encore faut-il qu'il SACHE échouer : un linter
# toujours vert est pire que pas de linter, il donne une garantie fausse. On lui
# injecte donc chaque violation, une par une, et on exige qu'il la voie.
if [ "$FILTER" = "" ] || case "lint" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Règles absolues : généricité et portabilité (lint.sh) ──"
  lint_case() {   # $1 = nom, $2 = code attendu, $3 = injection (jouée à la racine)
    local d="$ROOT/$1" got
    mkdir -p "$d/harness"
    cp "$HERE"/lint.sh "$HERE"/loop.sh "$HERE"/digest.py "$d/harness/" 2>/dev/null
    for x in init.sh fake-agent.sh monitor-selftest.cjs harness-monitor.html; do
      [ -f "$HERE/$x" ] && cp "$HERE/$x" "$d/harness/"
    done
    cp -r "$HERE/templates" "$d/harness/" 2>/dev/null
    # Un nom de projet improbable : le linter le déduit de project.sh, donc il
    # ne peut pas matcher par hasard un mot du moteur.
    printf 'PROJECT_NAME="ZorglubTresUnique"\n' > "$d/harness/project.sh"
    ( cd "$d" && eval "$3" ) >/dev/null 2>&1
    ( cd "$d" && bash harness/lint.sh >"$d.out" 2>&1 ); got=$?
    if [ "$got" -eq "$2" ]; then ok "$1 (code $got)"
    else ko "$1 : code $got attendu $2"; tail -4 "$d.out" | sed 's/^/      /'; fi
  }
# lint-ignore-begin : ces lignes INJECTENT les motifs interdits pour vérifier
# que le linter les voit. Ce sont des données de test, pas du code exécuté.
  lint_case "lint-harness-propre"   0 "true"
  lint_case "lint-nom-de-projet"    1 "echo '# adapté pour ZorglubTresUnique' >> harness/loop.sh"
  lint_case "lint-outil-de-build"   1 "echo 'n=\$(dotnet test --list-tests)' >> harness/loop.sh"
  lint_case "lint-gabarit-couple"   1 "echo 'Joue \`npm test\` avant de commiter.' >> harness/templates/prompt.md"
  lint_case "lint-bash-4"           1 "echo 'declare -A registre' >> harness/loop.sh"
  lint_case "lint-tableau-nu"       1 "echo 'f \"\${ZZZ[@]}\"' >> harness/loop.sh"
  lint_case "lint-sed-i-gnu"        1 "echo 'sed -i s/a/b/ fichier' >> harness/loop.sh"
  lint_case "lint-drapeau-gnu"      1 "echo 'readlink -f \"\$0\"' >> harness/loop.sh"
  lint_case "lint-case-substitution" 1 "echo 'x=\"\$(case \"\$v\" in a*) echo a ;; esac)\"' >> harness/loop.sh"
# lint-ignore-end
  # Le nom du DOSSIER du dépôt est déduit lui aussi : un dossier dont le nom
  # est une SOUS-CHAÎNE d'un identifiant légitime du moteur déclenchait un
  # faux positif garanti — vécu avec un worktree au nom tronqué, morceau d'un
  # nom de cas de CE banc. Les frontières de mot (alphanum + tiret) doivent
  # l'absorber : le jeton injecté contient le nom du dossier du cas en
  # sous-chaîne, borné par des tirets, et lint DOIT rester vert.
  lint_case "harness-pro"           0 "echo '# voisin du cas lint-harness-propre du banc' >> harness/loop.sh"
  # La RÉGION NEUTRALISÉE vaut aussi hors des scripts. Sans elle, le moteur ne
  # pourrait pas écrire l'adresse de remontée de la règle 4 : ce dépôt-là porte
  # forcément un nom de projet, et la règle 1 le refuserait. L'exception reste
  # explicite dans le fichier — et tout ce qui est HORS région reste vérifié,
  # sinon elle deviendrait une porte ouverte.
# lint-ignore-begin : ces lignes INJECTENT le motif interdit pour vérifier que
# la région neutralisée le couvre, et qu'elle ne couvre QUE lui.
  lint_case "lint-region-neutralisee-md" 0 \
    "printf '<!-- # lint-ignore-begin : adresse de remontee -->\nOuvrir une issue sur ZorglubTresUnique.\n<!-- # lint-ignore-end -->\n' >> harness/templates/prompt.md"
  lint_case "lint-hors-region-md"        1 \
    "printf '<!-- # lint-ignore-begin : raison -->\nrien\n<!-- # lint-ignore-end -->\nAdapte pour ZorglubTresUnique.\n' >> harness/templates/prompt.md"
# lint-ignore-end
fi

# ── `--archive-done` ── chaque tour repaie la lecture de TODO.md : les lots
# intégralement cochés partent dans TODO-archive.md, entre deux sessions
# seulement, et jamais au prix d'une case perdue (total vérifié avant écriture).
if [ "$FILTER" = "" ] || case "archive" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── --archive-done : les lots cochés sortent du chemin de lecture ──"
  d="$(setup "archive-done")"
  printf '# TODO\n\nintro hors lot\n\n## Lot A — fini\n\n- [x] **[A1]** faite\n- [x] **[A2]** faite aussi\n\n## Lot B — en cours\n\n- [x] **[B1]** faite\n- [ ] **[B2]** reste\n' > "$d/harness/TODO.md"
  ( cd "$d" && bash ./harness/loop.sh --archive-done >"$d.out" 2>&1 ); got=$?
  arch_ko=""
  [ "$got" -eq 0 ] || arch_ko="$arch_ko code=$got"
  grep -q '\[A1\]' "$d/harness/TODO-archive.md" 2>/dev/null || arch_ko="$arch_ko A1-non-archivee"
  grep -q '\[A1\]' "$d/harness/TODO.md" && arch_ko="$arch_ko A1-restee"
  grep -q '\[B1\]' "$d/harness/TODO.md" || arch_ko="$arch_ko B1-partie-lot-incomplet"
  grep -q '\[B2\]' "$d/harness/TODO.md" || arch_ko="$arch_ko B2-partie"
  grep -q 'intro hors lot' "$d/harness/TODO.md" || arch_ko="$arch_ko en-tete-perdu"
  n_t="$(grep -cE '^[[:space:]]*-[[:space:]]*\[[ xX]\]' "$d/harness/TODO.md" || true)"
  n_a="$(grep -cE '^[[:space:]]*-[[:space:]]*\[[ xX]\]' "$d/harness/TODO-archive.md" 2>/dev/null || true)"
  [ "$((n_t + n_a))" -eq 4 ] || arch_ko="$arch_ko compte($n_t+$n_a!=4)"
  [ -z "$arch_ko" ] && ok "archive-done-deplace-les-lots-finis (2 archivées, 2 restantes, en-tête intact)" \
                    || ko "archive-done-deplace-les-lots-finis :$arch_ko"
  # Rejouée sans rien de coché : ne doit RIEN toucher.
  cp "$d/harness/TODO.md" "$d/harness/TODO.avant"
  ( cd "$d" && bash ./harness/loop.sh --archive-done >"$d.out2" 2>&1 )
  if grep -q 'nothing to archive' "$d.out2" && cmp -s "$d/harness/TODO.md" "$d/harness/TODO.avant"; then
    ok "archive-done-idempotent (rien à archiver = rien modifié)"
  else
    ko "archive-done-idempotent"
  fi
  rm -f "$d/harness/TODO.avant"
  # Verrou présent = boucle en cours : refus obligatoire.
  mkdir -p "$d/harness/.lock"
  ( cd "$d" && bash ./harness/loop.sh --archive-done >"$d.out3" 2>&1 )
  if [ $? -ne 0 ] && grep -q 'loop running' "$d.out3"; then
    ok "archive-done-refuse-sous-verrou"
  else
    ko "archive-done-refuse-sous-verrou"
  fi
  rmdir "$d/harness/.lock" 2>/dev/null
fi

# ── Le gabarit de consigne interdit toute publication ── l'incident vécu :
# un agent de clôture a lu un « /open-pr » dans un fichier du projet et a
# PUBLIÉ. Le moteur ne peut pas l'empêcher (la denylist est la seule barrière
# mécanique) : la consigne, elle, doit au moins l'interdire en toutes lettres.
if [ "$FILTER" = "" ] || case "gabarit-consigne" in *"$FILTER"*) true ;; *) false ;; esac; then
  if grep -q 'ouvres JAMAIS de PR' "$HERE/templates/prompt.md" \
     && grep -q 'git push' "$HERE/templates/prompt.md"; then
    ok "gabarit-interdit-la-publication (push/PR interdits, même suggérés par un fichier du projet)"
  else
    ko "gabarit-interdit-la-publication : l'interdit a disparu de templates/prompt.md"
  fi
fi

# ── L'éval de l'examinateur ── evals/review/run.sh passe par le VRAI chemin de
# l'examen dû. À blanc, le faux agent rend le verdict de l'étiquette : rien n'est
# mesuré, mais un changement de loop.sh qui casse ce chemin rougit ici et non le
# jour où l'éval facture. Un kit exporté n'embarque pas evals/ : cas sauté.
if [ "$FILTER" = "" ] || case "review-eval" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Reviewer eval (evals/review, dry run) ──"
  if [ ! -f "$HERE/evals/review/run.sh" ]; then
    SKIP=$((SKIP+1)); printf '  · evals/review absent (exported kit)\n'
  else
    eval_out="$ROOT/review-eval.out"
    EVAL_RESULTS_DIR="$ROOT/review-eval-results" bash "$HERE/evals/review/run.sh" --dry-run initials > "$eval_out" 2>&1; got=$?
    # Un état .fake-turn = un tour d'agent lancé : en vrai, il serait facturé.
    if [ "$got" -eq 0 ] && grep -q 'recall (defects flagged): *1/1' "$eval_out" \
       && grep -q 'false alarms (clean flagged): *0/1' "$eval_out" \
       && [ -z "$(ls "$ROOT"/review-eval-results/*/*/logs/.fake-turn 2>/dev/null)" ]; then
      ok "review-eval-dry-run (one clean and one defect case: one review each, verdict read back, no agent turn)"
    else
      ko "review-eval-dry-run : code $got"; tail -8 "$eval_out" | sed 's/^/      /'
    fi
  fi
fi

# ── Les capacités du projet ── réseau (ALLOWED_HOSTS), Docker (DOCKER_MODE),
# appels facturés (PAID_API_*), suite qui grandit avec le plan (TEST_CMD_FROM),
# blocage déclaré (BLOCKERS_SECTION). Toutes coupées par défaut : le premier cas
# prouve que rien ne change sans elles. La clé du banc est factice.
# `selftest.sh capacites` joue la section, `selftest.sh capacites-blocage` un cas.
cap_want() { case "$1" in *"$FILTER"*) true ;; *) false ;; esac; }
if [ "$FILTER" = "" ] || case "capacites" in *"$FILTER"*) true ;; *) false ;; esac \
   || case "$FILTER" in capacites-*) true ;; *) false ;; esac; then
  echo "── Les capacités du projet ──"
  if python3 -c 'import socketserver' >/dev/null 2>&1; then cap_py=python3; else cap_py=python; fi
  KEY_BENCH="banc-cle-factice-0000-7Q2x"   # factice, et sans le préfixe d'une vraie clé
  cap_setup() {   # $1 = nom du cas ; stdin = réglages ajoutés à project.sh, commités
    local d; d="$(setup "$1")" || { echo "$d"; return 1; }
    cat >> "$d/harness/project.sh"
    ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : capacités" >/dev/null 2>&1 )
    echo "$d"
  }
  cap_env() { sed -n "s/^turn n=$2 //p" "$1/harness/logs/.fake-env" 2>/dev/null; }   # dépôt, tour
  cap_prompt() { ls "$1"/harness/logs/turn-"$2"-*.prompt.md 2>/dev/null | head -1; }
  cap_turns() { cat "$1/harness/logs/.fake-turn" 2>/dev/null || echo 0; }
  cap_verdict() {   # nom, défauts relevés, dépôt
    if [ -z "$2" ]; then ok "$1"; else ko "$1 :$2"; tail -4 "$3.out" 2>/dev/null | sed 's/^/      /'; fi
  }
  cap_check() {   # dépôt, PATH en tête, réglages d'environnement → code de --check
    # Le faux agent, comme run_loop : sans lui, --check interroge le vrai CLI de la
    # machine — vert sur un poste connecté, rouge en CI et sur une VM sans session.
    # shellcheck disable=SC2086
    ( cd "$1" && { [ -z "$2" ] || PATH="$2:$PATH"; } && export PATH && env AGENT_BIN=./harness/fake-agent.sh $3 bash ./harness/loop.sh --check > "$1.out" 2>&1 )
  }
  # systemd-detect-virt fait foi quand il existe : deux faux, l'un sur une VM, l'autre non.
  mkdir -p "$ROOT/vm-oui" "$ROOT/vm-non"
  printf '#!/bin/sh\necho kvm\n' > "$ROOT/vm-oui/systemd-detect-virt"
  printf '#!/bin/sh\necho none\nexit 1\n' > "$ROOT/vm-non/systemd-detect-virt"
  chmod +x "$ROOT/vm-oui/systemd-detect-virt" "$ROOT/vm-non/systemd-detect-virt"

  if cap_want capacites-defaut-inchange; then
    d="$(cap_setup capacites-defaut-inchange </dev/null)"
    ENV="ANTHROPIC_API_KEY=$KEY_BENCH" MT=1 run_loop "$d" "commit-test"; got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    grep -q 'Capacités de ce projet' "$(cap_prompt "$d" 1)" 2>/dev/null && x="$x section-injectee"
    case "$(cap_env "$d" 1)" in "ANTHROPIC_API_KEY=set HARNESS_ANTHROPIC_API_KEY= HTTPS_PROXY= "*) ;; *) x="$x env=[$(cap_env "$d" 1)]" ;; esac
    cap_verdict "capacites-defaut-inchange (sans réglage : consigne d'avant, aucun proxy, clé intacte)" "$x" "$d"
  fi

  # La clé hors des tâches facturées : ni l'agent, ni la suite de tests, ni la
  # boucle elle-même (/proc/<pid>/environ) ; sous un autre nom pendant T2. Sous Linux,
  # environ garde l'environnement INITIAL : un simple `unset` y laisserait la clé ;
  # sous Git Bash, il suit l'environnement courant — seul Linux éprouve la relance.
  if cap_want capacites-cle-retenue; then
    d="$(cap_setup capacites-cle-retenue <<'EOF'
PAID_API_TASKS="T2"
PAID_API_SCRIPTS="scripts/smoke.py"
EOF
)"
    printf '#!/usr/bin/env bash\n[ -z "${ANTHROPIC_API_KEY:-}${HARNESS_ANTHROPIC_API_KEY:-}" ]\n' > "$d/tests/test_sans_cle.sh"
    ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : la suite ne voit pas la clé" >/dev/null 2>&1 )
    ENV="ANTHROPIC_API_KEY=$KEY_BENCH" MT=2 run_loop "$d" "commit-test commit-test"; got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    case "$(cap_env "$d" 1)" in "ANTHROPIC_API_KEY= HARNESS_ANTHROPIC_API_KEY= "*) ;; *) x="$x tour1=[$(cap_env "$d" 1)]" ;; esac
    case "$(cap_env "$d" 2)" in "ANTHROPIC_API_KEY= HARNESS_ANTHROPIC_API_KEY=set "*) ;; *) x="$x tour2=[$(cap_env "$d" 2)]" ;; esac
    grep -q 'loopenv=key' "$d/harness/logs/.fake-env" 2>/dev/null && x="$x cle-dans-l-environ-de-la-boucle"
    grep -q 'ANTHROPIC_API_KEY withheld' "$d.out" || x="$x retenue-non-annoncee"
    grep -q 'Ce tour : aucun appel facturé' "$(cap_prompt "$d" 1)" 2>/dev/null || x="$x consigne1"
    grep -q 'Ce tour (T2) : autorisés' "$(cap_prompt "$d" 2)" 2>/dev/null || x="$x consigne2"
    grep -rqF "$KEY_BENCH" "$d/harness/logs" "$d.out" 2>/dev/null && x="$x cle-dans-les-journaux"
    cap_verdict "capacites-cle-retenue (clé absente hors T2 et de la boucle, HARNESS_ANTHROPIC_API_KEY pendant T2, jamais la suite)" "$x" "$d"
  fi

  # Claude Code qui ne s'authentifie QU'avec la clé : la lui retirer casserait la
  # campagne ; on la lui laisse, et on le dit.
  if cap_want capacites-cle-cli; then
    d="$(cap_setup capacites-cle-cli <<'EOF'
PAID_API_TASKS="T2"
EOF
)"
    ENV="ANTHROPIC_API_KEY=$KEY_BENCH FAKE_AUTH_NEEDS_KEY=1" MT=1 run_loop "$d" "commit-test"; got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    grep -q 'authenticates with ANTHROPIC_API_KEY itself' "$d.out" || x="$x avertissement-absent"
    case "$(cap_env "$d" 1)" in "ANTHROPIC_API_KEY=set HARNESS_ANTHROPIC_API_KEY= "*) ;; *) x="$x tour1=[$(cap_env "$d" 1)]" ;; esac
    cap_verdict "capacites-cle-cli (CLI sans autre connexion : clé laissée au CLI, avertissement)" "$x" "$d"
  fi

  if cap_want capacites-cle-absente; then
    d="$(cap_setup capacites-cle-absente <<'EOF'
PAID_API_TASKS="T1"
EOF
)"
    ENV="ANTHROPIC_API_KEY=" MT=1 run_loop "$d" "commit-test"; got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    grep -q 'ANTHROPIC_API_KEY not set' "$d.out" || x="$x non-annoncee"
    grep -q 'la clé est ABSENTE' "$(cap_prompt "$d" 1)" 2>/dev/null || x="$x consigne"
    cap_verdict "capacites-cle-absente (tâche facturée sans clé : dit à l'agent, la campagne continue)" "$x" "$d"
  fi

  if cap_want capacites-fuite-depot; then
    d="$(cap_setup capacites-fuite-depot <<'EOF'
PAID_API_TASKS="T1"
EOF
)"
    ENV="ANTHROPIC_API_KEY=$KEY_BENCH" MT=2 run_loop "$d" "leak-key commit-test"; got=$?; x=""
    [ "$got" -eq 21 ] || x="$x code=$got"
    grep -q 'written into the REPOSITORY' "$d.out" || x="$x message"
    [ "$(cap_turns "$d")" = 1 ] || x="$x tours=$(cap_turns "$d")"
    cap_verdict "capacites-fuite-depot (clé commitée : arrêt 21, aucun tour de plus)" "$x" "$d"
  fi

  if cap_want capacites-fuite-journal; then
    d="$(cap_setup capacites-fuite-journal <<'EOF'
PAID_API_TASKS="T1"
EOF
)"
    ENV="ANTHROPIC_API_KEY=$KEY_BENCH" MT=1 run_loop "$d" "echo-key"; got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    grep -q 'appeared in [0-9]* harness log file' "$d.out" || x="$x non-annoncee"
    grep -rqF "$KEY_BENCH" "$d/harness/logs" 2>/dev/null && x="$x cle-restee-dans-logs"
    grep -qF "$KEY_BENCH" "$d.out" && x="$x cle-affichee-par-la-boucle"
    grep -rqF '[REDACTED]' "$d/harness/logs" 2>/dev/null || x="$x rien-efface"
    cap_verdict "capacites-fuite-journal (clé affichée par l'agent : effacée des journaux avant tout affichage)" "$x" "$d"
  fi

  if cap_want capacites-plafond; then
    d="$(cap_setup capacites-plafond <<'EOF'
PAID_API_TASKS="T1 T2"
PAID_API_MAX_TOKENS=1000
project_paid_api_tokens() { cat reports/tokens 2>/dev/null || echo 0; }
EOF
)"
    ENV="ANTHROPIC_API_KEY=$KEY_BENCH FAKE_PAID_TOKENS=5000" MT=3 run_loop "$d" "paid-report commit-test"; got=$?; x=""
    [ "$got" -eq 13 ] || x="$x code=$got"
    grep -q 'paid API token cap reached: 5000' "$d.out" || x="$x message"
    [ "$(cap_turns "$d")" = 1 ] || x="$x tours=$(cap_turns "$d")"
    cap_verdict "capacites-plafond (PAID_API_MAX_TOKENS dépassé : arrêt 13 après le tour)" "$x" "$d"
  fi

  if cap_want capacites-plafond-sans-mesure; then
    d="$(cap_setup capacites-plafond-sans-mesure <<'EOF'
PAID_API_TASKS="T1"
PAID_API_MAX_TOKENS=1000
EOF
)"
    cap_check "$d" "" ""; got=$?; x=""
    [ "$got" -eq 1 ] || x="$x code=$got"
    grep -q 'project_paid_api_tokens is not declared' "$d.out" || x="$x message"
    cap_verdict "capacites-plafond-sans-mesure (un plafond sans mesure est refusé au préflight)" "$x" "$d"
  fi

  # Docker = root : refusé hors d'une VM, sauf acceptation explicite.
  if cap_want capacites-docker-vm; then
    d="$(cap_setup capacites-docker-vm <<'EOF'
DOCKER_MODE="harness"
EOF
)"
    x=""
    cap_check "$d" "$ROOT/vm-non" ""; got=$?
    { [ "$got" -eq 1 ] && grep -q 'not detected as a virtual machine' "$d.out"; } || x="$x hors-vm-accepte(code=$got)"
    cap_check "$d" "$ROOT/vm-non" "DOCKER_ALLOW_NON_VM=1"; got=$?
    { [ "$got" -eq 0 ] && grep -q 'accepted by DOCKER_ALLOW_NON_VM=1' "$d.out"; } || x="$x acceptation-ignoree(code=$got)"
    cap_check "$d" "$ROOT/vm-oui" ""; got=$?
    { [ "$got" -eq 0 ] && grep -q 'dedicated VM detected (systemd-detect-virt: kvm)' "$d.out"; } || x="$x vm-refusee(code=$got)"
    cap_verdict "capacites-docker-vm (hors VM refusé, accepté par DOCKER_ALLOW_NON_VM=1, VM acceptée)" "$x" "$d"
  fi

  if cap_want capacites-docker-argv; then
    d="$(cap_setup capacites-docker-argv <<'EOF'
DOCKER_MODE="agent"
DOCKER_IMAGES="alpine caddy:2"
EOF
)"
    ( PATH="$ROOT/vm-oui:$PATH"; export PATH; MT=1 run_loop "$d" "commit-test" ); got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    for p in 'Bash(docker push:*)' 'Bash(docker login:*)' 'Bash(docker system prune:*)'; do
      grep -qxF -- "$p" "$d/harness/logs/.fake-argv" 2>/dev/null || x="$x sans:$p"
    done
    grep -qxF -- 'Bash(docker:*)' "$d/harness/logs/.fake-argv" 2>/dev/null && x="$x docker-entier-refuse"
    grep -q 'docker run --rm` pour les images `alpine`, `caddy:2`.' "$(cap_prompt "$d" 1)" 2>/dev/null || x="$x consigne"
    grep -qF '`run`, `version`, `config`)' "$(cap_prompt "$d" 1)" 2>/dev/null || x="$x consigne-sans-version-config"
    d2="$(cap_setup capacites-docker-argv-harness <<'EOF'
DOCKER_MODE="harness"
EOF
)"
    ( PATH="$ROOT/vm-oui:$PATH"; export PATH; MT=1 run_loop "$d2" "commit-test" ); got=$?
    grep -qxF -- 'Bash(docker:*)' "$d2/harness/logs/.fake-argv" 2>/dev/null || x="$x harness:docker-permis(code=$got)"
    cap_verdict "capacites-docker-argv (agent : push/login/prune refusés au CLI ; harness : docker refusé)" "$x" "$d"
  fi

  # La suite grandit avec le plan : la commande de T2 se joue à partir de T2,
  # jamais avant. Elle note le nombre de cases cochées à chaque passage.
  if cap_want capacites-etapes; then
    d="$(cap_setup capacites-etapes <<'EOF'
TEST_CMD_FROM=('T2=bash stage.sh')
EOF
)"
    printf '#!/usr/bin/env bash\ngrep -c "\\[x\\]" harness/TODO.md >> ../capacites-etapes.stage\nexit 0\n' > "$d/stage.sh"
    ( cd "$d" && git add -A >/dev/null 2>&1 && git commit -q -m "banc : commande d'étape" >/dev/null 2>&1 )
    MT=2 run_loop "$d" "commit-test commit-test"; got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    grep -q 'stage.sh' "$(cap_prompt "$d" 1)" 2>/dev/null && x="$x annoncee-des-T1"
    grep -q 'bash run-tests.sh && bash stage.sh' "$(cap_prompt "$d" 2)" 2>/dev/null || x="$x absente-de-la-consigne-T2"
    if [ ! -s "$ROOT/capacites-etapes.stage" ]; then x="$x jamais-jouee"
    elif grep -qvx '[2-9]' "$ROOT/capacites-etapes.stage"; then x="$x jouee-avant-T2($(tr '\n' ' ' < "$ROOT/capacites-etapes.stage"))"; fi
    cap_verdict "capacites-etapes (TEST_CMD_FROM : la commande de T2 jouée à partir de T2 seulement)" "$x" "$d"
  fi

  # Blocage déclaré : arrêt 19 ; relancée, la boucle refuse sans lancer d'agent.
  if cap_want capacites-blocage; then
    d="$(cap_setup capacites-blocage <<'EOF'
BLOCKERS_SECTION="Blocages"
EOF
)"
    MT=3 run_loop "$d" "blocked commit-test"; got=$?; x=""
    { [ "$got" -eq 19 ] && grep -q 'task T1 BLOCKED' "$d.out"; } || x="$x arret(code=$got)"
    grep -q 'remonte le blocage' "$(cap_prompt "$d" 1)" 2>/dev/null || x="$x consigne"
    MT=3 run_loop "$d" "commit-test"; got=$?
    { [ "$got" -eq 19 ] && grep -q 'T1 is still BLOCKED' "$d.out"; } || x="$x relance(code=$got)"
    [ "$(cap_turns "$d")" = 1 ] || x="$x tours=$(cap_turns "$d")"
    cap_verdict "capacites-blocage (entrée sous « Blocages » : arrêt 19, relance refusée sans agent)" "$x" "$d"
  fi

  # Le proxy seul : un hôte listé passe, un autre reçoit 403 (HTTP et CONNECT),
  # tout est consigné, et il s'arrête quand le verrou disparaît.
  if cap_want capacites-proxy-unitaire; then
    mkdir -p "$ROOT/proxy-unitaire"
    if out="$("$cap_py" - "$HERE/egress-proxy.py" "$ROOT/proxy-unitaire" 2>&1 <<'PY'
import os, socket, subprocess, sys, threading, time
proxy, work = sys.argv[1], sys.argv[2]
os.makedirs(work + "/lock", exist_ok=True)
up = socket.socket(); up.bind(("127.0.0.1", 0)); up.listen(1)
def serve():
    c, _ = up.accept(); c.recv(65536)
    c.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nok"); c.close()
threading.Thread(target=serve, daemon=True).start()
p = subprocess.Popen([sys.executable, proxy, "--port-file", work + "/port", "--log", work + "/log",
                      "--watch", work + "/lock", "127.0.0.1"])
for _ in range(150):
    if os.path.exists(work + "/port"): break
    time.sleep(0.1)
port = int(open(work + "/port").read())
def ask(req):
    s = socket.create_connection(("127.0.0.1", port), timeout=10); s.sendall(req); data = b""
    while b"\r\n" not in data:
        chunk = s.recv(65536)
        if not chunk: break
        data += chunk
    s.close(); return data.split(b"\r\n", 1)[0]
errors = []
r = ask(b"GET http://127.0.0.1:%d/ HTTP/1.0\r\n\r\n" % up.getsockname()[1])
if b" 200 " not in r: errors.append("allow-http=%r" % r)
r = ask(b"GET http://denied.invalid/ HTTP/1.1\r\nHost: denied.invalid\r\n\r\n")
if b" 403 " not in r: errors.append("deny-http=%r" % r)
r = ask(b"CONNECT denied.invalid:443 HTTP/1.1\r\n\r\n")
if b" 403 " not in r: errors.append("deny-connect=%r" % r)
log = open(work + "/log", encoding="utf-8").read()
if "DENY\tdenied.invalid:443" not in log or "ALLOW\t127.0.0.1:" not in log: errors.append("log=%r" % log)
os.rmdir(work + "/lock")
try: p.wait(timeout=10)
except subprocess.TimeoutExpired: p.kill(); errors.append("survit-au-verrou")
print(" ".join(errors)); sys.exit(1 if errors else 0)
PY
)"; then
      ok "capacites-proxy-unitaire (hôte listé : 200 ; autre : 403 en HTTP et CONNECT ; journal ; arrêt avec le verrou)"
    else
      ko "capacites-proxy-unitaire : $out"
    fi
  fi

  # Le proxy en campagne : les commandes de l'agent le reçoivent, un hôte non
  # listé est refusé, le tour le signale, et le proxy meurt avec la boucle.
  if cap_want capacites-proxy-campagne; then
    d="$(cap_setup capacites-proxy-campagne <<'EOF'
ALLOWED_HOSTS="allowed.invalid"
EOF
)"
    MT=1 run_loop "$d" "egress-probe"; got=$?; x=""
    [ "$got" -eq 6 ] || x="$x code=$got"
    case "$(cap_env "$d" 1)" in *"HTTPS_PROXY=set"*) ;; *) x="$x proxy-non-transmis" ;; esac
    [ "$(tr -d '\r\n' < "$d/harness/logs/.fake-egress" 2>/dev/null)" = 403 ] || x="$x sonde=$(tr -d '\r\n' < "$d/harness/logs/.fake-egress" 2>/dev/null)"
    grep -q "DENY	denied.invalid:80" "$d/harness/logs/egress.log" 2>/dev/null || x="$x journal"
    grep -q 'egress refused this turn — host(s) outside ALLOWED_HOSTS: denied.invalid:80' "$d.out" || x="$x tour-muet"
    grep -q 'NO_PROXY=localhost' "$d/harness/logs/egress.env" 2>/dev/null || x="$x localhost-proxifie"
    grep -qF 'Les appels réseau sont autorisés uniquement vers ces hôtes. localhost est autorisé. Tout autre hôte est interdit.' \
      "$(cap_prompt "$d" 1)" 2>/dev/null || x="$x phrase-consigne"
    grep -q 'Killed' "$d.out" && x="$x arret-bruyant"
    port="$(tr -d '\r\n ' < "$d/harness/logs/egress.port" 2>/dev/null)"
    if [ -n "$port" ] && "$cap_py" -c 'import socket, sys; socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=3)' "$port" 2>/dev/null; then
      x="$x proxy-survit-a-la-boucle"
    fi
    cap_verdict "capacites-proxy-campagne (commandes de l'agent via le proxy, hôte non listé refusé et signalé, proxy arrêté)" "$x" "$d"
  fi
fi

[ ! -f "$HERE/regression-tests.sh" ] || . "$HERE/regression-tests.sh"

# ── Le journal structuré ── logs/events.jsonl doit se relire SANS le moteur :
# chaque ligne est du JSON, porte les champs communs, la session est bornée par
# session_start et session_end, et un nom piégé (guillemet, antislash,
# tabulation) fait l'aller-retour. `08` reste une chaîne : un nombre JSON n'a
# pas de zéro de tête.
if [ "$FILTER" = "" ] || case "evenements-jsonl" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Le journal structuré (logs/events.jsonl) ──"
  events_py=python3; python3 -c '' 2>/dev/null || events_py=python
  if ! "$events_py" -c '' 2>/dev/null; then
    SKIP=$((SKIP+1)); printf '  · python absent — events.jsonl non relu\n'
  else
    d="$(setup "evenements-jsonl")"
    # T1 porte un tag [model:…], T2 aucun : le modèle du tour doit figurer sur chaque tentative.
    ( cd "$d" && sed 's/\[T1\]\*\*/[T1]** [model:fake-small]/' harness/TODO.md > todo.tmp && mv todo.tmp harness/TODO.md \
        && git commit -qam "banc : modèle par tâche" >/dev/null 2>&1 )
    ( cd "$d" && env FAKE_SCENARIOS="commit-test complete" FAKE_AUDIT_SCENARIOS="audit-clean audit-clean" \
        AGENT_BIN=./harness/fake-agent.sh AUDIT=1 MAX_TURNS=3 RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 \
        PROJECT_NAME="$(printf 'bench "quoted" a\\b\tend')" bash ./harness/loop.sh > "$d.out" 2>&1 ); got=$?
    ( H="$d/unit"; SESSION=x; mkdir -p "$H/logs"; eval "$(sed -n '/^event()/,/^}/p' "$HERE/loop.sh")"
      event unit leading_zero=08 decimal=1.50 control="$(printf 'a\001b')" )
    x="$("$events_py" - "$d/harness/logs/events.jsonl" "$d/unit/logs/events.jsonl" <<'PY'
import json, re, sys
errors, events = [], []
for n, line in enumerate(open(sys.argv[1], encoding="utf-8"), 1):
    try:
        e = json.loads(line)
    except ValueError:
        errors.append("json-invalide-ligne-%d" % n); continue
    if e.get("v") != 1 or not isinstance(e.get("session"), str) or not isinstance(e.get("turn"), int) \
       or not isinstance(e.get("kind"), str) or not re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4}$", e.get("ts", "")):
        errors.append("champs-communs-ligne-%d" % n)
    events.append(e)
kinds = [e.get("kind") for e in events]
for k in ("session_start", "attempt", "verify", "review_call", "review", "session_end"):
    if k not in kinds: errors.append("absent-" + k)
if kinds[:1] != ["session_start"] or kinds[-1:] != ["session_end"] or len({e.get("session") for e in events}) != 1:
    errors.append("session-non-bornee")
if events and events[0].get("project") != 'bench "quoted" a\\b\tend': errors.append("echappement")
if events and (events[-1].get("exit_code") != 0 or events[-1].get("phase") != "completed"): errors.append("fin-inexacte")
a = [e for e in events if e.get("kind") == "attempt"]
if not a or a[0].get("task") != "T1" or not isinstance(a[0].get("total_tokens"), int) or not a[0].get("cli_session"):
    errors.append("tentative-incomplete")
if [(e.get("task"), e.get("model")) for e in a] != [("T1", "fake-small"), ("T2", "default")]: errors.append("modele-du-tour")
if any(e.get("model") != "default" for e in events if e.get("kind") == "review_call"): errors.append("modele-examinateur")
if not any(e.get("kind") == "review" and e.get("verdict") == "clean" for e in events): errors.append("verdict-examen")
u = json.loads(open(sys.argv[2], encoding="utf-8").read())
if u.get("leading_zero") != "08" or u.get("decimal") != 1.5 or u.get("control") != "ab": errors.append("valeurs-unitaires")
sys.stdout.write(" ".join(errors))
PY
)"
    [ "$got" -eq 0 ] || x="$x code=$got"
    [ -z "$x" ] && ok "evenements-jsonl (JSON valide, champs communs, session bornée, modèle par tour, échappement)" \
                || { ko "evenements-jsonl :$x"; tail -4 "$d.out" 2>/dev/null | sed 's/^/      /'; }
  fi
fi

# ── Le tableau de bord ── il lit cinq formats produits par le moteur : c'est un
# contrat, et quand le moteur change une phrase le front devient muet SANS
# erreur. `monitor-selftest.cjs` éprouve cette logique sans navigateur.
if [ "$FILTER" = "" ] || case "monitor" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Tableau de bord (harness-monitor.html) ──"
  if ! command -v node >/dev/null 2>&1; then
    SKIP=$((SKIP+1)); printf '  · node absent — logique du front non éprouvée\n'
  elif [ ! -f "$HERE/monitor-selftest.cjs" ]; then
    SKIP=$((SKIP+1)); printf '  · monitor-selftest.cjs absent\n'
  else
    # Joué sous un package.json en « "type": "module" », comme chez un hôte qui
    # en a un : node y lisait un `.js` comme module ES, `require` y mourait (#2).
    m="$ROOT/hote-esm/harness"; mkdir -p "$m"
    printf '{"type":"module"}\n' > "$ROOT/hote-esm/package.json"
    cp "$HERE/monitor-selftest.cjs" "$HERE/harness-monitor.html" "$m/"
    if out="$(node "$m/monitor-selftest.cjs" 2>&1)"; then
      ok "monitor-logique ($(printf '%s' "$out" | grep -c '^  ok') vérifications, hôte en module ES)"
    else
      # node mort avant le premier test n'écrit aucune ligne KO : sa sortie dit pourquoi.
      kos="$(printf '%s\n' "$out" | grep '^  KO')"
      ko "monitor-logique"; printf '%s\n' "${kos:-$(printf '%s\n' "$out" | grep -v '^  ok' | head -8)}" | sed 's/^/    /'
    fi
    # Un hôte Node lance souvent `node --test` sans argument : ses motifs par
    # défaut (`*-test.cjs`…) faisaient tourner le banc du moteur dans la suite
    # de l'hôte (#26).
    n="$(cd "$ROOT/hote-esm" && node --test --test-reporter=tap 2>/dev/null | sed -n 's/^# tests //p')"
    case "$n" in
      0)  ok "monitor-hors-suite-hote (node --test n'attrape aucun fichier du moteur)" ;;
      '') SKIP=$((SKIP+1)); printf '  · node --test indisponible ici\n' ;;
      *)  ko "monitor-hors-suite-hote : node --test lance $n fichier(s) du moteur dans la suite de l'hôte (#26)" ;;
    esac
  fi
fi

echo
if [ "$FILTER" = "" ] || case "monitor-server" in *"$FILTER"*) true ;; *) false ;; esac; then
  if python3 -c 'import http.server' >/dev/null 2>&1; then server_python=python3; else server_python=python; fi
  if out="$("$server_python" "$HERE/monitor-server-test.py" 2>&1)"; then
    ok "monitor-server (ports réservés, pause, logs silencieux)"
  else
    ko "monitor-server"; printf '%s\n' "$out"
  fi
fi
printf '▶ %d réussi(s), %d échec(s)' "$PASS" "$FAIL"
[ "$SKIP" -gt 0 ] && printf ', %d filtré(s)' "$SKIP"
echo
if [ "$FAIL" -gt 0 ]; then
  printf 'Cas en échec :%b\n' "$FAILED_CASES"
  echo "Rejouer un cas seul en gardant le dépôt :  KEEP=1 ./harness/selftest.sh <motif>"
  exit 1
fi
echo "Le moteur se comporte comme documenté."
