#!/usr/bin/env bash
# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  LES DEUX RÈGLES ABSOLUES DU HARNESS — elles priment sur tout le reste.   ║
# ║  1. GÉNÉRICITÉ : rien ici ne nomme un projet hôte, ses outils, ses        ║
# ║     chemins. 2. PORTABILITÉ : Windows (Git Bash), macOS (bash 3.2, BSD),  ║
# ║     Linux (GNU). `./harness/lint.sh` les vérifie, le banc les éprouve.    ║
# ║  Après TOUTE modification de ce fichier : ./harness/selftest.sh           ║
# ╚══════════════════════════════════════════════════════════════════════════╝
#
# parallel.sh — le CHEF DE CHANTIER : il fait avancer une campagne en menant
# plusieurs tâches DE FRONT, sans rien retirer aux garanties de loop.sh.
#
# Le principe (issue #27) : le parallélisme vit dans la topologie git, pas dans
# le moteur. Chaque tâche part dans son propre `git worktree`, sur sa propre
# branche, avec une campagne RÉDUITE À UNE TÂCHE — et c'est un loop.sh normal
# qui y tourne (examen, sauvetage, quota, arrêt propre : tout est réutilisé).
# Une campagne à une tâche se termine d'elle-même : COMPLETE vérifié, code 0.
#
# L'INTÉGRATION, elle, reste STRICTEMENT SÉQUENTIELLE : un merge à la fois,
# la suite complète rejouée avant chaque commit. C'est ce qui préserve la
# garantie centrale du moteur — « un seul acteur a modifié le dépôt entre deux
# mesures » (attribution des tests, 2.5.1) — que trois agents dans le même
# arbre détruiraient.
#
# Jamais de résolution de conflit automatique : un merge en conflit ou une
# suite rouge après merge ⇒ le merge est ABANDONNÉ et la tâche est REFAITE sur
# la base à jour (replay), le diff du premier essai fourni en indice. Les tests
# arbitrent, personne ne devine.
#
# Quelles tâches partent ensemble ? Celles que le TODO déclare : un marqueur
# `[P]` sur la ligne de la case (posé au moment du planning — c'est celui qui
# découpe le travail qui sait ce qui est indépendant). Un groupe CONTIGU de
# cases `[P]` = un lot dont les membres peuvent voler en même temps. Une case
# sans `[P]` attend l'intégration de tout ce qui la précède (lot de 1).
#
# Usage:
#   ./harness/parallel.sh N            # at most N workers (capped by PARALLEL_MAX)
#   ./harness/parallel.sh N --check    # preflight only, no agent started
#   ./harness/parallel.sh --status | --stop | --clean | --help
#
# Settings (project.sh or environment):
#   PARALLEL_MAX=4        machine safety cap on N
#   WORKER_MAX_TURNS=12   turns at most per worker (one task + its review)
#   MAX_COST, MAX_TOKENS, MAX_WALL_MINUTES   caps for the WHOLE campaign: no
#                         worker starts once one is reached, and each new
#                         worker gets what is left (workers already running
#                         can still overshoot it together)
#   PAR_REPLAY_MAX=1      retries of a task before stopping on a permanent failure
#   PAR_POLL=5            seconds between two inspections of the workers
#
# Exit codes:
#   0   campaign finished (COMPLETE verified), or nothing to do
#   1   usage, preflight or configuration
#   10 / 13 / 14   campaign cost / token / duration cap reached
#   12  the integration branch changed under the coordinator
#   17  blocking review marker inherited (see loop.sh)
#   18  unconfirmed process stop inherited (see loop.sh)
#   20  a task still fails after its retries — worktree kept for inspection
#   22  a review never happened: COMPLETE refused while logs/review-missing lists
#       a turn (review it by hand, delete the file), or a worker's reviewer is down
#       (ACCEPTANCE_CMD is refused here: run loop.sh once the campaign is COMPLETE)
#  130  stop requested (--stop, Ctrl-C): the workers finish their turn,
#       nothing more is integrated, the state resumes at the next launch
#
# Le quota est multiplié par le nombre d'ouvriers, et la suite de tests du
# projet doit supporter plusieurs exécutions SIMULTANÉES (une par worktree,
# plus l'intégration) : un port fixe, une base partagée, un STOP_APP qui tue
# large — et les vérifications se marchent dessus. À déclarer dans project.sh.

set -uo pipefail

case "${1:-}" in
  --help|-h)
    sed -n '/^# Usage:/,/^#  130/p' "$0" | sed 's/^# \{0,1\}//'
    exit 0 ;;
esac

HERE="$(cd "$(dirname "$0")" && pwd)" || exit 1
H="$(basename "$HERE")"
cd "$HERE/.." || exit 1

[ -f "$H/loop.sh" ] || { echo "❌ $H/loop.sh missing: incomplete copy of the harness" >&2; exit 1; }
if [ ! -f "$H/project.sh" ]; then
  echo "❌ $H/project.sh missing — run \"./$H/init.sh\" first" >&2; exit 1
fi
if ! bash -n "$H/project.sh" 2>/dev/null; then
  echo "❌ $H/project.sh has a syntax error — fix it before any run" >&2
  bash -n "$H/project.sh" 2>&1 | sed 's/^/   /' >&2
  exit 1
fi
# shellcheck disable=SC1090
. "$H/project.sh" || { echo "❌ $H/project.sh failed to load" >&2; exit 1; }

# Les marqueurs BLOQUANTS de loop.sh valent aussi pour le chef : intégrer ou
# lancer des ouvriers par-dessus serait exactement ce qu'ils interdisent.
if [ -f "$H/logs/review-integrity.block" ]; then
  echo "❌ a review modified Git: inspect $H/logs/review-integrity.block (see loop.sh)" >&2; exit 17
fi
if [ -f "$H/logs/stop-unconfirmed" ]; then
  echo "❌ process stop not confirmed: \"./$H/loop.sh --confirm-stopped\" first" >&2; exit 18
fi

: "${PROJECT_NAME:=$(basename "$PWD")}"
: "${COMMIT_PREFIX:=harness}"
: "${STOP_APP:=true}"
: "${TEST_CMD:=}"
: "${COLLECT_CMD:=}"
: "${COLLECT_PATTERN:=.}"
: "${PROTECTED_FILES:=}"
PARALLEL_MAX="${PARALLEL_MAX:-4}"
WORKER_MAX_TURNS="${WORKER_MAX_TURNS:-12}"
PAR_REPLAY_MAX="${PAR_REPLAY_MAX:-1}"
PAR_POLL="${PAR_POLL:-5}"
VERIFY_RETRIES="${VERIFY_RETRIES:-1}"
TURN_TIMEOUT="${TURN_TIMEOUT:-1800}"
VERIFY_TIMEOUT="${VERIFY_TIMEOUT:-1800}"
PREFLIGHT_TIMEOUT="${PREFLIGHT_TIMEOUT:-30}"
STOP_TIMEOUT="${STOP_TIMEOUT:-10}"

# ── Les primitives durcies viennent de loop.sh, JAMAIS recopiées ────────────
# Même technique que le banc (regression-tests.sh) : la tranche est découpée à
# ses marqueurs. Une copie divergerait en silence ; une tranche qui ne se
# découpe plus casse ici BRUYAMMENT, et le banc le voit.
TIMEOUT_CMD=()
if command -v timeout >/dev/null 2>&1; then TIMEOUT_CMD=(timeout "$TURN_TIMEOUT")
elif command -v gtimeout >/dev/null 2>&1; then TIMEOUT_CMD=(gtimeout "$TURN_TIMEOUT")
fi
eval "$(sed -n '/^stop_bounded()/,/^agent_run()/p' "$H/loop.sh" | sed '$d')"
eval "$(sed -n '/^bounded_run()/,/^) 3</p' "$H/loop.sh")"
eval "$(sed -n '/^verify_script()/,/^}/p' "$H/loop.sh")"
eval "$(sed -n '/^test_count()/,/^}/p' "$H/loop.sh")"
eval "$(sed -n '/^dirty()/,/^}/p' "$H/loop.sh")"
eval "$(sed -n '/^tests_declarations()/,/^}/p' "$H/loop.sh")"
eval "$(sed -n '/^campaign_name()/p' "$H/loop.sh")"
eval "$(sed -n '/^on_exit_hook()/,/^}/p' "$H/loop.sh")"
eval "$(sed -n '/^review_missing_gate()/,/^}/p' "$H/loop.sh")"
for fn in stop_agent_tree bounded_run verify_script test_count dirty tests_declarations campaign_name on_exit_hook review_missing_gate; do
  [ "$(type -t "$fn")" = function ] || {
    echo "❌ cannot extract \"$fn\" from $H/loop.sh (engine modified?) — re-run ./$H/lint.sh" >&2
    exit 1
  }
done

PDIR="$PWD/$H/logs/parallel"
say() {
  printf '%s\n' "$*"
  [ -d "$PDIR" ] && printf '%s %s\n' "$(date '+%H:%M:%S')" "$*" >> "$PDIR/parallel.log" 2>/dev/null
  return 0
}
die() { PAR_REASON="$1"; say "❌ $1"; exit "${2:-1}"; }
head_sha()   { git rev-parse HEAD 2>/dev/null || echo none; }
cur_branch() { git symbolic-ref -q --short HEAD 2>/dev/null || echo "(detached)"; }
stop_wanted() { [ -f "$PDIR/stop" ] || [ -f "$H/.lock/stop" ]; }

# ── Le TODO : cases, marqueur [P], groupe éligible ──────────────────────────
# Même regex d'identifiant que todo_ids (loop.sh), écrite EN DUR dans chaque
# programme awk : passée par -v, awk interprète les antislashs de la valeur
# (comportement non défini — gawk avertit, d'autres divergent, et le motif
# change de sens en silence). Pas d'intervalle {n,m} : awk BSD < 2019 et
# mawk < 2020 le prennent à la lettre.

# Les identifiants ÉLIGIBLES à l'envoi, dans l'ordre du TODO : la première case
# non cochée toujours ; et si elle porte [P], toutes les non cochées du groupe
# CONTIGU de cases [P] qui la contient (une case sans [P] ferme le groupe —
# l'ordre du TODO est contractuel, il encode les dépendances).
eligible_ids() {
  awk '
    /^[[:space:]]*-[[:space:]]*\[[ xX]\]/ {
      if (!match($0, /\[[A-Za-z][A-Za-z]?[A-Za-z]?[0-9]+[A-Za-z0-9.-]*\]/)) next
      n++; ids[n] = substr($0, RSTART+1, RLENGTH-2)
      dn[n] = ($0 ~ /^[[:space:]]*-[[:space:]]*\[[xX]\]/) ? 1 : 0
      pf[n] = ($0 ~ /\[P\]/) ? 1 : 0
    }
    END {
      f = 0; for (i = 1; i <= n; i++) if (!dn[i]) { f = i; break }
      if (!f) exit
      print ids[f]
      if (!pf[f]) exit
      s = f; while (s > 1 && pf[s-1]) s--
      for (i = s; i <= n && pf[i]; i++) if (!dn[i] && i != f) print ids[i]
    }' "$H/TODO.md"
}
todo_line_for() {   # $1 = id → la ligne complète de sa case non cochée
  awk -v id="$1" '
    /^[[:space:]]*-[[:space:]]*\[ \]/ {
      if (match($0, /\[[A-Za-z][A-Za-z]?[A-Za-z]?[0-9]+[A-Za-z0-9.-]*\]/) && substr($0, RSTART+1, RLENGTH-2) == id) { print; exit }
    }' "$H/TODO.md"
}
tick_task() {   # $1 = id — coche SA case, telle quelle, dans NOTRE TODO.md
  awk -v id="$1" 'BEGIN{d=0}
    { if (!d && $0 ~ /^[[:space:]]*-[[:space:]]*\[ \]/ &&
          match($0, /\[[A-Za-z][A-Za-z]?[A-Za-z]?[0-9]+[A-Za-z0-9.-]*\]/) && substr($0, RSTART+1, RLENGTH-2) == id) { sub(/\[ \]/, "[x]"); d=1 }
      print }' "$H/TODO.md" > "$H/TODO.md.par" && mv "$H/TODO.md.par" "$H/TODO.md"
}
todo_count() { grep -cE '^[[:space:]]*-[[:space:]]*\[[ xX]\]' "$H/TODO.md" || true; }
todo_done()  { grep -cE '^[[:space:]]*-[[:space:]]*\[[xX]\]' "$H/TODO.md" || true; }

# ── L'état d'une tâche : un fichier clé=valeur par tâche ────────────────────
# Des FICHIERS et non des tableaux : bash 3.2 n'a pas d'associatif, et surtout
# l'état survit à un arrêt — c'est lui qui rend le chantier REPRENABLE.
trec_path() { printf '%s/tasks/%s\n' "$PDIR" "$1"; }
trec_get()  { sed -n "s/^$2=//p" "$(trec_path "$1")" 2>/dev/null | head -1; }
trec_set()  {   # $1 = id, $2 = clé, $3 = valeur — remplace ou ajoute
  local p tmp; p="$(trec_path "$1")"; tmp="$p.tmp"
  { [ -f "$p" ] && grep -v "^$2=" "$p"; printf '%s=%s\n' "$2" "$3"; } > "$tmp" && mv "$tmp" "$p"
}
running_ids() { local p id; for p in "$PDIR"/tasks/*; do
                  [ -f "$p" ] || continue; id="$(basename "$p")"
                  [ "$(trec_get "$id" status)" = running ] && printf '%s\n' "$id"
                done; return 0; }
running_count() { running_ids | grep -c . || true; }

# Les journaux d'un ouvrier survivent à son worktree, et ses lignes rejoignent
# turns.tsv, audit.tsv et events.jsonl du chef : l'intégration les effaçait, et le monitor ne
# voyait de la campagne ni tour, ni coût, ni examen (#29). Une fois par chantier :
# la clé porte le rang du rejeu, et un dossier déjà gardé ne se recopie pas
# (chef interrompu entre la copie et le ménage).
keep_worker_logs() {   # $1 = id, $2 = worktree
  local dst f r
  [ -d "$2/$H/logs" ] || return 0
  r="$(trec_get "$1" replays)"; dst="$PDIR/logs/$1-r${r:-0}"
  [ -d "$dst" ] && return 0
  mkdir -p "$PDIR/logs" && cp -R "$2/$H/logs" "$dst" 2>/dev/null \
    || { say "⚠ [$1]: worker logs not kept ($2/$H/logs)"; return 0; }
  for f in turns.tsv audit.tsv events.jsonl; do
    [ -f "$dst/$f" ] && cat "$dst/$f" >> "$H/logs/$f"
  done
  # Les tours non examinés d'un travail INTÉGRÉ deviennent ceux du chef, que sa
  # fin refuse aussi (review_missing_gate) ; un chantier jeté par --clean, non.
  [ "$(trec_get "$1" status)" = integrated ] && [ -s "$dst/review-missing" ] \
    && cat "$dst/review-missing" >> "$H/logs/review-missing"
  return 0
}

# Ce que CE lancement a consommé : les lignes de turns.tsv écrites depuis son
# départ, chez le chef (ouvriers intégrés) et chez les ouvriers en vol. Sortie :
# « coût jetons appels-sans-prix tours ».
campaign_usage() {
  { cat "$H/logs/turns.tsv" 2>/dev/null
    for id in $(running_ids); do cat "$(trec_get "$id" wt)/$H/logs/turns.tsv" 2>/dev/null; done
  } | awk -F'\t' -v since="${PAR_STARTED_TS:-}" '
    $1 < since { next }
    $5 ~ /^rc=/ { turns++ }
    { if (match($0, /cost_usd=[^ \t]*/)) { v = substr($0, RSTART+9, RLENGTH-9)
        if (v ~ /^[0-9]/) cost += v; else unpriced++ }
      if (match($0, /total_tokens=[0-9]+/)) tok += substr($0, RSTART+13, RLENGTH-13) }
    END { printf "%.2f %d %d %d\n", cost, tok, unpriced, turns }'
}

campaign_totals() {
  campaign_usage | awk '{ printf "%d turn(s) by the workers, %.2f $%s, %d tokens", $4, $1, ($3 ? " (+" $3 " unpriced call(s))" : ""), $2 }'
}

# MAX_COST, MAX_TOKENS et MAX_WALL_MINUTES sont des plafonds de CAMPAGNE : chaque
# ouvrier partait avec le plafond entier, soit N fois le budget voulu (#29). Le
# chef ne lance plus rien une fois un plafond atteint, et chaque nouvel ouvrier
# part avec ce qui RESTE.
# shortcut: des ouvriers déjà en vol peuvent ensemble dépasser ce reste, d'au
# plus (N-1) fois lui ; un partage exact demanderait un compteur commun lu par
# les ouvriers à chaque tour.
campaign_budget() {   # → 0 et WORKER_CAPS, ou 1 et BUDGET_STOP/BUDGET_REASON
  local usage spent tok left wl
  WORKER_CAPS=""
  usage="$(campaign_usage)"; spent="${usage%% *}"; tok="$(printf '%s' "$usage" | cut -d' ' -f2)"
  if awk -v m="${MAX_COST:-0}" 'BEGIN{exit !(m+0>0)}'; then
    left="$(awk -v m="$MAX_COST" -v s="$spent" 'BEGIN{printf "%.2f", m-s}')"
    if awk -v l="$left" 'BEGIN{exit !(l<=0)}'; then
      BUDGET_STOP=10; BUDGET_REASON="campaign cost cap reached: $spent \$ ≥ $MAX_COST \$ (MAX_COST, all workers together)"; return 1
    fi
    WORKER_CAPS="MAX_COST=$left"
  fi
  if awk -v m="${MAX_TOKENS:-0}" 'BEGIN{exit !(m+0>0)}'; then
    left=$(( MAX_TOKENS - tok ))
    if [ "$left" -le 0 ]; then
      BUDGET_STOP=13; BUDGET_REASON="campaign token cap reached: $tok ≥ $MAX_TOKENS (MAX_TOKENS, all workers together)"; return 1
    fi
    WORKER_CAPS="$WORKER_CAPS MAX_TOKENS=$left"
  fi
  if awk -v m="${MAX_WALL_MINUTES:-0}" 'BEGIN{exit !(m+0>0)}'; then
    wl="$(awk -v m="$MAX_WALL_MINUTES" -v e="$(( $(date +%s) - PAR_STARTED ))" 'BEGIN{printf "%.2f", m - e/60}')"
    if awk -v l="$wl" 'BEGIN{exit !(l<=0)}'; then
      BUDGET_STOP=14; BUDGET_REASON="campaign duration cap reached: $MAX_WALL_MINUTES min (MAX_WALL_MINUTES, all workers together)"; return 1
    fi
    WORKER_CAPS="$WORKER_CAPS MAX_WALL_MINUTES=$wl"
  fi
  return 0
}

# ── Vérification d'intégration : le miroir de tests_pass (loop.sh) ──────────
# Même contrat : crochets du projet d'abord (STOP_APP, project_preverify), le
# shell de la suite ATTESTE lui-même sa fin (issue #25, via verify_script
# extrait), journal conservé, un rouge se rejoue une fois avant de compter.
par_verify() {   # $1 = étiquette
  bounded_run "$PREFLIGHT_TIMEOUT" bash -c "${STOP_APP:-true}" >/dev/null 2>&1
  if [ "$(type -t project_preverify)" = function ]; then
    bounded_run "$VERIFY_TIMEOUT" project_preverify >/dev/null 2>&1
  fi
  local attest rc got
  attest="$PDIR/verify-attest.$$"
  rm -f "$attest"
  {
    printf '\n═══ %s · %s ═══\n' "$(date '+%Y-%m-%d %H:%M:%S')" "${1:-integration}"
    export HARNESS_VERIFY_ATTEST="$attest"
    bounded_run "$VERIFY_TIMEOUT" bash -c "$(verify_script "$TEST_CMD")"
  } >> "$PDIR/verify.log" 2>&1
  rc=$?
  got="$(head -1 "$attest" 2>/dev/null | tr -d '\r\n ')"
  rm -f "$attest"
  # Un arrêt NON CONFIRMÉ pendant la vérification (chien de garde refusé) :
  # des processus écrivent peut-être encore — on gèle tout, comme loop.sh.
  if [ -f "$H/logs/stop-unconfirmed" ]; then
    say "❌ process stop not confirmed during \"$1\" — inspect $H/logs/stop-unconfirmed; if a merge is in progress: git merge --abort after inspection, then ./$H/loop.sh --confirm-stopped"
    exit 18
  fi
  [ "$rc" -eq 0 ] || return "$rc"
  if [ "$got" != 0 ]; then
    say "⚠ verification returned 0 WITHOUT an end attestation ($1) — green refused (see loop.sh)"
    return 1
  fi
  return 0
}
# Même validation et même annonce du coût que verify_suite (loop.sh, #30) : sans
# elles, `1+1` faisait 0 rejeu sans le dire et `08` était refusé (issue #34). Pas
# de note VERIFY : le chef n'écrit pas dans turns.tsv, son journal est parallel.log.
par_suite() {   # $1 = contexte — rejeu d'un rouge, comme verify_suite
  local n="$VERIFY_RETRIES" i=1 t0
  case "$n" in ''|*[!0-9]*|????*) say "⚠ VERIFY_RETRIES=\"$n\" is not an integer from 0 to 999: no re-run"; n=0 ;; esac
  n=$((10#$n))
  say "… verification ($1) — full re-run(s) if red: $n"
  while :; do
    t0="$(date +%s)"
    if par_verify "$1 · run $i"; then
      [ "$i" -gt 1 ] && say "⚠ FLAKE: suite red on run $((i-1)), green on run $i ($1) — keep an eye on the health of the test suite"
      return 0
    fi
    [ "$i" -gt "$n" ] && break
    say "⚠ suite red (run $i, $(( $(date +%s) - t0 )) s) — re-runs left: $((n - i + 1)), re-run $i/$n started: a flake does not survive two runs"
    [ "$i" -eq 1 ] && say "   long suite or reproducible failure? VERIFY_RETRIES=0 (project.sh) skips this full re-run — log: $PDIR/verify.log"
    i=$((i + 1))
  done
  say "   test suite output (run $i red in $(( $(date +%s) - t0 )) s, no re-run left): $PDIR/verify.log"
  return 1
}

# ── Sous-commandes sans verrou ──────────────────────────────────────────────
case "${1:-}" in
  --status)
    echo "parallel run — $PROJECT_NAME ($(cur_branch))"
    if [ -d "$PDIR/tasks" ]; then
      for p in "$PDIR"/tasks/*; do
        [ -f "$p" ] || continue
        id="$(basename "$p")"
        printf '  [%s] %s' "$id" "$(trec_get "$id" status)"
        [ -n "$(trec_get "$id" replays)" ] && [ "$(trec_get "$id" replays)" != 0 ] \
          && printf ' (retried %s time(s))' "$(trec_get "$id" replays)"
        printf '\n'
      done
    else
      echo "  no parallel run in progress"
    fi
    echo "  tasks: $(todo_done)/$(todo_count) ticked · eligible now: $(eligible_ids | tr '\n' ' ')"
    exit 0 ;;
  --stop)
    [ -d "$H/.lock" ] || die "no coordinator running (no $H/.lock)"
    mkdir -p "$PDIR" 2>/dev/null; touch "$PDIR/stop"
    touch "$H/.lock/stop" 2>/dev/null
    echo "✔ stop requested: workers finish their turn, nothing more will be integrated"
    exit 0 ;;
  --clean)
    [ -d "$H/.lock" ] && die "a coordinator or a loop is running ($H/.lock present) — stop it first"
    if [ -d "$PDIR/tasks" ]; then
      for p in "$PDIR"/tasks/*; do
        [ -f "$p" ] || continue
        id="$(basename "$p")"; wt="$(trec_get "$id" wt)"; br="$(trec_get "$id" branch)"
        pid="$(trec_get "$id" pid)"
        [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && die "the worker of [$id] (pid $pid) is still alive — stop it before --clean"
        [ -n "$wt" ] && [ -f "$wt/$H/logs/stop-unconfirmed" ] \
          && die "the worktree of [$id] carries an UNCONFIRMED stop ($wt/$H/logs/stop-unconfirmed): check that its PIDs are dead, remove the marker, then --clean"
        [ -n "$wt" ] && [ -d "$wt" ] && { keep_worker_logs "$id" "$wt"; git worktree remove --force "$wt" >/dev/null 2>&1; }
        [ -n "$br" ] && git branch -D "$br" >/dev/null 2>&1
        rm -f "$p"
      done
    fi
    git worktree prune >/dev/null 2>&1
    rm -f "$PDIR"/replay-*.diff "$PDIR/stop" 2>/dev/null
    echo "✔ parallel worktrees cleaned (worktrees, branches, state)"
    exit 0 ;;
esac

# ── Lancement : N obligatoire, préflight, verrou ────────────────────────────
N="${1:-}"; CHECK_ONLY=0
# `--check` avant ou après N : `--check 2` était une erreur d'usage (#30).
if [ "$N" = --check ]; then CHECK_ONLY=1; N="${2:-}"
elif [ "${2:-}" = --check ]; then CHECK_ONLY=1; fi
case "$N" in
  ''|*[!0-9]*) die "usage: ./$H/parallel.sh N [--check] | --status | --stop | --clean (N = number of workers)" ;;
esac
[ "$N" -ge 1 ] || die "N must be at least 1"
if [ "$N" -gt "$PARALLEL_MAX" ]; then
  say "⚠ N=$N capped at PARALLEL_MAX=$PARALLEL_MAX (can be raised in project.sh)"
  N="$PARALLEL_MAX"
fi

[ -n "$TEST_CMD" ] || die "TEST_CMD empty in $H/project.sh: without a test suite, nothing can be verified"
# Les capacités du projet (cf. loop.sh) ne sont tenues que par la boucle seule :
# ici, la clé resterait dans l'environnement du coordinateur, la suite intégrée
# ignorerait TEST_CMD_FROM, et N piles Docker se disputeraient les mêmes ports.
if [ -n "${ALLOWED_HOSTS:-}${PAID_API_TASKS:-}${BLOCKERS_SECTION:-}" ] || [ "${DOCKER_MODE:-off}" != off ] \
   || [ -n "${TEST_CMD_FROM[*]+x}" ]; then
  die "project capabilities (ALLOWED_HOSTS, DOCKER_MODE, PAID_API_TASKS, BLOCKERS_SECTION, TEST_CMD_FROM) are not supported by parallel.sh — run the campaign with loop.sh"
fi
# Chaque ouvrier la jouerait à SON COMPLETE, sur une campagne réduite à une tâche.
[ -z "${ACCEPTANCE_CMD:-}" ] || die "ACCEPTANCE_CMD is not supported by parallel.sh: each worker would run it on its one-task campaign — unset it here, then run loop.sh once the parallel run is COMPLETE"
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "not a git repository"
git worktree list >/dev/null 2>&1 || die "\"git worktree\" unavailable (git too old?)"
BRANCH0="$(cur_branch)"
[ "$BRANCH0" != "(detached)" ] || die "detached HEAD: integration requires a branch"
git rev-parse -q --verify MERGE_HEAD >/dev/null 2>&1 && die "a merge is in progress (MERGE_HEAD) — finish or abort it first"
dirty && die "the work tree is dirty — commit or stash before starting the parallel run"
ROOT_BASE="$(basename "$PWD")"
PARENT_DIR="$(cd .. && pwd)"

# Une case sans identifiant serait INVISIBLE pour l'ordonnanceur : la barrière
# qu'elle pose dans l'ordre contractuel disparaîtrait en silence. On refuse le
# TODO, on ne le raccourcit pas.
no_id="$(awk '/^[[:space:]]*-[[:space:]]*\[ \]/ { if (!match($0, /\[[A-Za-z][A-Za-z]?[A-Za-z]?[0-9]+[A-Za-z0-9.-]*\]/)) c++ } END { print c+0 }' "$H/TODO.md")"
[ "$no_id" -eq 0 ] || die "$no_id unticked task(s) WITHOUT an identifier [Tn] in $H/TODO.md — the coordinator schedules by identifier, every task must carry one"

# Le sceau de l'objectif gelé (posé par loop.sh) vaut aussi pour le chef : un
# fichier gelé modifié ENTRE deux sessions ne doit pas passer parce que c'est
# parallel.sh qui a ouvert la porte.
if command -v sha256sum >/dev/null 2>&1; then sha256() { sha256sum "$@"; }
elif command -v shasum >/dev/null 2>&1; then sha256() { shasum -a 256 "$@"; }
else sha256() { echo "sha256-indisponible"; }
fi
if [ -n "$PROTECTED_FILES" ] && [ -s "$H/logs/gel.sha" ]; then
  # shellcheck disable=SC2086 — découpage sur les espaces voulu (cf. loop.sh)
  PROT_NOW="$(sha256 $PROTECTED_FILES 2>/dev/null | sha256 | cut -d' ' -f1)"
  PROT_OLD="$(sed -n 's/^sha=//p' "$H/logs/gel.sha" | head -1 | tr -d '\r')"
  if [ -n "$PROT_OLD" ] && [ "$PROT_NOW" != "$PROT_OLD" ]; then
    die "FROZEN objective modified between two sessions ($PROTECTED_FILES) — restore it, or re-seal it deliberately: rm $H/logs/gel.sha (see loop.sh)" 2
  fi
fi

if [ "$CHECK_ONLY" -eq 1 ]; then
  echo "✔ parallel preflight: branch \"$BRANCH0\", clean tree, git worktree ok"
  echo "  eligible now: $(eligible_ids | tr '\n' ' ')"
  echo "  (the FULL preflight of each worker is run by its loop.sh)"
  exit 0
fi

# Le MÊME verrou que la boucle : un seul acteur par dossier de travail, que ce
# soit un loop.sh ou un chef. Les ouvriers, eux, verrouillent leur worktree.
mkdir "$H/.lock" 2>/dev/null || die "loop or coordinator already running ($H/.lock present) — \"./$H/loop.sh --stop\", or remove an orphaned lock: rm -r $H/.lock"
printf '*\n' > "$H/.lock/.gitignore"
{
  printf 'pid=%s\nmode=parallel\n' "$$"
  printf 'depuis=%s\nbranche=%s\nrepertoire=%s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$BRANCH0" "$PWD"
} > "$H/.lock/info"
mkdir -p "$PDIR/tasks"
printf '*\n' > "$H/logs/.gitignore" 2>/dev/null
rm -f "$PDIR/stop"

PAR_STARTED="$(date +%s)"; PAR_STARTED_TS="$(date '+%Y-%m-%d %H:%M:%S')"
SESSION="$(date '+%m%d-%H%M')"   # même forme que loop.sh : passée au crochet de fin
BUDGET_STOP=0; BUDGET_REASON=""; WORKER_CAPS=""
STOPPING=0
# Le crochet de fin une seule fois, ici : les ouvriers le taisent (HARNESS_NO_ON_EXIT).
on_exit() {
  local rc=$? phase=failed
  trap '' INT TERM   # cf. loop.sh : un signal pendant le ménage sauterait le verrou
  case "$rc" in
    0) phase=stopped; [ "$(tr -d '[:space:]' < "$H/status.txt" 2>/dev/null)" = COMPLETE ] && phase=completed ;;
    130) phase=stopped ;;
  esac
  on_exit_hook "$PDIR/parallel.log" "$rc" "$phase" "${PAR_REASON:-parallel run $phase}"
  rm -rf "$H/.lock" 2>/dev/null
}
on_signal() {
  # Premier signal : arrêt PROPRE (les ouvriers finissent leur tour, l'état
  # reste reprenable). Second signal : on n'insiste pas, mais on ne laisse pas
  # d'ouvriers orphelins non plus.
  if [ "$STOPPING" -eq 0 ]; then STOPPING=1; touch "$PDIR/stop" 2>/dev/null
  else
    local id pid
    for id in $(running_ids); do
      pid="$(trec_get "$id" pid)"
      [ -n "$pid" ] && { stop_agent_tree "$pid" TERM \
        || printf '⚠ UNCONFIRMED stop of worker %s (pid %s) — check its processes by hand\n' "$id" "$pid" >&2; }
    done
    exit 130
  fi
}
trap on_exit EXIT
trap on_signal INT TERM

printf '\n═══ parallel run · %s · %s ═══\n' "$PROJECT_NAME" "$(date '+%Y-%m-%d %H:%M:%S')" >> "$PDIR/parallel.log"
say "▶ coordinator — at most $N worker(s), branch \"$BRANCH0\", $(todo_done)/$(todo_count) task(s) ticked"

TODO_DECL="$(tests_declarations < "$H/TODO.md")"
tests_allowance_for() { [ -n "$1" ] && printf '%s\n' "$TODO_DECL" | awk -v id="$1" '$1 == id {print $2; exit}'; return 0; }

# ── Un ouvrier part : worktree + branche + campagne réduite + loop.sh ───────
launch_worker() {   # $1 = id, $2 = worktree, $3 = slug — lance loop.sh et enregistre
  # `launching` AVANT le fork : un chef tué entre les deux ne doit pas faire
  # croire à la reprise que « rien n'a tourné » (revue croisée, tour 2).
  trec_set "$1" status launching
  # L'ouvrier hérite de l'environnement (MODEL, AGENT_BIN, AUDIT…) ; seul le
  # plafond de tours est le sien. Sa sortie vit HORS de son dépôt : dedans,
  # elle salirait l'arbre à chaque tour (piège documenté au banc).
  (
    # shellcheck disable=SC2086 — WORKER_CAPS : des paires clé=valeur sans espace
    cd "$2" && env HARNESS_NO_ON_EXIT=1 MAX_TURNS="$WORKER_MAX_TURNS" $WORKER_CAPS bash "./$H/loop.sh" \
      > "$PDIR/worker-$3.out" 2>&1
    printf '%s\n' "$?" > "$PDIR/worker-$3.rc"
  ) &
  trec_set "$1" pid "$!"
  trec_set "$1" status running
}
spawn_task() {   # $1 = id — chantier neuf, ou RELANCE d'un worktree interrompu
  local id="$1" slug wt br line replays note wl wlpid camp
  camp="$(campaign_name)"; camp="${camp:-$PROJECT_NAME}"
  slug="$(printf '%s' "$id" | tr 'A-Z' 'a-z' | tr -cd 'a-z0-9.-')"
  [ -n "$slug" ] || { say "⚠ [$id]: identifier cannot be turned into a branch name — skipped"; return 1; }
  wt="$PARENT_DIR/$ROOT_BASE-par-$slug"
  br="par/$slug"

  # Un worktree encore debout avec sa branche : un arrêt (--stop, pause, Ctrl-C)
  # l'a laissé en plein chantier. On RELANCE loop.sh dedans — il sait reprendre
  # un chantier ouvert (sauvetage, case décochée), c'est son métier. Le budget
  # de rejeu n'est pas touché : s'arrêter n'est pas échouer.
  if [ "$(trec_get "$id" status)" = interrupted ] && [ -d "$wt" ] \
     && git rev-parse -q --verify "refs/heads/$br" >/dev/null 2>&1; then
    wl="$wt/$H/.lock"
    if [ -d "$wl" ]; then
      # Le PID du chef de boucle ET celui de son agent (.lock/agent) : un
      # propriétaire de verrou mort ne prouve pas la mort de ses descendants
      # (revue croisée, tour 2). Un des deux vit ⇒ on ne touche à rien.
      for wlpid in "$(sed -n 's/^pid=//p' "$wl/info" 2>/dev/null | head -1 | tr -d '\r')" \
                   "$(sed -n 's/^pid=//p' "$wl/agent" 2>/dev/null | head -1 | tr -d '\r')"; do
        if [ -n "$wlpid" ] && kill -0 "$wlpid" 2>/dev/null; then
          say "⚠ [$id]: a process from the previous turn (pid $wlpid) is still alive — relaunch postponed"
          return 1
        fi
      done
      rm -rf "$wl"   # verrou orphelin (et son éventuel .lock/stop) : levé par le chef
    fi
    launch_worker "$id" "$wt" "$slug"
    say "⇢ [$id] restarts in its existing worktree ($(basename "$wt"))"
    return 0
  fi

  [ -e "$wt" ] && die "the worktree $wt already exists — interrupted parallel run? \"./$H/parallel.sh --status\", then --clean if it is dead" 1
  git rev-parse -q --verify "refs/heads/$br" >/dev/null 2>&1 \
    && die "the branch $br already exists — leftover of an interrupted parallel run? \"./$H/parallel.sh --clean\"" 1
  line="$(todo_line_for "$id")"
  [ -n "$line" ] || { say "⚠ [$id]: task not found in $H/TODO.md — skipped"; return 1; }

  # L'enregistrement AVANT la création : si le chef meurt entre les deux, le
  # worktree n'est jamais orphelin — --clean le connaît déjà.
  replays="$(trec_get "$id" replays)"; : "${replays:=0}"
  trec_set "$id" status preparing
  trec_set "$id" wt "$wt"
  trec_set "$id" branch "$br"
  trec_set "$id" slug "$slug"
  trec_set "$id" replays "$replays"
  git worktree add -q -b "$br" "$wt" HEAD >/dev/null 2>&1 || die "git worktree add failed for [$id] ($wt)" 1
  trec_set "$id" base "$(head_sha)"

  note=""
  mkdir -p "$wt/$H/logs"; printf '*\n' > "$wt/$H/logs/.gitignore"
  if [ "$replays" -gt 0 ] && [ -f "$PDIR/replay-$id.diff" ]; then
    cp "$PDIR/replay-$id.diff" "$wt/$H/logs/replay.diff"
    note=" (REPRISE : un premier essai, fait sur une base plus ancienne, a échoué à l'intégration — son diff est dans $H/logs/replay.diff, à titre d'INDICE ; la base a changé, adapte au lieu de rejouer aveuglément)"
  fi
  # La campagne réduite : UNE case, sans le marqueur [P] (l'ouvrier n'a pas de
  # lot), et la consigne de son périmètre. Commitée : un arbre sale au départ
  # déclencherait le sauvetage de loop.sh à tort.
  {
    # Le titre nomme la VRAIE campagne : l'ouvrier la relit (campaign_name) et
    # exige que SPEC.md la cite. Le nom du dossier faisait crier chaque ouvrier (#30).
    printf '# TODO — chantier parallèle « %s » (campagne « %s », dispatch par parallel.sh)\n\n' "$id" "$camp"
    printf '> Ce worktree ne porte QU'"'"'UNE tâche de la campagne. Fais-la, coche-la, écris\n'
    printf '> COMPLETE dans status.txt : l'"'"'intégration et le reste de la campagne\n'
    printf '> appartiennent au chef de chantier. Ne prends aucune autre initiative.\n'
    printf '> Les critères de SPEC.md qui portent sur d'"'"'AUTRES tâches ne te concernent\n'
    printf '> pas : COMPLETE dès que TA tâche est faite et la suite verte.\n\n'
    printf '%s%s\n' "$(printf '%s' "$line" | sed 's/\[P\]//')" "$note"
  } > "$wt/$H/TODO.md"
  echo IN_PROGRESS > "$wt/$H/status.txt"
  ( cd "$wt" && git add "$H/TODO.md" "$H/status.txt" >/dev/null 2>&1 \
      && git commit -q -m "$COMMIT_PREFIX: parallel task [$id] — campaign reduced to one task" >/dev/null 2>&1 ) \
    || die "cannot commit the reduced campaign of [$id] in $wt (hook?)" 1

  launch_worker "$id" "$wt" "$slug"
  say "⇢ [$id] started: worktree $(basename "$wt"), branch $br, base $(git rev-parse --short HEAD)"
  return 0
}

# ── Échec d'une tâche : rejouer une fois, puis s'arrêter en criant ──────────
task_failed() {   # $1 = id, $2 = motif ; le worktree/branche existent encore
  local id="$1" why="$2" wt br base replays
  wt="$(trec_get "$id" wt)"; br="$(trec_get "$id" branch)"; base="$(trec_get "$id" base)"
  replays="$(trec_get "$id" replays)"; : "${replays:=0}"
  if [ "$replays" -ge "$PAR_REPLAY_MAX" ]; then
    trec_set "$id" status failed
    say "✘ [$id] still fails after $replays retries: $why"
    say "   worktree KEPT for inspection: $wt (branch $br)"
    say "   once resolved: \"./$H/parallel.sh --clean\", then relaunch"
    FATAL_TASK="$id"
    return 0
  fi
  # L'indice pour le rejeu : ce que l'ouvrier avait produit, campagne exclue.
  git diff "$base".."$br" -- . ":(exclude)$H" > "$PDIR/replay-$id.diff" 2>/dev/null
  keep_worker_logs "$id" "$wt"
  git worktree remove --force "$wt" >/dev/null 2>&1
  git branch -D "$br" >/dev/null 2>&1
  trec_set "$id" status pending
  trec_set "$id" replays "$((replays + 1))"
  trec_set "$id" pid ""
  say "↻ [$id] back in the queue (retry $((replays + 1))/$PAR_REPLAY_MAX): $why"
  return 0
}

# ── L'intégration : un merge, la suite complète, un commit — ou rien ────────
CAMPAIGN_FILES="TODO.md PROGRESS.md status.txt BUGS.md DECISIONS.md"
LAST_VERIFIED_SHA=""
# La suite jouée pendant un essai d'intégration peut CRÉER des fichiers non
# suivis (artefacts de build) ; merge --abort ne les connaît pas, et ils
# feraient mourir l'intégration suivante sur « arbre sale ». Purge CIBLÉE par
# différence de photographies — jamais un git clean large.
# core.quotepath=false : sans lui, git CITE les noms non-ASCII
# ("rapport-\303\251.txt") et le rm recevrait la citation littérale.
untracked_snap() { git -c core.quotepath=false ls-files --others --exclude-standard 2>/dev/null > "$PDIR/untracked.before"; }
untracked_purge() {
  git -c core.quotepath=false ls-files --others --exclude-standard 2>/dev/null | while IFS= read -r nf; do
    [ -n "$nf" ] || continue
    grep -qxF "$nf" "$PDIR/untracked.before" 2>/dev/null || rm -f "$nf"
  done
  rm -f "$PDIR/untracked.before"
}
rollback_merge() {
  # Un arrêt NON CONFIRMÉ (chien de garde refusé pendant la suite ou la
  # découverte) : on ne défait RIEN pendant que des processus écrivent
  # peut-être — tout gèle, merge compris, pour inspection (cf. loop.sh).
  if [ -f "$H/logs/stop-unconfirmed" ]; then
    say "❌ process stop not confirmed — merge KEPT for inspection ($H/logs/stop-unconfirmed); once resolved: git merge --abort, then ./$H/loop.sh --confirm-stopped"
    exit 18
  fi
  git merge --abort >/dev/null 2>&1 || git reset --hard -q HEAD >/dev/null 2>&1
  untracked_purge
}
integrate_task() {   # $1 = id — 0 intégré, 1 renvoyé en file/échec
  local id="$1" wt br base n allow conflicts c camp_only f add subject
  wt="$(trec_get "$id" wt)"; br="$(trec_get "$id" branch)"; base="$(trec_get "$id" base)"
  [ "$(cur_branch)" = "$BRANCH0" ] || die "the branch changed under the coordinator (\"$BRANCH0\" → \"$(cur_branch)\") — another session in this directory?" 12
  dirty && die "the integration tree is dirty when merging [$id] — is someone else writing here?" 12
  say "⇣ integration [$id] (branch $br)"
  untracked_snap

  if ! git merge --no-ff --no-commit "$br" >> "$PDIR/parallel.log" 2>&1; then
    conflicts="$(git diff --name-only --diff-filter=U 2>/dev/null)"
    # Des conflits SEULEMENT sur les fichiers de campagne ne condamnent pas la
    # tâche : c'est le chef qui tient la campagne, sa version l'emporte.
    camp_only=1
    for c in $conflicts; do
      case "$c" in
        "$H"/TODO.md|"$H"/PROGRESS.md|"$H"/status.txt|"$H"/BUGS.md|"$H"/DECISIONS.md) ;;
        *) camp_only=0 ;;
      esac
    done
    if [ "$camp_only" -eq 1 ] && [ -n "$conflicts" ]; then
      for c in $conflicts; do
        git checkout --ours -- "$c" 2>/dev/null && git add -- "$c" && continue
        rollback_merge
        task_failed "$id" "cannot resolve the campaign conflict ($c)"
        return 1
      done
    else
      rollback_merge
      task_failed "$id" "merge conflict outside the campaign: $(printf '%s' "$conflicts" | tr '\n' ' ')"
      return 1
    fi
  fi

  # La campagne de l'ouvrier (TODO réduit, status COMPLETE…) ne voyage pas :
  # NOS fichiers, toujours — le chef coche et journalise lui-même plus bas.
  for f in $CAMPAIGN_FILES; do
    if git cat-file -e "HEAD:$H/$f" 2>/dev/null; then
      git checkout -q HEAD -- "$H/$f" 2>/dev/null || {
        rollback_merge; task_failed "$id" "cannot restore $H/$f"; return 1; }
    else
      git rm -q --cached -- "$H/$f" >/dev/null 2>&1; rm -f "$H/$f"
    fi
  done
  # Les fichiers GELÉS ne bougent pas, même par merge.
  for f in $PROTECTED_FILES; do
    if ! git diff --cached --quiet HEAD -- "$f" 2>/dev/null; then
      rollback_merge
      task_failed "$id" "the worker modified a frozen file ($f)"
      return 1
    fi
  done

  if ! par_suite "integration [$id]"; then
    rollback_merge
    task_failed "$id" "suite RED after merge on the up-to-date base"
    return 1
  fi
  if [ -n "$COLLECT_CMD" ]; then
    n="$(test_count)" || {
      rollback_merge
      task_failed "$id" "test discovery broken after merge"
      return 1
    }
    allow="$(tests_allowance_for "$id")"; : "${allow:=0}"
    if [ "$n" -lt "$((TESTS_CUR - allow))" ]; then
      rollback_merge
      task_failed "$id" "the test count drops ($TESTS_CUR → $n) without a sufficient [tests:-N] declaration"
      return 1
    fi
  fi

  # La purge des artefacts de la suite AVANT le `git add -A` : après, ils
  # partiraient DANS le commit de merge (relevé par la revue croisée).
  untracked_purge
  # La récolte : ce que l'ouvrier a AJOUTÉ aux journaux de campagne rejoint les
  # nôtres (lignes ajoutées seulement — les journaux sont append-only).
  for f in PROGRESS.md BUGS.md DECISIONS.md; do
    add="$(git diff "$base".."$br" -- "$H/$f" 2>/dev/null | sed -n '/^+++/d; s/^+//p')"
    [ -n "$add" ] && printf '%s\n' "$add" >> "$H/$f"
  done
  tick_task "$id"
  # Pas d'apostrophe dans un ${var:-…} entre guillemets : piège documenté en
  # tête de loop.sh (le parseur y ouvre une citation), payé ici aussi.
  # Le dernier commit QUI TOUCHE AU CODE : le tout dernier est souvent le
  # statut COMPLETE de l'ouvrier, qui nommait l'intégration à sa place (#30).
  subject="$(git log -1 --format=%s "$base".."$br" -- . ":(exclude)$H" 2>/dev/null | head -1)"
  [ -n "$subject" ] || subject="$(git log -1 --format=%s "$br" -- 2>/dev/null | head -1)"
  [ -n "$subject" ] || subject="branch work"
  git add -A >/dev/null 2>&1
  if ! git commit -q -m "$COMMIT_PREFIX: integrate [$id] — suite green$( [ -n "$COLLECT_CMD" ] && printf ', %s test(s)' "$n" ) ($subject)" >/dev/null 2>&1; then
    die "the integration commit of [$id] was refused (hook? git config?) — worktree kept: $wt" 12
  fi
  # Le commit d'abord, le ménage ensuite : interrompu ICI, l'état se reconnaît
  # à la reprise (la branche est déjà un ancêtre de HEAD).
  if [ -n "$COLLECT_CMD" ]; then
    TESTS_CUR="$n"; printf '%s\n' "$n" > "$H/logs/tests.count"
  fi
  LAST_VERIFIED_SHA="$(head_sha)"
  trec_set "$id" status integrated
  trec_set "$id" pid ""
  keep_worker_logs "$id" "$wt"
  git worktree remove --force "$wt" >/dev/null 2>&1 || say "⚠ worktree $wt not removed (locked file?) — \"./$H/parallel.sh --clean\" later"
  git branch -D "$br" >/dev/null 2>&1
  rm -f "$PDIR/replay-$id.diff"
  say "✔ [$id] integrated: $(git log -1 --oneline)"
  return 0
}
# La branche d'un ouvrier DÉJÀ ancêtre de HEAD : le merge a été commité, seul
# le ménage manquait (chef interrompu entre les deux). On finit le ménage, on
# ne rejoue rien.
finalize_merged() {   # $1 = id
  local wt br
  wt="$(trec_get "$1" wt)"; br="$(trec_get "$1" branch)"
  say "✔ [$1] was already integrated (merge committed before the interruption) — cleaning up"
  trec_set "$1" status integrated
  trec_set "$1" pid ""
  [ -n "$wt" ] && [ -d "$wt" ] && { keep_worker_logs "$1" "$wt"; git worktree remove --force "$wt" >/dev/null 2>&1; }
  [ -n "$br" ] && git branch -D "$br" >/dev/null 2>&1
  rm -f "$PDIR/replay-$1.diff" "$PDIR/worker-$(trec_get "$1" slug).rc"
}

# ── Reprise d'un chantier interrompu : l'état est sur disque ────────────────
FATAL_TASK=""
for p in "$PDIR"/tasks/*; do
  [ -f "$p" ] || continue
  id="$(basename "$p")"
  st="$(trec_get "$id" status)"
  case "$st" in
    running|stopped|interrupted)
      pid="$(trec_get "$id" pid)"
      if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        die "a worker of [$id] (pid $pid) is still running — previous coordinator not stopped cleanly? wait for it or stop it" 1
      fi
      # Merge déjà commité avant l'interruption ? Sa branche est un ancêtre de
      # HEAD — on finit le ménage, on ne rejoue surtout pas la tâche.
      br="$(trec_get "$id" branch)"
      if [ -n "$br" ] && git rev-parse -q --verify "refs/heads/$br" >/dev/null 2>&1 \
         && git merge-base --is-ancestor "$br" HEAD 2>/dev/null; then
        finalize_merged "$id"
        continue
      fi
      # Chef parti, ouvrier fini : son rc dira son sort au premier tour de
      # boucle. Sans rc (arrêt brutal), le worktree est RELANCÉ tel quel —
      # loop.sh sait reprendre un chantier ouvert, c'est son métier.
      if [ -f "$PDIR/worker-$(trec_get "$id" slug).rc" ]; then
        trec_set "$id" status running
      else
        say "↻ [$id]: worker gone without an exit code (hard stop?) — its worktree will be relaunched"
        [ -d "$(trec_get "$id" wt)/$H/.lock" ] \
          && say "  ⚠ its lock was left behind: check that no process of the interrupted turn is still writing ($(trec_get "$id" wt))"
        trec_set "$id" status interrupted
        trec_set "$id" pid ""
      fi ;;
    preparing|launching)
      # Chef mort pendant la préparation ou le lancement. « Rien n'a tourné »
      # ne se DÉCRÈTE pas : un loop.sh a pu partir sans que le chef ait noté
      # son PID. Preuve d'activité = son verrou ou un rc ; dans le doute, un
      # délai de grâce, puis on retraite comme un arrêt brutal — jamais une
      # suppression sous un ouvrier vivant (revue croisée, tour 2).
      wt="$(trec_get "$id" wt)"; br="$(trec_get "$id" branch)"
      if [ -f "$PDIR/worker-$(trec_get "$id" slug).rc" ]; then
        trec_set "$id" status running
      elif [ -n "$wt" ] && [ -d "$wt/$H/.lock" ]; then
        say "↻ [$id]: launch interrupted, a loop.sh had started — worktree kept, relaunching"
        trec_set "$id" status interrupted; trec_set "$id" pid ""
      elif [ "$st" = launching ] && [ -n "$wt" ] && [ -d "$wt" ]; then
        sleep 5   # le loop.sh a peut-être à peine démarré : son verrou apparaît vite
        if [ -d "$wt/$H/.lock" ] || [ -f "$PDIR/worker-$(trec_get "$id" slug).rc" ]; then
          trec_set "$id" status interrupted; trec_set "$id" pid ""
        else
          git worktree remove --force "$wt" >/dev/null 2>&1 || say "⚠ worktree $wt not removed — --clean later"
          [ -n "$br" ] && git branch -D "$br" >/dev/null 2>&1
          trec_set "$id" status pending
          say "↻ [$id]: launch interrupted before any turn — the task restarts from scratch"
        fi
      else
        [ -n "$wt" ] && [ -d "$wt" ] && { git worktree remove --force "$wt" >/dev/null 2>&1 || say "⚠ worktree $wt not removed — --clean later"; }
        [ -n "$br" ] && git branch -D "$br" >/dev/null 2>&1
        trec_set "$id" status pending
        say "↻ [$id]: preparation interrupted — the task restarts from scratch"
      fi ;;
    integrated)
      # Un identifiant repris par une campagne suivante : sa case est de
      # nouveau ouverte, et l'ancien « integrated » la laissait de côté (#29).
      if grep -F "[$id]" "$H/TODO.md" 2>/dev/null | grep >/dev/null -E '^[[:space:]]*-[[:space:]]*\[ \]'; then
        say "↻ [$id]: integrated by an earlier run but open again in TODO.md — treated as a new task"
        rm -f "$p"
      fi ;;
    failed)
      die "the task [$id] FAILED in a previous parallel run — inspect, then \"./$H/parallel.sh --clean\"" 1 ;;
  esac
done
[ -n "$FATAL_TASK" ] && die "task [$FATAL_TASK] failed after retries — see $PDIR/parallel.log" 20

# Le plancher du compte de tests : MESURÉ maintenant, jamais seulement relu —
# un fichier ancien attribuerait à la première tâche intégrée une baisse
# antérieure à son travail. Mesuré APRÈS la reprise : un merge reconnu par
# finalize_merged a pu porter une baisse déclarée [tests:-N] dont le
# tests.count n'avait pas encore été écrit (revue croisée, tour 2).
TESTS_CUR=0
if [ -n "$COLLECT_CMD" ]; then
  TESTS_CUR="$(test_count)" || die "COLLECT_CMD fails: test discovery is broken"
  case "$TESTS_CUR" in ''|*[!0-9]*) TESTS_CUR=0 ;; esac
  if [ -s "$H/logs/tests.count" ]; then
    tests_prev="$(head -1 "$H/logs/tests.count" | tr -d '\r\n\t ')"
    case "$tests_prev" in
      ''|*[!0-9]*) ;;
      *) [ "$TESTS_CUR" -lt "$tests_prev" ] && die "the test count DROPPED since the last verified session ($tests_prev → $TESTS_CUR). Intended? accept it: \"echo $TESTS_CUR > $H/logs/tests.count\", then relaunch" 3 ;;
    esac
  fi
fi

# Le sceau de l'objectif gelé : s'il n'existe pas encore (campagne menée
# uniquement par parallel.sh, sans « loop.sh --check »), le chef le POSE —
# sinon les fichiers gelés ne seraient jamais gardés entre deux sessions.
if [ -n "$PROTECTED_FILES" ] && [ ! -s "$H/logs/gel.sha" ]; then
  # Campagne et liste écrites comme loop.sh les relit : un sceau qui portait
  # PROJECT_NAME passait, pour loop.sh, pour celui d'une AUTRE campagne, et un
  # objectif retouché ensuite était re-scellé au lieu d'arrêter en code 2 (#24).
  # shellcheck disable=SC2086 — découpage sur les espaces voulu
  PROT_NOW="$(sha256 $PROTECTED_FILES 2>/dev/null | sha256 | cut -d' ' -f1)"
  # shellcheck disable=SC2086
  printf 'sha=%s\ncampagne=%s\nfichiers=%s\ndepuis=%s\n' "$PROT_NOW" "$(campaign_name)" "$(echo $PROTECTED_FILES)" "$(date '+%Y-%m-%d %H:%M:%S')" > "$H/logs/gel.sha"
  say "ℹ frozen objective sealed by the coordinator ($PROTECTED_FILES)"
fi

# ── La boucle du chef : arrêt, moisson, intégration, dispatch ───────────────
while :; do
  # 0. L'arrêt d'abord : demandé, il prime sur tout — même sur une intégration
  #    prête. Ce qui est fini garde son rc et se jouera à la reprise.
  if [ -f "$PDIR/stop" ] || [ -f "$H/.lock/stop" ]; then
    say "⏸ stop requested — workers finish their turn, nothing is integrated"
    for id in $(running_ids); do
      wt="$(trec_get "$id" wt)"; pid="$(trec_get "$id" pid)"
      while [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; do
        # Le stop se redépose : au tout début d'un tour, le verrou de
        # l'ouvrier peut ne pas encore exister.
        [ -d "$wt/$H/.lock" ] && touch "$wt/$H/.lock/stop" 2>/dev/null
        sleep 2
      done
      trec_set "$id" status stopped
    done
    say "⏹ parallel run stopped cleanly — state kept, resume: ./$H/parallel.sh $N"
    exit 130
  fi

  # 1. Les ouvriers finis, dans l'ordre d'achèvement — un lot [P] n'a pas
  #    d'ordre interne, c'est sa définition. Un rc=0 ne suffit PAS : la seule
  #    fin heureuse d'une campagne à une tâche est un COMPLETE vérifié ET un
  #    TODO d'ouvrier ENTIÈREMENT coché — loop.sh sort aussi en 0 sur une
  #    pause, AVANT d'avoir validé la revendication : un COMPLETE troué (une
  #    sous-tâche ajoutée non faite) passerait sinon chez le chef, qui
  #    effacerait la sous-tâche en restaurant son TODO (revue croisée, tour 2).
  for id in $(running_ids); do
    stop_wanted && break
    pid="$(trec_get "$id" pid)"; slug="$(trec_get "$id" slug)"
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && continue
    rc="$(head -1 "$PDIR/worker-$slug.rc" 2>/dev/null | tr -d '\r\n ')"
    wt="$(trec_get "$id" wt)"
    case "$rc" in
      0|22)
        # 22 sur un COMPLETE entier : travail vérifié mais pas tout examiné — il
        # s'intègre, et ses tours non examinés remontent au chef (keep_worker_logs).
        wt_open="$(grep -cE '^[[:space:]]*-[[:space:]]*\[ \]' "$wt/$H/TODO.md" 2>/dev/null || true)"
        if [ "$(tr -d '[:space:]' < "$wt/$H/status.txt" 2>/dev/null)" = COMPLETE ] \
           && [ "${wt_open:-1}" -eq 0 ]; then
          integrate_task "$id" || true
        elif [ "$rc" = 22 ]; then
          # Examinateur en panne : relancer l'ouvrier, c'est d'autres tours non examinés.
          say "✘ [$id]: the worker stopped on unavailable reviews (code 22) — worktree kept, relaunched as is at the next run"
          trec_set "$id" status interrupted; trec_set "$id" pid ""
          FATAL_TASK="$id"; FATAL_CODE=22
        else
          say "↻ [$id]: exited with 0 without a full COMPLETE (pause? ${wt_open:-?} open task(s)) — its worktree will be relaunched as is"
          trec_set "$id" status interrupted; trec_set "$id" pid ""
        fi ;;
      130)
        # S'arrêter n'est pas échouer : le chantier reste, le budget de rejeu
        # n'est pas touché, loop.sh reprendra son propre chantier ouvert.
        say "↻ [$id]: worker stopped (130) — its worktree will be relaunched as is"
        trec_set "$id" status interrupted; trec_set "$id" pid "" ;;
      17|18)
        # Marqueurs BLOQUANTS de loop.sh : un examen qui a touché Git, un arrêt
        # non confirmé. Des processus peuvent encore écrire LÀ-BAS : on ne
        # supprime pas ce worktree, on ne le recrée pas au même chemin — un
        # humain inspecte.
        trec_set "$id" status failed; trec_set "$id" pid ""
        say "✘ [$id]: the worker exits with code $rc (loop.sh blocking marker) — worktree KEPT: $wt"
        FATAL_TASK="$id" ;;
      *)
        task_failed "$id" "the worker exits with code ${rc:-unknown} (its output: $PDIR/worker-$slug.out)" ;;
    esac
    rm -f "$PDIR/worker-$slug.rc"
    [ -n "$FATAL_TASK" ] && break
  done
  if [ -n "$FATAL_TASK" ]; then
    say "✘ parallel run stopping on the permanent failure of [$FATAL_TASK] — the other workers finish their turn"
    for id in $(running_ids); do
      wt="$(trec_get "$id" wt)"; pid="$(trec_get "$id" pid)"
      [ -d "$wt/$H/.lock" ] && touch "$wt/$H/.lock/stop" 2>/dev/null
      while [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; do
        [ -d "$wt/$H/.lock" ] && touch "$wt/$H/.lock/stop" 2>/dev/null
        sleep 2
      done
      trec_set "$id" status stopped
    done
    [ "${FATAL_CODE:-}" = 22 ] && die "the reviewer is unavailable ([$FATAL_TASK] stopped on code 22) — fix it, then relaunch: the worktree resumes as is" 22
    die "task [$FATAL_TASK] failed after retries — see $PDIR/parallel.log" 20
  fi

  # 2. Dispatcher ce qui est éligible, dans la limite de N — sauf si un arrêt
  #    vient d'être demandé : rien ne part après la demande.
  dispatched=0; budget_hit=0
  for id in $(eligible_ids); do
    stop_wanted && break
    [ "$(running_count)" -lt "$N" ] || break
    st="$(trec_get "$id" status)"
    case "$st" in preparing|launching|running|integrated|failed) continue ;; esac
    campaign_budget || { budget_hit=1; break; }
    spawn_task "$id" && dispatched=1
  done
  stop_wanted && continue

  # 3. Fini ? Plus de case ouverte et plus d'ouvrier en vol.
  if [ -z "$(eligible_ids)" ] && [ "$(running_count)" -eq 0 ]; then
    break
  fi
  if [ "$budget_hit" -eq 1 ] && [ "$(running_count)" -eq 0 ]; then
    say "ℹ campaign total: $(campaign_totals)"
    die "$BUDGET_REASON — no further worker started; integrated work is kept" "$BUDGET_STOP"
  fi
  if [ "$(running_count)" -eq 0 ] && [ "$dispatched" -eq 0 ]; then
    die "tasks remain open ($(eligible_ids | tr '\n' ' ')) but none can be dispatched — see $PDIR/parallel.log" 1
  fi
  # Un lot en vol : on attend un battement avant de re-moissonner.
  [ "$(running_count)" -gt 0 ] && sleep "$PAR_POLL"
done

# ── La fin de campagne : le chef certifie comme la boucle l'aurait fait ─────
if [ "$(todo_done)" -eq "$(todo_count)" ] && [ "$(todo_count)" -gt 0 ]; then
  # Une revendication ne se signe jamais sur parole : si le HEAD courant n'est
  # pas EXACTEMENT celui de la dernière intégration vérifiée (chantier repris,
  # cases déjà toutes cochées au départ…), la suite se rejoue ici.
  if [ "$(head_sha)" != "$LAST_VERIFIED_SHA" ]; then
    par_suite "final certification" || die "all tasks are ticked but the test suite is RED — COMPLETE refused (output: $PDIR/verify.log)" 1
  fi
  echo COMPLETE > "$H/status.txt"
  # Relancer une campagne DÉJÀ complète ne doit pas mourir sur un commit vide
  # (revue croisée, tour 2) : on ne commite que si status.txt a changé.
  if [ -n "$(git status --porcelain -- "$H/status.txt" 2>/dev/null)" ]; then
    git add "$H/status.txt" >/dev/null 2>&1
    git commit -q -m "$COMMIT_PREFIX: campaign COMPLETE — all tasks integrated and verified" >/dev/null 2>&1 \
      || die "the COMPLETE commit was refused (hook? git config?)" 12
  fi
  say "ℹ campaign total: $(campaign_totals)"
  review_missing_gate
  say "✔ campaign COMPLETE: $(todo_count) task(s) ticked, green suite certified"
  [ -n "${FINISH_HINT:-}" ] && say "ℹ $FINISH_HINT"
else
  say "ℹ parallel run finished: $(todo_done)/$(todo_count) task(s) ticked — the rest waits for the next run"
  say "ℹ campaign total: $(campaign_totals)"
fi
exit 0
