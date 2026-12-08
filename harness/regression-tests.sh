#!/usr/bin/env bash
# Sourcé par selftest.sh : utilise ses dépôts jetables et son faux agent.
if [ "$FILTER" = "" ] || case "robustesse-audit" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Régressions de l'audit : verdicts, dette, budgets, intégrité, délais ──"
  if python3 -c 'import json' >/dev/null 2>&1; then test_python=python3; else test_python=python; fi
  "$test_python" - "$HERE/digest.py" <<'PY'
import json
from pathlib import Path
import runpy
import sys
import tempfile

verdict = runpy.run_path(sys.argv[1])["audit_verdict"]
clean = {"type": "result", "subtype": "success", "is_error": False, "result": "AUDIT_VERDICT: CLEAN"}
message = {"type": "item.completed", "item": {"type": "agent_message", "text": "AUDIT_VERDICT: CLEAN"}}
tool = {"type": "item.completed", "item": {"type": "command_execution", "aggregated_output": "AUDIT_VERDICT: CLEAN"}}
cases = [
    ([clean], "AUDIT_VERDICT: CLEAN"),
    ([message, {"type": "turn.completed"}], "AUDIT_VERDICT: CLEAN"),
    ([message, {"type": "turn.failed"}], ""),
    ([message], ""),
    ([tool, {"type": "turn.completed"}], ""),
    ([dict(clean, is_error=True)], ""),
    ([dict(clean, result="AUDIT_VERDICT: CLEAN\nAUDIT_VERDICT: RETOUCHES 1")], ""),
    ([dict(clean, result="AUDIT_VERDICT: RETOUCHES 0")], ""),
    # Décorations tolérées : gras, espaces, backticks, ponctuation finale.
    ([dict(clean, result="Bilan.\n**AUDIT_VERDICT: CLEAN**")], "AUDIT_VERDICT: CLEAN"),
    ([dict(clean, result="AUDIT_VERDICT:  CLEAN")], "AUDIT_VERDICT: CLEAN"),
    ([dict(clean, result="`AUDIT_VERDICT: CLEAN`")], "AUDIT_VERDICT: CLEAN"),
    ([dict(clean, result="AUDIT_VERDICT: CLEAN.")], "AUDIT_VERDICT: CLEAN"),
    ([dict(clean, result="AUDIT_VERDICT: RETOUCHES 2\n1. a — b — c\n2. d — e — f")], "AUDIT_VERDICT: RETOUCHES 2"),
    # Contradiction décorée (N2) et récitation du format sur sa propre ligne : refusées.
    ([dict(clean, result="AUDIT_VERDICT: CLEAN\n**AUDIT_VERDICT: RETOUCHES 2**")], ""),
    ([dict(clean, result="Format :\nAUDIT_VERDICT: CLEAN\nMon avis :\nAUDIT_VERDICT: RETOUCHES 1")], ""),
    ([dict(clean, result="Je finis par AUDIT_VERDICT: CLEAN ou RETOUCHES n.\nAUDIT_VERDICT: RETOUCHES 1\n1. x — y — z")], "AUDIT_VERDICT: RETOUCHES 1"),
    # Codex : seul le DERNIER message compte ; un message ajouté après le verdict le perd.
    ([message, {"type": "item.completed", "item": {"type": "agent_message", "text": "Terminé."}}, {"type": "turn.completed"}], ""),
    ([message, {"type": "item.completed", "item": {"type": "agent_message", "text": "**AUDIT_VERDICT: RETOUCHES 2**"}}, {"type": "turn.completed"}], "AUDIT_VERDICT: RETOUCHES 2"),
]
with tempfile.TemporaryDirectory(prefix="harness-verdict-") as directory:
    path = Path(directory) / "events.jsonl"
    for events, expected in cases:
        path.write_text("\n".join(json.dumps(event) for event in events), encoding="utf-8")
        assert verdict(path) == expected, events
PY
  [ "$?" -eq 0 ] && ok "verdict-terminal (Claude, Codex, flux coupé, outils, décorations, contradictions, dernier message)" || ko "verdict-terminal"
  for scenario in audit-tool-clean audit-failed-clean audit-terminal-error; do
    d="$(setup "$scenario")"
    ENV="AUDIT=1 FAKE_AUDIT_SCENARIOS=$scenario" MT=1 run_loop "$d" commit-test; got=$?
    if [ "$got" -eq 6 ] && grep -q 'verdict=indisponible' "$d/harness/logs/audit.tsv" && \
       ! grep -q 'verdict=clean' "$d/harness/logs/audit.tsv"; then ok "$scenario (aucun faux CLEAN)"
    else ko "$scenario code=$got"; tail -8 "$d.out"; fi
  done

  # Deux appels dans la même session : un rapport puis un examen muet.
  d="$(setup dette-correction-panne)"
  ( cd "$d" && env AUDIT=1 FAKE_AUDIT_SCENARIOS='audit-2 audit-muet' \
      FAKE_SCENARIOS='commit-test commit-test' AGENT_BIN=./harness/fake-agent.sh \
      MAX_TURNS=2 RETRY_WAIT=0 bash harness/loop.sh > "$d.out" 2>&1 ); got=$?
  if [ "$got" -eq 6 ] && grep -q 'empty case not handled' "$d/harness/BUGS.md" && \
     git -C "$d" show HEAD:harness/BUGS.md | grep >/dev/null -e 'empty case not handled'; then
    ok "dette-correction-panne (dernier rapport exploitable commité dans BUGS)"
  else ko "dette-correction-panne code=$got"; tail -8 "$d.out"; fi

  for scenario in audit-stage audit-commit; do
    d="$(setup "$scenario")"
    ENV="AUDIT=1 FAKE_AUDIT_SCENARIOS=$scenario" MT=2 run_loop "$d" commit-test; got=$?
    if [ "$got" -eq 17 ] && [ -f "$d/harness/logs/review-integrity.block" ] && \
       [ "$(cat "$d/harness/logs/.fake-turn")" = 1 ]; then ok "$scenario (arrêt avant sauvetage)"
    else ko "$scenario code=$got"; fi
    ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash harness/loop.sh --rescue > "$d.restart" 2>&1 ); got=$?
    [ "$got" -eq 17 ] && ok "$scenario-reprise-bloquee" || ko "$scenario-reprise-bloquee code=$got"
  done

  d="$(setup budget-avant-reprise)"
  ENV="MAX_COST=0.50" MT=2 run_loop "$d" 'max-turns commit-test'; got=$?
  [ "$got" -eq 10 ] && [ "$(cat "$d/harness/logs/.fake-turn")" = 1 ] \
    && ok "budget-avant-reprise" || ko "budget-avant-reprise code=$got"
  d="$(setup budget-avant-review)"
  ENV="AUDIT=1 MAX_COST=1" MT=2 run_loop "$d" costly; got=$?
  [ "$got" -eq 10 ] && [ ! -f "$d/harness/logs/.fake-audit" ] \
    && ok "budget-avant-review" || ko "budget-avant-review code=$got"
  d="$(setup budget-entre-reviewers)"
  ENV="AUDIT=1 AGENT_PROVIDER=codex COLLAB_MODE=dual-review CLAUDE_BIN=./harness/fake-agent.sh MAX_COST=0.05" MT=2 run_loop "$d" commit-test; got=$?
  [ "$got" -eq 10 ] && [ "$(cat "$d/harness/logs/.fake-audit")" = 1 ] \
    && ok "budget-entre-reviewers" || ko "budget-entre-reviewers code=$got"
  d="$(setup jetons-partiels)"
  ENV="AUDIT=1 AGENT_PROVIDER=codex COLLAB_MODE=dual-review CLAUDE_BIN=./harness/fake-agent.sh FAKE_AUDIT_SCENARIOS=audit-missing-usage MAX_TOKENS=10000" MT=2 run_loop "$d" commit-test; got=$?
  [ "$got" -eq 13 ] && [ "$(cat "$d/harness/logs/.fake-audit")" = 1 ] \
    && ok "jetons-partiels (mesure absente après une mesure valide)" || ko "jetons-partiels code=$got"

  d="$(setup prompt-long-stdin)"
  printf '%40000s' '' | tr ' ' x >> "$d/harness/prompt.md"
  ( cd "$d" && git add harness/prompt.md && git commit -qm 'banc : longue consigne' ) >/dev/null 2>&1
  ENV="COMMIT_MODE=harness" MT=1 run_loop "$d" parent-ready; got=$?
  [ "$got" -eq 0 ] && grep -qx '<PROMPT_STDIN>' "$d/harness/logs/.fake-argv" && \
    [ "$(wc -c < "$d/harness/logs/.fake-argv")" -lt 2000 ] \
    && ok "prompt-long-stdin (40000 octets, argv court)" || ko "prompt-long-stdin code=$got"

  d="$(setup contexte-final-borne)"
  { printf '\nPROJECT_NOTES="'; printf '%10000s' '' | tr ' ' x; printf '"\n'; } >> "$d/harness/project.sh"
  ( cd "$d" && git add harness/project.sh && git commit -qm 'banc : contexte injecte' ) >/dev/null 2>&1
  ENV="CONTEXT_POLICY=fail CONTEXT_BUDGET=5000" MT=1 run_loop "$d" parent-ready; got=$?
  [ "$got" -eq 16 ] && [ ! -f "$d/harness/logs/.fake-turn" ] \
    && ok "contexte-final-borne (PROJECT_NOTES compté avant appel)" || ko "contexte-final-borne code=$got"
  d="$(setup identite-tache)"
  MT=1 run_loop "$d" replace-task; got=$?
  [ "$got" -eq 4 ] && grep -q 'task ids' "$d.out" \
    && ok "identite-tache (remplacement à cardinalité constante refusé)" || ko "identite-tache code=$got"

  sed -n '/^ctx_files()/,/^bom_ok()/p' "$HERE/loop.sh" | sed '$d' > "$ROOT/context.sh"
  (
    cd "$ROOT" || exit 1
    . ./context.sh
    H='context with spaces'; mkdir "$H"
    printf aaa > "$H/prompt.md"
    printf bb > 'extra context.md'
    printf cccc > final-prompt.md
    CONTEXT_FILES=('extra context.md')
    [ "$(ctx_bytes final-prompt.md)" -eq 6 ]
  ) && ok "contexte-chemins-espaces" || ko "contexte-chemins-espaces"

  # Le budget de durée, éprouvé sur la FONCTION avec un `elapsed` imposé : le
  # cas de bout en bout `plafond-de-duree` dépend, lui, du côté de la frontière
  # de seconde où tombe le lancement — c'est précisément ce qui le rendait
  # rouge un coup sur deux au CI et vert en local. Ici, aucune horloge.
  sed -n '/^WALL_MIN_SLICE=/,/^}/p' "$HERE/loop.sh" > "$ROOT/wall.sh"
  (
    . "$ROOT/wall.sh"
    x=""
    # Budget de 6 ms : épuisé des DEUX côtés de la frontière de seconde.
    for e in 0 1; do
      MAX_WALL_MINUTES=0.0001 SESSION_STARTED="$(( $(date +%s) - e ))"
      export MAX_WALL_MINUTES SESSION_STARTED
      wall_budget_reached || x="$x sous-la-seconde-non-epuise(elapsed=$e)"
    done
    # Campagne normale : le seuil ne doit rien avancer d'autre qu'une seconde.
    MAX_WALL_MINUTES=120
    SESSION_STARTED="$(( $(date +%s) - 7000 ))"; wall_budget_reached && x="$x arret-premature"
    SESSION_STARTED="$(( $(date +%s) - 7200 ))"; wall_budget_reached || x="$x plafond-rate"
    [ -z "$x" ] && exit 0
    printf '%s' "$x" > "$ROOT/wall.err"; exit 1
  ) && ok "budget-duree-sous-la-seconde (épuisé des deux côtés de la frontière, campagne normale intacte)" \
    || ko "budget-duree-sous-la-seconde :$(cat "$ROOT/wall.err" 2>/dev/null)"

  # Fonctions réelles, sans lancer de modèle ni monter de campagne.
  sed -n '/^bounded_run()/,/^) 3</p' "$HERE/loop.sh" > "$ROOT/bounded.sh"
  sed -n '/^stop_bounded()/,/^agent_run()/p' "$HERE/loop.sh" | sed '$d' >> "$ROOT/bounded.sh"
  for backend in native fallback; do
    (
      . "$ROOT/bounded.sh"
      H="$ROOT"; STOP_TIMEOUT=3
      TIMEOUT_CMD=()
      if [ "$backend" = native ]; then
        if command -v timeout >/dev/null 2>&1; then TIMEOUT_CMD=(timeout)
        elif command -v gtimeout >/dev/null 2>&1; then TIMEOUT_CMD=(gtimeout); fi
      fi
      bounded_run 0.2 bash -c 'sleep 10; echo leaked' > "$ROOT/$backend.out"; rc=$?
      [ "$rc" -eq 124 ] && [ ! -s "$ROOT/$backend.out" ] || exit 1
      printf 'stdin-intact\n' | bounded_run 2 cat > "$ROOT/$backend.stdin"
      grep -qx stdin-intact "$ROOT/$backend.stdin"
    ) && ok "delai-$backend (interruption et stdin conservé)" || ko "delai-$backend"
  done
fi

if [ "$FILTER" = "" ] || case "regressions-exploitation" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Régressions d'exploitation : Windows, pause, arguments et préflight ──"
  for provider in claude codex; do
    d="$(setup "parent-commit-$provider")"
    ENV="AGENT_PROVIDER=$provider FAKE_STREAM_PROVIDER=$provider COMMIT_MODE=harness" MT=1 run_loop "$d" parent-ready; got=$?
    if [ "$got" -eq 0 ] && grep -q 'commit by the harness after verification' "$d.out" \
       && [ "$(git -C "$d" rev-list --count HEAD)" = 2 ] \
       && grep -q 'Ne lance aucun git add/commit' "$d"/harness/logs/turn-*.prompt.md; then
      ok "parent-commit-$provider (une livraison, cases conservées, pas de dette)"
    else ko "parent-commit-$provider code=$got"; tail -5 "$d.out"; fi
  done

  d="$(setup parent-worktree)"
  wt="$d-worktree"
  git -C "$d" worktree add -qb banc-parent "$wt" >/dev/null 2>&1
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex" MT=1 run_loop "$wt" parent-ready; got=$?
  if [ "$got" -eq 0 ] && [ -f "$wt/.git" ] && grep -q 'commit by the harness after verification' "$wt.out"; then
    ok "parent-worktree (git-dir déporté, commit par le parent)"
  else ko "parent-worktree code=$got"; tail -5 "$wt.out"; fi
  case "$wt" in "$ROOT"/*) git -C "$d" worktree remove "$wt" >/dev/null 2>&1 ;; esac

  d="$(setup parent-refuse-test-supprime)"
  ENV="COMMIT_MODE=harness COLLECT_CMD=" MT=1 run_loop "$d" parent-delete; got=$?
  [ "$got" -eq 3 ] && ok "parent-refuse-test-supprime (même sans comptage)" || ko "parent-refuse-test-supprime code=$got"

  d="$(setup rescue-borne)"
  ENV="COMMIT_MODE=agent RESCUE_MAX=2 STALL_MAX=4" MT=5 run_loop "$d" 'rescue-repeat rescue-repeat rescue-repeat'; got=$?
  [ "$got" -eq 5 ] && grep -q 'rescue_without_progress' "$d.out" \
    && ok "rescue-borne (commits techniques sans progression)" || ko "rescue-borne code=$got"

  d="$(setup journal-sans-progression)"
  ENV="COMMIT_MODE=harness STALL_MAX=2" MT=5 run_loop "$d" 'metadata-only metadata-only metadata-only'; got=$?
  [ "$got" -eq 5 ] && grep -q 'turns without a commit' "$d.out" \
    && ok "journal-sans-progression (commits parent techniques ignorés)" || ko "journal-sans-progression code=$got"

  for provider in claude codex; do
    d="$(setup "infra-repetee-$provider")"
    ENV="AGENT_PROVIDER=$provider FAKE_STREAM_PROVIDER=$provider COMMIT_MODE=agent INFRA_FAILURE_MAX=2 RESCUE_MAX=4 STALL_MAX=4" MT=5 run_loop "$d" 'infra-denied infra-denied infra-denied'; got=$?
    [ "$got" -eq 15 ] && grep -q 'infrastructure_failure_repeated' "$d.out" \
      && ok "infra-repetee-$provider (arrêt après sauvegarde)" || ko "infra-repetee-$provider code=$got"
  done

  d="$(setup rescue-commit-unique)"
  ENV="RESCUE_LOG_MODE=single" MT=1 run_loop "$d" rescue-repeat; got=$?
  if [ "$got" -eq 6 ] && [ "$(git -C "$d" rev-list --count HEAD)" = 2 ] \
     && grep -q 'Find the commit' "$d/harness/BUGS.md"; then
    ok "rescue-commit-unique (dette dans le même commit)"
  else ko "rescue-commit-unique code=$got"; fi

  d="$(setup aide-sans-effet)"
  rm -f "$d/harness/project.sh"
  ( cd "$d" && bash harness/loop.sh --help > "$d.help" ); got=$?
  if [ "$got" -eq 0 ] && [ ! -d "$d/harness/logs" ] && [ ! -d "$d/harness/.lock" ]; then
    ok "aide-sans-effet (sans projet, logs ou verrou)"
  else ko "aide-sans-effet code=$got"; fi

  d="$(setup nom-campagne-special)"
  cp "$HERE/init.sh" "$d/harness/"
  cp -r "$HERE/templates" "$d/harness/"
  campaign='Recherche & QA | C:\preuve été'
  ( cd "$d" && bash harness/init.sh --force --stack autre --name "$campaign" > "$d.init" 2>&1 ); got=$?
  if [ "$got" -eq 0 ] && grep -qF "$campaign" "$d/harness/TODO.md" \
     && ! grep -q '@@CAMPAIGN@@' "$d/harness/TODO.md"; then
    ok "nom-campagne-special (&, délimiteur, antislash, espaces, Unicode)"
  else ko "nom-campagne-special code=$got"; tail -4 "$d.init"; fi

  for failure in gitdir auth reviewer unlimited context; do
    d="$(setup "preflight-$failure")"
    case "$failure" in
      gitdir) printf '\nmktemp() { return 1; }\n' >> "$d/harness/project.sh"; ENV=""; want=15; pattern='Git not writable' ;;
      auth) ENV="FAKE_AUTH_STATUS=1"; want=1; pattern='authentication.*unavailable' ;;
      reviewer) ENV="AUDIT=1 REVIEW_PREFLIGHT_CMD=false"; want=1; pattern='preflight audit.*unavailable' ;;
      unlimited) ENV="MAX_COST=0 MAX_TOKENS=0 MAX_WALL_MINUTES=0 ALLOW_UNLIMITED=0"; want=1; pattern='no cost, token or duration cap' ;;
      context) ENV="CONTEXT_BUDGET=1 CONTEXT_POLICY=fail"; want=16; pattern='mandatory context over budget' ;;
    esac
    MT=1 run_loop "$d" parent-ready; got=$?
    if [ "$got" -eq "$want" ] && grep -q "$pattern" "$d.out" && [ ! -f "$d/harness/logs/.fake-turn" ]; then ok "preflight-$failure (aucun appel modèle)"
    else ko "preflight-$failure code=$got"; fi
  done

  d="$(setup executable-espaces)"
  cp "$d/harness/fake-agent.sh" "$d/harness/agent & espaces.sh"
  ( cd "$d" && git add -A && git commit -qm 'banc : exécutable à espaces' ) >/dev/null 2>&1
  ( cd "$d" && env AGENT_BIN='./harness/agent & espaces.sh' COMMIT_MODE=harness \
      FAKE_SCENARIOS=parent-ready MAX_TURNS=1 bash harness/loop.sh > "$d.out" 2>&1 ); got=$?
  [ "$got" -eq 0 ] && ok "executable-espaces (chemin indivisible)" || ko "executable-espaces code=$got"

  d="$(setup budget-chaud-protege)"
  mkdir -p "$d/harness/logs"
  sed -n '/^hot_settings()/,/^}/p' "$HERE/loop.sh" > "$d/harness/hot.sh"
  ( cd "$d" && . harness/hot.sh
    H=harness; ALLOW_UNLIMITED=0; MAX_COST=0; MAX_TOKENS=0; MAX_WALL_MINUTES=120; MAX_TURNS=40
    say() { :; }; runtime_write() { :; }
    printf '0\n' > harness/logs/MAX_WALL_MINUTES
    hot_settings
    [ "$MAX_WALL_MINUTES" = 120 ] || exit 1
    ALLOW_UNLIMITED=1
    printf '0\n' > harness/logs/MAX_WALL_MINUTES
    hot_settings
    [ "$MAX_WALL_MINUTES" = 0 ]
  ); got=$?
  [ "$got" -eq 0 ] && ok "budget-chaud-protege (illimité seulement explicite)" || ko "budget-chaud-protege"

  d="$(setup arguments-natifs)"
  cat >> "$d/harness/project.sh" <<'ARGS'
CODEX_EXTRA_ARGS=(-c 'label="un chemin & des espaces"')
CODEX_REVIEW_EXTRA_ARGS=(-c 'label="review séparée"')
CODEX_WRITABLE_DIRS=('un dossier avec espaces')
CODEX_DISABLED_MCP_SERVERS=(test_server)
ARGS
  ( cd "$d" && git add harness/project.sh && git commit -qm 'banc : arguments natifs' ) >/dev/null 2>&1
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex AUDIT=1" MT=1 run_loop "$d" parent-ready; got=$?
  x=""
  grep -qx 'label="un chemin & des espaces"' "$d/harness/logs/.fake-argv" || x="$x execution"
  grep -q 'sandbox_workspace_write.writable_roots=\["un dossier avec espaces"\]' "$d/harness/logs/.fake-argv" || x="$x racines"
  # Clé NUE : entre guillemets, le CLI fabrique une table neuve au lieu de
  # fusionner, et meurt au chargement de sa configuration (« invalid transport »).
  grep -qFx 'mcp_servers.test_server.enabled=false' "$d/harness/logs/.fake-argv" || x="$x mcp"
  grep -qx 'label="review séparée"' "$d/harness/logs/.fake-argv-audit" || x="$x review"
  grep -q writable_roots "$d/harness/logs/.fake-argv-audit" && x="$x reviewer-inscriptible"
  # Rendre git visible à l'agent vaut pour les DEUX rôles — et d'abord pour
  # l'examinateur : aveugle à son diff, il approuve tout sans le dire.
  safe='shell_environment_policy.set={GIT_CONFIG_COUNT="1",GIT_CONFIG_KEY_0="safe.directory",GIT_CONFIG_VALUE_0="*"}'
  grep -qFx "$safe" "$d/harness/logs/.fake-argv"       || x="$x safe-directory"
  grep -qFx "$safe" "$d/harness/logs/.fake-argv-audit" || x="$x safe-directory-reviewer"
  [ -z "$x" ] && ok "arguments-natifs (valeurs indivisibles, rôles distincts)" || ko "arguments-natifs :$x (code=$got)"
  # Le dépôt de CE cas est repris plus bas par la reprise Codex : son project.sh
  # porte les tableaux que l'adaptateur extrait relit. Nommé explicitement — sur
  # le `$d` ambiant, tout cas inséré entre les deux faisait tomber la reprise sur
  # un `unbound variable`, sans un mot du vrai coupable. Mesuré.
  ARGS_DIR="$d"

  # Codex récent : la config de l'opérateur est écartée par ce que CE CLI sait
  # faire, sondé au préflight — jamais une fonction qu'il ne liste pas, un
  # --disable inconnu ferait échouer chaque appel. La liste par serveur ne passe
  # plus : nommer un serveur non chargé casse la configuration (#31).
  d="$(setup isolation-codex)"
  printf 'CODEX_DISABLED_MCP_SERVERS=(test_server)\n' >> "$d/harness/project.sh"
  ( cd "$d" && git add harness/project.sh && git commit -qm 'banc : isolation codex' ) >/dev/null 2>&1
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex FAKE_CODEX_FEATURES=plugins,apps,hooks,browser_use" MT=1 run_loop "$d" parent-ready; got=$?
  x=""
  grep -qxF -- '--ignore-user-config' "$d/harness/logs/.fake-argv" || x="$x config"
  for f in plugins apps hooks; do grep -A1 -xF -- '--disable' "$d/harness/logs/.fake-argv" | grep -qxF "$f" || x="$x $f"; done
  grep -qxF browser_use "$d/harness/logs/.fake-argv" && x="$x fonction-non-demandee"
  grep -q 'test_server' "$d/harness/logs/.fake-argv" && x="$x serveur-nomme"
  grep -q 'operator config set aside for codex' "$d.out" || x="$x preflight-muet"
  [ "$got" -eq 0 ] || x="$x code=$got"
  [ -z "$x" ] && ok "isolation-codex (config de l'opérateur écartée selon ce que le CLI liste)" || ko "isolation-codex :$x"

  # Un nom que codex ne déclare pas (serveur apporté par un plugin) lui fait
  # refuser SA configuration à chaque appel : le préflight l'éprouve, gratis.
  d="$(setup isolation-codex-nom-inconnu)"
  printf 'CODEX_DISABLED_MCP_SERVERS=(serveur_de_plugin)\n' >> "$d/harness/project.sh"
  ( cd "$d" && git add harness/project.sh && git commit -qm 'banc : nom inconnu' ) >/dev/null 2>&1
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh AGENT_PROVIDER=codex FAKE_MCP_LIST_RC=1 \
      bash harness/loop.sh --check > "$d.out" 2>&1 ); got=$?
  { [ "$got" -ne 0 ] && grep -q 'codex refuses its configuration' "$d.out"; } \
    && ok "isolation-codex-nom-inconnu (refusé au préflight)" || ko "isolation-codex-nom-inconnu code=$got : $(tail -1 "$d.out")"

  # `off` coupe l'injection ; un réglage explicite du projet la remplace au lieu
  # de s'y ajouter — sinon le nôtre, venant APRÈS dans argv, écraserait le sien.
  d="$(setup safe-directory-reglable)"
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex CODEX_GIT_SAFE_DIRECTORY=off" MT=1 \
    run_loop "$d" parent-ready >/dev/null 2>&1
  x=""
  grep -q 'shell_environment_policy' "$d/harness/logs/.fake-argv" && x="$x off-inopérant"
  d="$(setup safe-directory-projet)"
  printf 'CODEX_EXTRA_ARGS=(-c %s)\n' "'shell_environment_policy.inherit=\"all\"'" >> "$d/harness/project.sh"
  ( cd "$d" && git add harness/project.sh && git commit -qm 'banc : politique du projet' ) >/dev/null 2>&1
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex" MT=1 run_loop "$d" parent-ready >/dev/null 2>&1
  grep -qFx 'shell_environment_policy.inherit="all"' "$d/harness/logs/.fake-argv" || x="$x reglage-projet-perdu"
  grep -q 'GIT_CONFIG_COUNT' "$d/harness/logs/.fake-argv" && x="$x ecrase-le-reglage-projet"
  [ -z "$x" ] && ok "safe-directory-reglable (off respecté, réglage du projet prioritaire)" || ko "safe-directory-reglable :$x"


  # Éprouver le point d'entrée de reprise sans génération réelle : le faux CLI
  # enregistre exactement argv, y compris le SID et les configurations.
  sed -n '/^provider_args()/,/^stop_bounded()/p' "$HERE/loop.sh" | sed '$d' > "$ARGS_DIR/harness/adapter.sh"
  sed -n '/^bounded_run()/,/^) 3</p' "$HERE/loop.sh" >> "$ARGS_DIR/harness/adapter.sh"
  sed -n '/^stop_bounded()/,/^agent_run()/p' "$HERE/loop.sh" | sed '$d' >> "$ARGS_DIR/harness/adapter.sh"
  ( cd "$ARGS_DIR" && . harness/project.sh && . harness/adapter.sh
    PROVIDER=codex; AGENT_BIN=./harness/fake-agent.sh; TIMEOUT_CMD=(); TURN_TIMEOUT=120; STOP_TIMEOUT=3; H=harness
    if python3 -c 'import json' >/dev/null 2>&1; then PYTHON=python3; else PYTHON=python; fi
    export FAKE_SCENARIOS=nothing
    agent_run_raw execution harness/prompt.md harness/logs/resume.jsonl harness/logs/resume.err \
      harness/logs/resume.debug '' preserved-session
  )
  x=""
  for arg in resume preserved-session 'label="un chemin & des espaces"'; do
    grep -qxF -- "$arg" "$ARGS_DIR/harness/logs/.fake-argv" || x="$x argument-perdu"
  done
  grep -q 'writable_roots' "$ARGS_DIR/harness/logs/.fake-argv" || x="$x racines-perdues"
  grep -q 'test_server' "$ARGS_DIR/harness/logs/.fake-argv" || x="$x mcp-perdu"
  [ -z "$x" ] && ok "arguments-reprise-codex (SID et configurations conservés)" || ko "arguments-reprise-codex :$x"
  # L'avertissement du modèle d'examen porte DEUX arguments de portée inégale.
  # Le COÛT vaut partout : vide = défaut du CLI = le modèle le plus capable,
  # donc le plus cher, pour « une fraction du travail d'un tour » — mesuré à
  # 11,74 $, 5,71 $ et 9,98 $ sur trois relectures réelles. Les ANGLES MORTS ne
  # valent que si un examinateur partage le fournisseur du rédacteur. Réduire
  # l'avertissement au second argument le rend muet en cross-review, où le
  # lecteur conclut alors qu'il est en règle et découvre la facture après : ce
  # banc existe pour que cette erreur ne puisse pas être refaite deux fois.
  d="$(setup audit-model-avertissement)"
  ( cd "$d" && env AGENT_BIN=./harness/fake-agent.sh AUDIT=1 MODEL=redacteur-banc \
      PROVIDER_PREFLIGHT=off bash harness/loop.sh --check >"$d.solo" 2>&1 )
  ( cd "$d" && env AGENT_BIN=./harness/fake-agent.sh AUDIT=1 MODEL=redacteur-banc \
      PROVIDER_PREFLIGHT=off COLLAB_MODE=cross-review REVIEW_AGENT_BIN=./harness/fake-agent.sh \
      bash harness/loop.sh --check >"$d.croise" 2>&1 )
  ( cd "$d" && env AGENT_BIN=./harness/fake-agent.sh AUDIT=1 MODEL=redacteur-banc \
      AUDIT_MODEL=examinateur-leger PROVIDER_PREFLIGHT=off bash harness/loop.sh --check >"$d.regle" 2>&1 )
  x=""
  grep -q 'most EXPENSIVE' "$d.solo"     || x="$x solo-sans-cout"
  grep -q 'blind spots' "$d.solo"  || x="$x solo-sans-angles-morts"
  grep -q 'REVIEW_PROVIDER not used' "$d.solo" || x="$x solo-reglage-ignore-en-silence"   # #30
  grep -q 'most EXPENSIVE' "$d.croise"   || x="$x croise-sans-cout"
  grep -q 'blind spots' "$d.croise" && x="$x croise-angles-morts-hors-sujet"
  grep -q 'most EXPENSIVE' "$d.regle"    && x="$x crie-alors-que-regle"
  [ -z "$x" ] && ok "audit-model-avertissement (coût partout, angles morts si même fournisseur, muet si réglé)" \
              || ko "audit-model-avertissement :$x"

  # Codex dans un worktree LIÉ ne peut pas écrire index.lock : il vit dans les
  # métadonnées du dépôt principal, hors de son bac à sable. Le préflight refuse
  # au démarrage, au lieu de laisser découvrir au bout de plusieurs tours que
  # rien n'a été commité — la sonde d'écriture, elle, mesure le PARENT.
  d="$(setup worktree-codex)"
  ( cd "$d" && git worktree add -q ../worktree-codex-lie -b campagne-banc ) >/dev/null 2>&1
  w="$ROOT/worktree-codex-lie"
  if [ -d "$w/harness" ]; then
    ( cd "$w" && env AGENT_BIN=./harness/fake-agent.sh AGENT_PROVIDER=codex COMMIT_MODE=agent \
        PROVIDER_PREFLIGHT=off bash harness/loop.sh --check >"$w.out" 2>&1 ); got=$?
    x=""
    [ "$got" -eq 15 ] || x="$x code=$got"
    grep -q 'worktree' "$w.out" || x="$x sans-explication"
    ( cd "$w" && env AGENT_BIN=./harness/fake-agent.sh AGENT_PROVIDER=codex \
        PROVIDER_PREFLIGHT=off bash harness/loop.sh --check >"$w.auto" 2>&1 ) || x="$x defaut-refuse"
    [ -z "$x" ] && ok "worktree-codex (COMMIT_MODE=agent refusé, le défaut passe)" \
                || ko "worktree-codex :$x"
    ( cd "$d" && git worktree remove --force ../worktree-codex-lie ) >/dev/null 2>&1
  else
    SKIP=$((SKIP+1)); printf '  \033[33m~\033[0m %s\n' "worktree-codex (git worktree indisponible)"
  fi

  for action in pause stop-now; do
    d="$(setup "controle-$action")"
    printf '#!/usr/bin/env bash\ncase "$1" in auth|login|exec) if [ "${2:-}" = --help ] || [ "${2:-}" = status ]; then exec ./harness/fake-agent.sh "$@"; fi ;; esac\nprintf started > harness/logs/agent-started\nsleep 4\nexec ./harness/fake-agent.sh "$@"\n' > "$d/harness/slow.sh"
    chmod +x "$d/harness/slow.sh"
    ( cd "$d" && git add -A && git commit -qm 'banc : agent lent' ) >/dev/null 2>&1
    ( cd "$d" && exec env AGENT_BIN=./harness/slow.sh PROVIDER_PREFLIGHT=off COMMIT_MODE=harness \
        FAKE_SCENARIOS=parent-ready MAX_TURNS=3 bash harness/loop.sh > "$d.out" 2>&1 ) &
    controller=$!
    i=0; while [ ! -f "$d/harness/logs/agent-started" ] && kill -0 "$controller" 2>/dev/null && [ "$i" -lt 60 ]; do sleep 1; i=$((i+1)); done
    ( cd "$d" && bash harness/loop.sh "--$action" > "$d.control" 2>&1 )
    wait "$controller"; got=$?
    if [ "$action" = pause ]; then
      if [ "$got" -eq 0 ] && grep -q 'commit by the harness after verification' "$d.out" && grep -q 'pause:' "$d.out" \
         && [ ! -d "$d/harness/.lock" ]; then ok "pause-transactionnelle (travail vérifié et commité)"
      else ko "pause-transactionnelle code=$got"; tail -5 "$d.out"; fi
    else
      [ "$got" -eq 130 ] && [ ! -d "$d/harness/.lock" ] \
        && ok "stop-now (enfant interrompu, verrou rendu)" || ko "stop-now code=$got"
    fi
  done
fi

if [ "$FILTER" = "" ] || case "regressions-2.0" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Régressions 2.0.0 : usage inconnu, arrêt confirmé, --stop différé, SANS-TEST parent, identifiants, contrat de reprise ──"

  # R1 — un incident sans mesure ne vide plus le budget de jetons : les rejeux
  # bornés reprennent, la campagne livre, le cumul incomplet se voit. Mesuré
  # avant : rc=13 « plafond atteint » dès le premier 529, 429 ou crash.
  for provider in claude codex; do
    for incident in api-error quota-error crash; do
      d="$(setup "jetons-incident-$provider-$incident")"
      ENV="AGENT_PROVIDER=$provider FAKE_STREAM_PROVIDER=$provider MAX_TOKENS=100000000 QUOTA_RETRY_WAIT=1" MT=3 run_loop "$d" "commit-test $incident commit-test"; got=$?
      if [ "$got" -eq 6 ] && [ "$(git -C "$d" rev-list --count HEAD)" = 3 ] \
         && grep -q 'incomplete total: 1 unmeasured call' "$d.out" && grep -q '+1 unmeasured call' "$d.out"; then
        ok "jetons-incident-apres-succes ($provider · $incident : reprise, deux livraisons, cumul incomplet affiché)"
      else ko "jetons-incident-apres-succes $provider $incident code=$got"; tail -4 "$d.out"; fi
    done
  done
  d="$(setup jetons-quota-trace)"
  ENV="MAX_TOKENS=100000000 QUOTA_RETRY_WAIT=1" MT=3 run_loop "$d" 'commit-test quota-error commit-test'; got=$?
  [ "$got" -eq 6 ] && grep -q 'QUOTA' "$d/harness/logs/turns.tsv" \
    && ok "jetons-quota-trace (ligne QUOTA, attente puis nouvel appel)" || ko "jetons-quota-trace code=$got"
  d="$(setup cout-transitoire-temoin)"
  ENV="MAX_COST=1000" MT=3 run_loop "$d" 'commit-test api-error commit-test'; got=$?
  [ "$got" -eq 6 ] && [ "$(git -C "$d" rev-list --count HEAD)" = 3 ] \
    && ok "cout-transitoire-temoin (MAX_COST seul : inchangé)" || ko "cout-transitoire-temoin code=$got"
  d="$(setup jetons-timeout-apres-succes)"
  ENV="MAX_TOKENS=100000000 TURN_TIMEOUT=3" MT=3 run_loop "$d" 'commit-test timeout-probe commit-test'; got=$?
  [ "$got" -eq 6 ] && [ "$(git -C "$d" rev-list --count HEAD)" = 3 ] && grep -q 'incomplete total' "$d.out" \
    && ok "jetons-timeout-apres-succes (tour coupé par TURN_TIMEOUT, poursuite, cumul incomplet)" \
    || { ko "jetons-timeout-apres-succes code=$got"; tail -4 "$d.out"; }
  d="$(setup jetons-premier-appel-interrompu)"
  ENV="MAX_TOKENS=100000000" MT=3 run_loop "$d" 'crash commit-test commit-test'; got=$?
  [ "$got" -eq 6 ] && [ "$(git -C "$d" rev-list --count HEAD)" = 3 ] \
    && ok "jetons-premier-appel-interrompu (crash au tour 1 : la campagne continue)" || ko "jetons-premier-appel-interrompu code=$got"
  d="$(setup jetons-codex-turn-failed-sans-usage)"
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex MAX_TOKENS=100000000" MT=3 run_loop "$d" 'commit-test reported-failure-nousage commit-test'; got=$?
  [ "$got" -eq 6 ] && [ "$(git -C "$d" rev-list --count HEAD)" = 3 ] && grep -q 'incomplete total' "$d.out" \
    && ok "jetons-codex-turn-failed-sans-usage (échec terminal sans mesure = incident, pas plafond)" \
    || { ko "jetons-codex-turn-failed-sans-usage code=$got"; tail -4 "$d.out"; }
  d="$(setup jetons-review-interrompue)"
  ( cd "$d" && env AUDIT=1 FAKE_AUDIT_SCENARIOS='audit-crash audit-clean audit-clean' FAKE_SCENARIOS='commit-test commit-test commit-test' \
      AGENT_BIN=./harness/fake-agent.sh MAX_TOKENS=100000000 MAX_TURNS=3 RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 \
      bash harness/loop.sh > "$d.out" 2>&1 ); got=$?
  if [ "$got" -eq 6 ] && grep -q 'verdict=indisponible' "$d/harness/logs/audit.tsv" \
     && [ "$(grep -c 'verdict=clean' "$d/harness/logs/audit.tsv")" = 2 ] && grep -q 'incomplete total' "$d.out"; then
    ok "jetons-review-interrompue (reviewer coupé : examen indisponible, campagne poursuivie, cumul incomplet)"
  else ko "jetons-review-interrompue code=$got"; tail -4 "$d.out"; fi
  # Les deux refus « appel abouti sans mesure » restent éprouvés par
  # plafond-de-jetons-indisponible et jetons-partiels.

  # R2 — le signal SANS-TEST désigne le commit réellement livré, dans les deux
  # modes ; un commit parent refusé n'en émet aucun.
  d="$(setup sans-test-parent)"
  ENV="COMMIT_MODE=harness" MT=1 run_loop "$d" parent-ready; got=$?
  if [ "$got" -eq 0 ] && grep -q "SANS-TEST.*$(git -C "$d" rev-parse --short HEAD)" "$d/harness/logs/turns.tsv"; then
    ok "sans-test-parent (signal après le commit parent, avec son SHA)"
  else ko "sans-test-parent code=$got"; grep 'SANS-TEST' "$d/harness/logs/turns.tsv" 2>/dev/null; fi
  d="$(setup sans-test-commit-refuse)"
  ENV="COMMIT_MODE=harness" MT=1 run_loop "$d" parent-delete; got=$?
  [ "$got" -eq 3 ] && ! grep -q 'SANS-TEST' "$d/harness/logs/turns.tsv" 2>/dev/null \
    && ok "sans-test-commit-refuse (livraison refusée : aucun faux signal)" || ko "sans-test-commit-refuse code=$got"

  # R4 — identifiants : premier par ligne, 1 à 3 lettres, sans intervalle awk.
  sed -n '/^todo_ids()/,/^}/p' "$HERE/loop.sh" > "$ROOT/todo-ids.sh"
  mkdir -p "$ROOT/ids"
  printf '%s\n' '- [ ] **[T1]** a' '- [x] **[T16.1]** sous-tâche' '- [ ] **[AB12]** deux lettres' \
    '- [ ] **[ABC3-x]** trois lettres' '- [ ] **[ABCD4]** quatre lettres' '- [ ] **[T5]** dépend de [T3] et [T4]' \
    '  - [ ] **[U7.2]** indentée' > "$ROOT/ids/TODO.md"
  want='AB12 ABC3-x T1 T16.1 T5 U7.2'
  got_ids="$( H="$ROOT/ids"; . "$ROOT/todo-ids.sh"; todo_ids | tr '\n' ' ' | sed 's/ $//' )"
  [ "$got_ids" = "$want" ] && ok "identifiants-awk-portables (premier identifiant par ligne, 1 à 3 lettres, sous-tâches)" \
    || ko "identifiants-awk-portables : « $got_ids »"
  if command -v gawk >/dev/null 2>&1; then
    got_ids="$( H="$ROOT/ids"; awk() { gawk --traditional "$@"; }; . "$ROOT/todo-ids.sh"; todo_ids | tr '\n' ' ' | sed 's/ $//' )"
    [ "$got_ids" = "$want" ] && ok "identifiants-awk-historiques (gawk --traditional : intervalles désactivés)" \
      || ko "identifiants-awk-historiques : « $got_ids »"
  else echo "  · identifiants-awk-historiques : gawk absent, non exécuté ici"; fi

  # N1 — arrêt borné et confirmé : taskkill refusé ou lent ne suspend plus la
  # borne ; sous Windows l'arrêt est alors NON CONFIRMÉ et marqué, ailleurs ps
  # voit tout l'arbre et confirme. Fonctions réelles, sans campagne.
  sed -n '/^bounded_run()/,/^) 3</p' "$HERE/loop.sh" > "$ROOT/stop.sh"
  sed -n '/^stop_bounded()/,/^agent_run()/p' "$HERE/loop.sh" | sed '$d' >> "$ROOT/stop.sh"
  for tk in refuse lent; do
    (
      H="$ROOT/stop-$tk"; mkdir -p "$H/logs"; STOP_TIMEOUT=2; TIMEOUT_CMD=()
      . "$ROOT/stop.sh"
      if [ "$tk" = refuse ]; then taskkill() { return 1; }; else taskkill() { sleep 20; return 0; }; fi
      s=$(date +%s); bounded_run 1 bash -c 'sleep 30'; rc=$?; e=$(date +%s)
      [ "$rc" -eq 124 ] || exit 1
      [ $((e - s)) -le 14 ] || exit 2
      if [ -r "/proc/$$/winpid" ]; then [ -f "$H/logs/stop-unconfirmed" ] || exit 3
      else [ ! -f "$H/logs/stop-unconfirmed" ] || exit 4; fi
      exit 0
    ); rc=$?
    case "$rc" in
      0) ok "arret-taskkill-$tk (borne tenue ; arrêt confirmé, ou marqué sous Windows)" ;;
      1) ko "arret-taskkill-$tk : code ≠ 124" ;;
      2) ko "arret-taskkill-$tk : borne non tenue (taskkill attendu)" ;;
      *) ko "arret-taskkill-$tk : marqueur incohérent ($rc)" ;;
    esac
  done
  d="$(setup arret-non-confirme-bloque)"
  mkdir -p "$d/harness/logs"; printf 'at=banc\ncontext=banc\npid=999999\nwinpid=\n' > "$d/harness/logs/stop-unconfirmed"
  MT=1 run_loop "$d" commit-test; got=$?
  x=""; [ "$got" -eq 18 ] || x="$x lancement=$got"; [ -f "$d/harness/logs/.fake-turn" ] && x="$x agent-lance"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash harness/loop.sh --rescue > "$d.rescue" 2>&1 ); [ $? -eq 18 ] || x="$x rescue-non-bloque"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash harness/loop.sh --check > "$d.check" 2>&1 ) || x="$x check-bloque"
  ( cd "$d" && bash harness/loop.sh --confirm-stopped > "$d.confirm" 2>&1 ) || x="$x confirmation-refusee"
  [ -f "$d/harness/logs/stop-unconfirmed" ] && x="$x marqueur-restant"
  [ -z "$x" ] && ok "arret-non-confirme-bloque (18 au lancement et à --rescue, --check libre, levée par --confirm-stopped)" \
    || ko "arret-non-confirme-bloque :$x"

  # D4 — trois commandes d'arrêt : --stop laisse l'agent finir et sort en 130
  # sans vérifier (--rescue sauve) ; un signal interrompt l'agent tout de suite.
  for action in stop signal; do
    d="$(setup "controle-$action")"
    printf '#!/usr/bin/env bash\ncase "$1" in auth|login|exec) if [ "${2:-}" = --help ] || [ "${2:-}" = status ]; then exec ./harness/fake-agent.sh "$@"; fi ;; esac\nprintf started > harness/logs/agent-started\nsleep 4\n./harness/fake-agent.sh "$@"; rc=$?\nprintf done > harness/logs/agent-finished\nexit $rc\n' > "$d/harness/slow.sh"
    chmod +x "$d/harness/slow.sh"
    ( cd "$d" && git add -A && git commit -qm 'banc : agent lent' ) >/dev/null 2>&1
    ( cd "$d" && exec env AGENT_BIN=./harness/slow.sh PROVIDER_PREFLIGHT=off COMMIT_MODE=agent \
        FAKE_SCENARIOS=rescue-repeat MAX_TURNS=3 RETRY_WAIT=0 bash harness/loop.sh > "$d.out" 2>&1 ) &
    controller=$!
    i=0; while [ ! -f "$d/harness/logs/agent-started" ] && kill -0 "$controller" 2>/dev/null && [ "$i" -lt 60 ]; do sleep 1; i=$((i+1)); done
    if [ "$action" = stop ]; then ( cd "$d" && bash harness/loop.sh --stop > "$d.control" 2>&1 )
    else kill -TERM "$controller" 2>/dev/null; fi
    wait "$controller"; got=$?
    x=""; [ "$got" -eq 130 ] || x="$x code=$got"; [ -d "$d/harness/.lock" ] && x="$x verrou-laisse"
    if [ "$action" = stop ]; then
      [ -f "$d/harness/logs/agent-finished" ] || x="$x agent-interrompu"
      grep -q 'verifying the test suite' "$d.out" && x="$x tour-verifie"
      [ -n "$(git -C "$d" status --porcelain)" ] || x="$x travail-absent"
      ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash harness/loop.sh --rescue > "$d.rescue" 2>&1 ) || x="$x rescue=$?"
      [ -z "$x" ] && ok "controle-stop-differe (l'agent finit, 130 sans vérification, travail sauvé par --rescue)" \
        || { ko "controle-stop-differe :$x"; tail -4 "$d.out"; }
    else
      # On laisse à l'agent le temps de finir son `sleep 4` : vérifié à
      # l'instant du retour de la boucle, un agent SURVIVANT passait pour
      # interrompu — c'est ainsi que le défaut de #22 traversait ce cas.
      sleep 5
      [ -f "$d/harness/logs/agent-finished" ] && x="$x agent-non-interrompu"
      [ -z "$x" ] && ok "controle-signal-immediat (TERM : agent interrompu avant sa fin, 130)" \
        || { ko "controle-signal-immediat :$x"; tail -4 "$d.out"; }
    fi
  done

  # La tâche COCHÉE mais jamais vérifiée : l'agent commite, coche sa case, et
  # `--stop` sort avant la vérification et l'examen. `--rescue` ne rattrape
  # rien (l'arbre est propre, c'est l'agent qui a commité) et `reprise_guard`
  # non plus (il garde les fichiers gelés, pas les cases cochées sans preuve).
  # Vécu : onze minutes de tour, un commit, et ZÉRO ligne dans turns.tsv — la
  # session suivante reprend à la tâche d'après et n'y revient jamais.
  d="$(setup controle-stop-coche)"
  printf '#!/usr/bin/env bash\ncase "$1" in auth|login|exec) if [ "${2:-}" = --help ] || [ "${2:-}" = status ]; then exec ./harness/fake-agent.sh "$@"; fi ;; esac\nprintf started > harness/logs/agent-started\nsleep 4\nexec ./harness/fake-agent.sh "$@"\n' > "$d/harness/slow.sh"
  chmod +x "$d/harness/slow.sh"
  ( cd "$d" && git add -A && git commit -qm 'banc : agent lent' ) >/dev/null 2>&1
  ( cd "$d" && exec env AGENT_BIN=./harness/slow.sh PROVIDER_PREFLIGHT=off COMMIT_MODE=agent \
      FAKE_SCENARIOS='commit-test commit-test' MAX_TURNS=3 bash harness/loop.sh > "$d.out" 2>&1 ) &
  controller=$!
  i=0; while [ ! -f "$d/harness/logs/agent-started" ] && kill -0 "$controller" 2>/dev/null && [ "$i" -lt 60 ]; do sleep 1; i=$((i+1)); done
  ( cd "$d" && bash harness/loop.sh --stop > "$d.control" 2>&1 )
  wait "$controller"; got=$?
  x=""
  [ "$got" -eq 130 ] || x="$x code=$got"
  # 1. le registre est complet : le tour arrêté laisse une ligne.
  grep -q 'stop=avant-verification' "$d/harness/logs/turns.tsv" 2>/dev/null || x="$x turns-sans-ligne-arret"
  if [ -z "$(git -C "$d" status --porcelain)" ]; then
    # 2. la dette est portée à l'humain, et 3. le préflight suivant la redit.
    [ -f "$d/harness/logs/stop-unverified" ] || x="$x marqueur-absent"
    grep -q 'NEVER verified' "$d/harness/BUGS.md" 2>/dev/null || x="$x bugs-muet"
    ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash harness/loop.sh --check > "$d.check" 2>&1 )
    grep -q 'was NEVER verified' "$d.check" || x="$x preflight-suivant-muet"
  else
    # Arbre sale : --rescue rattrape, il n'y a PAS de dette — et surtout pas
    # d'avertissement, sinon on crie au loup à chaque --stop.
    [ -f "$d/harness/logs/stop-unverified" ] && x="$x faux-positif-arbre-sale"
  fi
  [ -z "$x" ] && ok "controle-stop-coche (ligne d'arrêt, dette dans BUGS.md, redite au préflight)" \
    || { ko "controle-stop-coche :$x"; tail -4 "$d.out"; }

  # N3 — contrat de reprise (codex-cli 0.153.4) : le faux CLI refuse à la
  # reprise ce que le vrai refuse ; le préflight refuse avant tout appel une
  # option de CODEX_EXTRA_ARGS qui ferait échouer la reprise en plein tour.
  d="$(setup arguments-reprise-contrat)"
  ( cd "$d" && ./harness/fake-agent.sh exec resume --sandbox read-only 11111111-2222-3333-4444-555555555555 - < /dev/null > /dev/null 2> "$d.err" ); got=$?
  [ "$got" -eq 2 ] && grep -q 'unexpected argument' "$d.err" \
    && ok "arguments-reprise-contrat (faux CLI strict : --sandbox refusé à la reprise)" || ko "arguments-reprise-contrat code=$got"
  printf 'CODEX_EXTRA_ARGS=(--sandbox read-only)\n' >> "$d/harness/project.sh"
  ( cd "$d" && git add harness/project.sh && git commit -qm 'banc : option incompatible avec la reprise' ) >/dev/null 2>&1
  ENV="AGENT_PROVIDER=codex FAKE_STREAM_PROVIDER=codex" MT=1 run_loop "$d" commit-test; got=$?
  [ "$got" -eq 1 ] && grep -q 'is rejected by "codex exec resume"' "$d.out" && [ ! -f "$d/harness/logs/.fake-turn" ] \
    && ok "preflight-extra-args-reprise (option de premier lancement refusée avant tout appel)" || ko "preflight-extra-args-reprise code=$got"

  d="$(setup aide-controles)"
  ( cd "$d" && bash harness/loop.sh --help > "$d.help" ); got=$?
  [ "$got" -eq 0 ] && grep -q -- '--confirm-stopped' "$d.help" && grep -q -- '--stop-now' "$d.help" && grep -q -- '--pause' "$d.help" \
    && ok "aide-controles (pause, stop, stop-now, confirm-stopped)" || ko "aide-controles"
fi

if [ "$FILTER" = "" ] || case "regressions-2.5" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Régressions 2.5.0 : version nue, code 124, arbre nettoyé, verdict écarté, examen coupé, baisse de tests déclarée, attestation de fin, arrêt natif ──"

  # TEST_CMD à espaces : par project.sh, commité — `ENV` se découpe sur les blancs.
  set_test_cmd() {   # $1 = dépôt, $2 = commande
    printf 'TEST_CMD=%s
' "$(printf '%q' "$2")" >> "$1/harness/project.sh"
    ( cd "$1" && git add -A && git commit -qm 'banc : TEST_CMD du cas' ) >/dev/null 2>&1
  }

  # #15/#16/#18 — une copie fraîchement exportée porte `+g<sha>`, sa source
  # non : les deux se comparent NUES. Un vrai retard, lui, crie toujours.
  d="$(setup "version-nue-copie-a-jour")"
  srcdir="$ROOT/source-a-jour"; mkdir -p "$srcdir"; printf '2.4.1\n' > "$srcdir/VERSION"
  printf '2.4.1+gb27d80d\n' > "$d/harness/VERSION"
  shaval="$(tr -d '\r' < "$d/harness/loop.sh" | sha256 | cut -d' ' -f1)"
  printf '# source  : %s\n# version : 2.4.1+gb27d80d\n%s  loop.sh\n' "$srcdir" "$shaval" > "$d/harness/ENGINE.manifest"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  x=""
  grep -q 'the source is at' "$d.out" && x="$x crie-sur-copie-a-jour"
  printf '2.5.0\n' > "$srcdir/VERSION"
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check >"$d.out" 2>&1 )
  grep -q 'the source is at 2\.5\.0' "$d.out" || x="$x retard-reel-muet"
  [ -z "$x" ] && ok "version-nue (copie estampillée +g… muette, vrai retard annoncé)" || ko "version-nue :$x"

  # #17 — un CLI mort en 124 bien avant TURN_TIMEOUT n'est pas le chien de
  # garde : ni le diagnostic, ni le remède d'arrêt ne doivent le prétendre.
  d="$(setup "code-124-sans-chien-de-garde")"
  ENV="" MT=3 run_loop "$d" "exit-124 exit-124"; got=$?
  x=""
  [ "$got" -eq 7 ] || x="$x code=$got"
  grep -q 'this is NOT the watchdog' "$d.out" || x="$x diagnostic-absent"
  grep -q 'turn interrupted by TURN_TIMEOUT\|turn cut off by TURN_TIMEOUT' "$d.out" && x="$x accuse-TURN_TIMEOUT"
  grep -q 'dies mid-turn' "$d.out" || x="$x remede-d-arret-faux"
  [ -z "$x" ] && ok "code-124-sans-chien-de-garde (CLI mort nommé, TURN_TIMEOUT hors de cause)" \
    || { ko "code-124-sans-chien-de-garde :$x"; tail -5 "$d.out"; }

  # #19 — une sortie de build SUIVIE, réécrite par l'agent puis régénérée à
  # l'identique par la vérification du sauvetage : rien à sauver, et surtout
  # pas « commit de sauvetage échoué » ni un compteur dirty_red armé. Le
  # premier run de la suite ne régénère pas (build incrémental), le second si.
  d="$(setup "sauvetage-arbre-nettoye")"
  (
    cd "$d" && mkdir -p build && printf 'compilé\n' > build/out.txt && printf '.regen\n' > .gitignore
    printf '#!/usr/bin/env bash\nbash run-tests.sh || exit 1\n[ ! -f .regen ] || printf "compilé\\n" > build/out.txt\ntouch .regen\n' > build.sh
    git add -A && git commit -qm 'banc : sortie de build suivie'
  ) >/dev/null 2>&1
  set_test_cmd "$d" 'bash build.sh'; ENV="" MT=1 run_loop "$d" "commit-test-salit"; got=$?
  x=""
  [ "$got" -eq 6 ] || x="$x code=$got"
  grep -q 'the tree cleaned itself during verification' "$d.out" || x="$x nettoyage-non-dit"
  grep -q 'the rescue commit was' "$d.out" && x="$x faux-echec-de-commit"
  grep -q 'red work tree' "$d.out" && x="$x dirty_red-arme"
  [ -z "$(git -C "$d" status --porcelain)" ] || x="$x arbre-sale"
  [ -z "$x" ] && ok "sauvetage-arbre-nettoye (sortie de build régénérée : rien à sauver, rien d'armé)" \
    || { ko "sauvetage-arbre-nettoye :$x"; tail -8 "$d.out"; }

  # #20 — un verdict n'est plus « illisible » quand il est ÉCARTÉ ; une
  # mutation rendue octet pour octet n'est pas une écriture ; des retouches
  # restent des retouches même si l'examinateur a écrit.
  run_examen25() {
    local nom="$1" scen="$2" aud="$3" mt="$4" dd; shift 4
    dd="$(setup "$nom")" || return 1
    ( cd "$dd" && env FAKE_SCENARIOS="$scen" FAKE_AUDIT_SCENARIOS="$aud" \
        AGENT_BIN=./harness/fake-agent.sh AUDIT=1 MAX_TURNS="$mt" \
        RETRY_WAIT=0 API_RETRY_WAIT=1 TURN_TIMEOUT=120 "$@" \
        bash ./harness/loop.sh > "$dd.out" 2>&1 )
    EXAMEN_RC=$?; EXAMEN_DIR="$dd"
  }
  run_examen25 "examen-mutation-restauree" "commit-test" "audit-mute-restaure" 1
  x=""
  grep -q 'REVIEW.*CLEAN' "$EXAMEN_DIR.out" || x="$x verdict-perdu"
  grep -q 'tree is dirty AFTER the review' "$EXAMEN_DIR.out" && x="$x faux-positif-d-ecriture"
  [ -z "$x" ] && ok "examen-mutation-restauree (contenu identique : le CLEAN compte)" || ko "examen-mutation-restauree :$x"
  run_examen25 "examen-clean-ecarte-dit-pourquoi" "commit-test" "audit-ecrit" 1
  x=""
  grep -q 'CLEAN verdict read but DISCARDED' "$EXAMEN_DIR.out" || x="$x motif-absent"
  grep -q 'review without a readable verdict' "$EXAMEN_DIR.out" && x="$x dit-illisible"
  grep -q 'verdict=indisponible' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null || x="$x clean-accepte"
  [ -z "$x" ] && ok "examen-clean-ecarte-dit-pourquoi (intégrité violée ≠ verdict illisible)" || ko "examen-clean-ecarte-dit-pourquoi :$x"
  run_examen25 "examen-retouches-malgre-ecriture" "commit-test" "audit-ecrit-retouches" 1
  grep -q 'verdict=retouches' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null \
    && [ -z "$(git -C "$EXAMEN_DIR" status --porcelain)" ] \
    && ok "examen-retouches-malgre-ecriture (retouches gardées, arbre rendu)" || ko "examen-retouches-malgre-ecriture"

  # #8 — examen coupé par son plafond : un RETOUCHES déjà émis se garde, un
  # CLEAN jamais ; la consigne interdit l'écriture même temporaire ; le coût
  # de chaque examen se lit dans le journal.
  run_examen25 "examen-coupe-retouches" "commit-test" "audit-coupe-retouches" 1
  x=""
  grep -q 'verdict=retouches' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null || x="$x retouches-jetees"
  grep -q 'review cut off before its end' "$EXAMEN_DIR.out" || x="$x coupure-non-dite"
  grep -q 'make it discriminating' "$EXAMEN_DIR"/harness/logs/audit-1-*.rapport.md 2>/dev/null || x="$x rapport-perdu"
  grep -q 'fix(es).*· 0.09 \$' "$EXAMEN_DIR.out" || x="$x cout-invisible"
  ap="$(ls "$EXAMEN_DIR"/harness/logs/audit-1-*.prompt.md 2>/dev/null | head -1)"
  grep -q 'MÊME TEMPORAIRE' "$ap" 2>/dev/null || x="$x consigne-autorise-la-mutation"
  [ -z "$x" ] && ok "examen-coupe-retouches (verdict partiel gardé, rapport transmis, coût affiché, examen léger)" || ko "examen-coupe-retouches :$x"
  run_examen25 "examen-coupe-clean" "commit-test" "audit-coupe-clean" 1
  grep -q 'verdict=indisponible' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null \
    && ! grep -q 'verdict=clean' "$EXAMEN_DIR/harness/logs/audit.tsv" 2>/dev/null \
    && ok "examen-coupe-clean (un CLEAN tronqué ne certifie rien)" || ko "examen-coupe-clean"

  # #21 — une baisse de tests PRESCRITE se déclare sur la ligne de la tâche ;
  # non déclarée, l'arrêt code 3 garde l'examen dû, et la relance ne réarme
  # pas le garde-fou en silence.
  d="$(setup "baisse-de-tests-declaree")"
  ( cd "$d" && sed -i.bak 's/\*\*\[T1\]\*\* première/**[T1]** première [tests:-1]/' harness/TODO.md && rm -f harness/TODO.md.bak \
      && git add -A && git commit -qm 'banc : T1 déclare une baisse' ) >/dev/null 2>&1
  ENV="" MT=1 run_loop "$d" "delete-test"; got=$?
  [ "$got" -eq 6 ] && grep -q 'DECLARED drop' "$d.out" && grep -q 'TESTS-DROP' "$d/harness/logs/turns.tsv" \
    && ok "baisse-de-tests-declaree ([tests:-1] : la suppression prescrite passe, tracée)" \
    || { ko "baisse-de-tests-declaree code=$got"; tail -4 "$d.out"; }
  d="$(setup "baisse-de-tests-non-declaree")"
  x=""
  ENV="AUDIT=1" MT=1 run_loop "$d" "delete-test"; got=$?
  [ "$got" -eq 3 ] || x="$x code=$got"
  [ -f "$d/harness/logs/audit-owed" ] || x="$x examen-du-oublie"
  grep -q 'declare it on the task line' "$d.out" || x="$x procedure-muette"
  ENV="AUDIT=1" MT=1 run_loop "$d" "nothing"; got=$?
  { [ "$got" -eq 3 ] && grep -q 'DROPPED since the last verified session' "$d.out"; } || x="$x relance-rearme-en-silence($got)"
  # `--check` dit la même chose que le lancement, au lieu de passer (#30).
  ( cd "$d" && env AGENT_BIN=./harness/fake-agent.sh MAX_TURNS=1 bash ./harness/loop.sh --check > "$d.check" 2>&1 ); got=$?
  { [ "$got" -eq 3 ] && grep -q 'DROPPED since the last verified session' "$d.check"; } || x="$x check-passe($got)"
  ( cd "$d" && ls tests | grep -c '^test_.*\.sh$' > harness/logs/tests.count )
  ENV="AUDIT=1" MT=1 run_loop "$d" "nothing"; got=$?
  grep -q 'review OWED' "$d.out" || x="$x examen-du-non-rejoue"
  grep -q 'REVIEW.*CLEAN' "$d.out" || x="$x examen-du-sans-verdict"
  [ -f "$d/harness/logs/audit-owed" ] && x="$x marqueur-garde"
  [ -z "$x" ] && ok "baisse-de-tests-non-declaree (code 3, relance refusée jusqu'à acceptation, examen dû rejoué)" \
    || { ko "baisse-de-tests-non-declaree :$x"; tail -5 "$d.out"; }

  # #23 — un shell de vérification qui rend 0 sans dérouler sa fin ne
  # certifie rien ; un `exit` explicite, lui, atteste normalement.
  d="$(setup "verification-sans-attestation")"
  set_test_cmd "$d" 'trap - EXIT; exit 0'; ENV="" MT=2 run_loop "$d" "commit-test commit-test"; got=$?
  [ "$got" -eq 11 ] && grep -q 'WITHOUT an end attestation' "$d.out" \
    && ok "verification-sans-attestation (0 sans fin attestée : vert refusé)" \
    || { ko "verification-sans-attestation code=$got"; tail -4 "$d.out"; }
  d="$(setup "verification-exit-explicite")"
  set_test_cmd "$d" 'bash run-tests.sh; exit $?'; ENV="" MT=1 run_loop "$d" "commit-test"; got=$?
  { [ "$got" -eq 6 ] && grep -q 'suite green' "$d.out" && ! grep -q 'attestation' "$d.out"; } \
    && ok "verification-exit-explicite (exit explicite attesté)" || { ko "verification-exit-explicite code=$got"; tail -4 "$d.out"; }
  d="$(setup "verification-sauvetage-atteste")"
  set_test_cmd "$d" 'trap - EXIT; exit 0'; ENV="" MT=1 run_loop "$d" "dirty-green"
  if git -C "$d" log --oneline | grep >/dev/null -e 'rescue'; then
    ko "verification-sauvetage-atteste : sauvetage « tests verts » commité sans attestation"
  else ok "verification-sauvetage-atteste (aucun sauvetage « vert » sans fin attestée)"; fi

  # …et un TEST_CMD qui fait `exec` ne peut pas attester : dit au préflight,
  # pas découvert en code 11 au bout de deux tours.
  d="$(setup "verification-exec-annonce")"
  set_test_cmd "$d" 'exec bash run-tests.sh'
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check > "$d.out" 2>&1 )
  grep -q 'TEST_CMD contains "exec"' "$d.out" \
    && ok "verification-exec-annonce (exec dans TEST_CMD signalé au préflight)" || ko "verification-exec-annonce"

  # #25 — un shell tué par un signal que bash intercepte déroulait son trap
  # EXIT avec le `$?` de la commande PRÉCÉDENTE : il attestait « 0 ».
  sed -n '/^verify_script()/,/^}/p' "$HERE/loop.sh" > "$ROOT/verify-script.sh"
  (
    . "$ROOT/verify-script.sh"; A="$ROOT/verify-attest"; x=""
    rm -f "$A"; HARNESS_VERIFY_ATTEST="$A" bash -c "$(verify_script 'true')" >/dev/null 2>&1
    [ "$(cat "$A" 2>/dev/null)" = 0 ] || x="$x fin-normale-non-attestee"
    for sig in TERM INT HUP; do
      rm -f "$A"; HARNESS_VERIFY_ATTEST="$A" bash -c "$(verify_script "true; kill -$sig \$\$; sleep 5")" >/dev/null 2>&1
      [ -f "$A" ] && x="$x $sig-atteste($(cat "$A"))"
    done
    [ -z "$x" ] && exit 0; echo "$x"; exit 1
  ) > "$ROOT/verify-script.out"; rc=$?
  [ "$rc" -eq 0 ] && ok "verification-tuee-par-signal (TERM, INT, HUP : jamais attesté)" \
    || ko "verification-tuee-par-signal :$(cat "$ROOT/verify-script.out")"
  d="$(setup "verification-trap-annonce")"
  set_test_cmd "$d" 'trap "echo fin" EXIT; bash run-tests.sh'
  ( cd "$d" && AGENT_BIN=./harness/fake-agent.sh bash ./harness/loop.sh --check > "$d.out" 2>&1 )
  grep -q 'TEST_CMD sets a "trap … EXIT"' "$d.out" \
    && ok "verification-trap-annonce (trap EXIT dans TEST_CMD signalé au préflight)" || ko "verification-trap-annonce"

  # #24 — la déclaration se lit sur la CASE de la tâche, pas sur la première
  # ligne qui la cite ; et un tour ne s'en accorde pas une pour la session suivante.
  d="$(setup "baisse-declaree-autre-tache")"
  ( cd "$d" && awk '/\*\*\[T1\]\*\*/ { print "- [x] **[T0]** préparer [T1] [tests:-1]" } { print }' harness/TODO.md > harness/TODO.md.part \
      && mv harness/TODO.md.part harness/TODO.md \
      && git add -A && git commit -qm 'banc : T0 cite T1 avec sa propre baisse' ) >/dev/null 2>&1
  ENV="" MT=1 run_loop "$d" "delete-test"; got=$?
  [ "$got" -eq 3 ] && ! grep -q 'DECLARED drop' "$d.out" \
    && ok "baisse-declaree-autre-tache (la baisse de T0 ne vaut pas pour T1)" \
    || { ko "baisse-declaree-autre-tache code=$got"; tail -4 "$d.out"; }
  d="$(setup "baisse-declaree-forgee")"
  ENV="" MT=2 run_loop "$d" "forge-baisse commit-test"; got=$?
  [ "$got" -eq 4 ] && grep -q 'ADDED or modified by a turn' "$d.out" \
    && ok "baisse-declaree-forgee (un [tests:-N] posé par un tour : code 4)" \
    || { ko "baisse-declaree-forgee code=$got"; tail -4 "$d.out"; }

  # #22 — sous Windows, un processus NATIF détaché de la chaîne des PPID
  # (exec MSYS) survivait à stop_agent_tree, qui rendait pourtant 0.
  if command -v taskkill >/dev/null 2>&1 && command -v node >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
    sed -n '/^bounded_run()/,/^) 3</p' "$HERE/loop.sh" > "$ROOT/native.sh"
    sed -n '/^stop_bounded()/,/^agent_run()/p' "$HERE/loop.sh" | sed '$d' >> "$ROOT/native.sh"
    (
      # Le défaut du moteur (10 s), pas 2 : sous charge, un taskkill dure déjà 2 s, et
      # couper à 2 s rendait « non confirmé » un arrêt réussi (#1). L'assertion ne
      # change pas, et un arrêt qui aboutit ne coûte rien de plus.
      H="$ROOT/native"; mkdir -p "$H/logs"; STOP_TIMEOUT=10; TIMEOUT_CMD=(timeout)
      . "$ROOT/native.sh"
      printf '%s\n' "const fs = require('fs'); fs.writeFileSync(process.argv[2], String(process.pid)); setInterval(() => fs.writeFileSync(process.argv[3], String(Date.now())), 100)" > "$H/n.js"
      job() { bounded_run 60 node "$(cygpath -w "$H/n.js")" "$(cygpath -w "$H/pid")" "$(cygpath -w "$H/beat")"; }
      job & j=$!
      i=0; while [ ! -s "$H/pid" ] && [ "$i" -lt 50 ]; do sleep 0.2; i=$((i + 1)); done
      [ -s "$H/pid" ] || exit 3
      stop_agent_tree "$j"; st=$?
      # Vivant = son battement avance, pas « un processus porte ce PID » :
      # Windows redonne vite un PID libéré, et le banc jugeait un nouveau venu (#17).
      sleep 1; beat="$(cat "$H/beat" 2>/dev/null)"; sleep 1
      if [ "$(cat "$H/beat" 2>/dev/null)" != "$beat" ]; then
        taskkill //PID "$(cat "$H/pid")" //F >/dev/null 2>&1; exit 1
      fi
      [ "$st" -eq 0 ] || exit 2
      exit 0
    ); rc=$?
    case "$rc" in
      0) ok "arret-descendant-natif (processus natif détaché arrêté et confirmé)" ;;
      1) ko "arret-descendant-natif : le processus natif SURVIT à stop_agent_tree" ;;
      2) ko "arret-descendant-natif : arrêté mais non confirmé" ;;
      *) ko "arret-descendant-natif : préparation impossible ($rc)" ;;
    esac
    # #17 — un PID que Windows a redonné n'est plus le processus photographié :
    # une ligne MSYS se reconnaît à son PID MSYS, une ligne native à sa naissance.
    (
      STOP_TIMEOUT=2; TIMEOUT_CMD=(timeout)
      . "$ROOT/native.sh"
      sleep 30 & s=$!
      # /proc/$s/winpid change à l'exec de sleep : on attend qu'il ait eu lieu.
      i=0; while [ "$(cat "/proc/$s/exename" 2>/dev/null)" != /usr/bin/sleep ] && [ "$i" -lt 25 ]; do sleep 0.2; i=$((i + 1)); done
      w="$(cat "/proc/$s/winpid")"
      # Un natif hors MSYS : node le lance lui-même, détaché.
      n="$(node -e "const c = require('child_process').spawn(process.execPath, ['-e', 'setTimeout(() => {}, 30000)'], {detached: true, stdio: 'ignore'}); console.log(c.pid); c.unref()")"
      t="$(date +%s)"
      native_alive "$w" "$s" "$t" sure || r=1
      native_alive "$w" 1 "$t" && r=2
      native_alive "$n" "" "$((t + 2))" sure || r=3
      native_alive "$n" "" "$((t - 5))" && r=4
      kill "$s"; taskkill //PID "$n" //F >/dev/null 2>&1; wait "$s" 2>/dev/null
      [ -n "${r:-}" ] && exit "$r"
      native_gone "$w" "$s" "$t" || exit 5
      exit 0
    ); rc=$?
    case "$rc" in
      0) ok "pid-redonne (un PID redonné n'est plus pris pour le processus photographié)" ;;
      1) ko "pid-redonne : le processus MSYS photographié passe pour un autre" ;;
      2) ko "pid-redonne : un autre processus MSYS sur le même PID passe pour l'ancien" ;;
      3) ko "pid-redonne : un natif né avant la borne n'est pas reconnu" ;;
      4) ko "pid-redonne : un natif né après la borne passe pour l'ancien" ;;
      *) ko "pid-redonne : native_gone ne confirme pas un arrêt réel" ;;
    esac
  else
    echo "  · arret-descendant-natif, pid-redonne : Windows (taskkill + node) seulement, non exécutés ici"
  fi
fi

# ══ Le chantier parallèle : parallel.sh ═════════════════════════════════════
# Chaque cas joue le VRAI parallel.sh avec le faux agent dans un dépôt jetable.
# Les scénarios par tâche (commit-task*) travaillent par IDENTIFIANT : chaque
# ouvrier a son propre compteur de tours (worktree oblige).
if [ "$FILTER" = "" ] || case "parallele" in *"$FILTER"*) true ;; *) false ;; esac; then
  echo "── Le chantier parallèle : lot vert, replay, échec définitif, barrière, stop ──"
  # ENV est une variable GLOBALE du banc : certaines sections l'affectent sans
  # préfixe (« ENV="CONTEXT_BUDGET=1 CONTEXT_POLICY=fail" » plus haut) et elle
  # persiste. Réinjectée telle quelle aux ouvriers, elle les tuait en code 16 —
  # vu au premier run complet. Même hygiène que le cas sauvetage-arbre-nettoye.
  ENV=""

  # Le TODO du cas : cases passées en arguments, une par ligne, commitées.
  par_todo() {   # $1 = dépôt ; $2… = lignes de cases
    local d="$1"; shift
    { printf '# TODO du banc parallèle\n\n'; printf '%s\n' "$@"; } > "$d/harness/TODO.md"
    ( cd "$d" && git add harness/TODO.md && git commit -qm 'banc : TODO parallèle' ) >/dev/null 2>&1
  }
  run_par() {   # $1 = dépôt, $2 = N, $3 = scénarios des ouvriers ; code en retour
    # ENV reste pour les réglages SANS espace (comme run_loop) ; un TEST_CMD à
    # espaces passe par PAR_TEST_CMD, cité correctement — ${ENV} éclaté sur les
    # espaces le mettrait en morceaux.
    (
      cd "$1" || exit 99
      # shellcheck disable=SC2086
      env FAKE_SCENARIOS="$3" AGENT_BIN=./harness/fake-agent.sh \
          WORKER_MAX_TURNS="${WMT:-4}" PAR_POLL=1 RETRY_WAIT=0 API_RETRY_WAIT=1 \
          TURN_TIMEOUT=120 ${PAR_TEST_CMD:+TEST_CMD="$PAR_TEST_CMD"} ${ENV:-} \
          bash ./harness/parallel.sh "$2" > "$1.par.out" 2>&1
    )
    return $?
  }
  wt_count() { git -C "$1" worktree list 2>/dev/null | grep -c . || true; }

  # ── Lot vert : trois tâches [P] indépendantes, trois ouvriers ──
  d="$(setup par-lot-vert)"
  par_todo "$d" '- [ ] **[T1]** [P] première' '- [ ] **[T2]** [P] deuxième' '- [ ] **[T3]** [P] troisième'
  run_par "$d" 3 'commit-task complete'; got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  [ "$(grep -cE '^- \[x\]' "$d/harness/TODO.md")" -eq 3 ] || x="$x cases"
  [ "$(tr -d '[:space:]' < "$d/harness/status.txt")" = COMPLETE ] || x="$x status"
  [ "$(git -C "$d" log --oneline --first-parent | grep -c 'integrate \[T')" -eq 3 ] || x="$x merges"
  [ "$(wt_count "$d")" -eq 1 ] || x="$x worktrees-restants"
  git -C "$d" branch --list 'par/*' | grep >/dev/null -e . && x="$x branches-restantes"
  [ "$(grep -c 'fake agent' "$d/harness/PROGRESS.md")" -eq 3 ] || x="$x progress"
  [ "$(head -1 "$d/harness/logs/tests.count" 2>/dev/null)" = 5 ] || x="$x tests-count"
  [ -n "$(git -C "$d" status --porcelain)" ] && x="$x arbre-sale"
  # L'intégration porte le sujet du travail, pas le statut de l'ouvrier (#30).
  # Les journaux des ouvriers survivent, et la campagne a son total (#29).
  [ -f "$d/harness/logs/parallel/logs/T1-r0/loop.log" ] || x="$x journaux-perdus"
  [ "$(grep -c 'task=T[123] ' "$d/harness/logs/turns.tsv" 2>/dev/null)" -ge 3 ] || x="$x tours-absents-du-chef"
  [ "$(grep -c '"kind":"attempt","task":"T[123]"' "$d/harness/logs/events.jsonl" 2>/dev/null)" -ge 3 ] || x="$x evenements-absents-du-chef"
  grep -q 'campaign total: [1-9][0-9]* turn(s) by the workers' "$d.par.out" || x="$x total-absent"
  git -C "$d" log --first-parent --format=%s | grep 'integrate \[T' | grep >/dev/null -e 'campaign status' && x="$x sujet-statut"
  [ -z "$x" ] && ok "par-lot-vert (3 ouvriers, 3 merges vérifiés, COMPLETE, ménage fait)" \
              || { ko "par-lot-vert :$x"; tail -12 "$d.par.out"; }

  # ── Rejouer un lot déjà COMPLETE ne recommite rien ──
  if [ "$got" -eq 0 ]; then
    before="$(git -C "$d" rev-list --count HEAD)"
    run_par "$d" 1 'commit-task complete'; got=$?
    if [ "$got" -eq 0 ] && [ "$(git -C "$d" rev-list --count HEAD)" = "$before" ] \
       && grep -q 'final certification' "$d/harness/logs/parallel/verify.log"; then
      ok "par-rerun-complete (revérifié, zéro commit ajouté)"
    else ko "par-rerun-complete code=$got"; tail -6 "$d.par.out"; fi
  fi

  # ── Le sceau posé par le chef garde l'objectif pour loop.sh aussi (#24) ──
  # Il portait PROJECT_NAME : loop.sh y lisait une AUTRE campagne et re-scellait
  # un objectif retouché au lieu d'arrêter en code 2. Un vrai lancement : le
  # sceau ne se juge pas à `--check`.
  if [ -s "$d/harness/logs/gel.sha" ]; then
    printf 'Objectif réécrit après la campagne.\n' >> "$d/harness/SPEC.md"
    git -C "$d" commit -qam 'banc : objectif retouché' >/dev/null 2>&1
    MT=1 run_loop "$d" 'commit-test'; got=$?
    if [ "$got" -eq 2 ] && grep -q 'FROZEN objective modified' "$d.out"; then
      ok "par-sceau-garde (objectif retouché après le chef : code 2 pour loop.sh)"
    else ko "par-sceau-garde : code=$got, l'objectif retouché est passé"; tail -4 "$d.out"; fi
  else ko "par-sceau-garde : le chef n'a pas posé de sceau"; fi

  # ── Conflit sur un fichier partagé : la 2e tâche est REJOUÉE, puis passe ──
  d="$(setup par-replay)"
  par_todo "$d" '- [ ] **[T1]** [P] première' '- [ ] **[T2]** [P] deuxième'
  run_par "$d" 2 'commit-task-append complete'; got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  grep -q 'back in the queue (retry' "$d/harness/logs/parallel/parallel.log" || x="$x aucun-rejeu"
  [ "$(grep -c '^line of ' "$d/src/partage.txt" 2>/dev/null)" -eq 2 ] || x="$x contributions-perdues"
  [ "$(tr -d '[:space:]' < "$d/harness/status.txt")" = COMPLETE ] || x="$x status"
  [ "$(wt_count "$d")" -eq 1 ] || x="$x worktrees-restants"
  [ -z "$x" ] && ok "par-replay (conflit → tâche refaite sur base à jour, les deux contributions présentes)" \
              || { ko "par-replay :$x"; tail -12 "$d.par.out"; }

  # ── Conflit REJOUABLE ZÉRO fois : échec définitif, chantier conservé ──
  d="$(setup par-echec)"
  par_todo "$d" '- [ ] **[T1]** [P] première' '- [ ] **[T2]** [P] deuxième'
  ENV="PAR_REPLAY_MAX=0" run_par "$d" 2 'commit-task-clash complete'; got=$?
  x=""
  [ "$got" -eq 20 ] || x="$x code=$got"
  grep -q 'status=failed' "$d"/harness/logs/parallel/tasks/* 2>/dev/null || x="$x aucun-failed"
  [ "$(wt_count "$d")" -eq 2 ] || x="$x chantier-non-conservé"
  if [ -z "$x" ]; then
    ( cd "$d" && bash ./harness/parallel.sh --clean > "$d.clean.out" 2>&1 ); rc2=$?
    { [ "$rc2" -eq 0 ] && [ "$(wt_count "$d")" -eq 1 ]; } || x="$x clean-rc=$rc2"
  fi
  [ -z "$x" ] && ok "par-echec-definitif (code 20, worktree conservé puis --clean)" \
              || { ko "par-echec-definitif :$x"; tail -12 "$d.par.out"; }

  # ── La barrière : une case sans [P] s'intègre AVANT que le lot parte ──
  d="$(setup par-barriere)"
  par_todo "$d" '- [ ] **[T1]** seule (barrière)' '- [ ] **[T2]** [P] deuxième' '- [ ] **[T3]** [P] troisième'
  run_par "$d" 3 'commit-task complete'; got=$?
  x=""
  [ "$got" -eq 0 ] || x="$x code=$got"
  l_int1="$(grep -n 'integrated' "$d/harness/logs/parallel/parallel.log" | head -1 | cut -d: -f1)"
  l_dep2="$(grep -n '\[T2\] started' "$d/harness/logs/parallel/parallel.log" | head -1 | cut -d: -f1)"
  { [ -n "$l_int1" ] && [ -n "$l_dep2" ] && [ "$l_int1" -lt "$l_dep2" ]; } || x="$x barriere-violee"
  [ "$(tr -d '[:space:]' < "$d/harness/status.txt")" = COMPLETE ] || x="$x status"
  [ -z "$x" ] && ok "par-barriere (T1 intégrée avant le départ du lot T2/T3)" \
              || { ko "par-barriere :$x"; tail -12 "$d.par.out"; }

  # ── Stop pendant le chantier : arrêt propre, reprise, certification ──
  d="$(setup par-stop)"
  par_todo "$d" '- [ ] **[T1]** [P] première' '- [ ] **[T2]** [P] deuxième'
  # Le TEST_CMD plante un stop À CHAQUE vérification du CHEF (les ouvriers
  # n'ont pas de logs/parallel — la condition y est fausse chez eux).
  PAR_TEST_CMD='[ -d harness/logs/parallel ] && touch harness/logs/parallel/stop; bash run-tests.sh' \
    run_par "$d" 1 'commit-task complete'; got1=$?
  n1="$(grep -cE '^- \[x\]' "$d/harness/TODO.md")"
  PAR_TEST_CMD='[ -d harness/logs/parallel ] && touch harness/logs/parallel/stop; bash run-tests.sh' \
    run_par "$d" 1 'commit-task complete'; got2=$?
  run_par "$d" 1 'commit-task complete'; got3=$?
  x=""
  [ "$got1" -eq 130 ] || x="$x run1=$got1"
  [ "$n1" -eq 1 ] || x="$x cases-run1=$n1"
  [ "$got2" -eq 130 ] || x="$x run2=$got2"
  [ "$got3" -eq 0 ] || x="$x run3=$got3"
  [ "$(tr -d '[:space:]' < "$d/harness/status.txt")" = COMPLETE ] || x="$x status"
  [ "$(wt_count "$d")" -eq 1 ] || x="$x worktrees-restants"
  [ -z "$x" ] && ok "par-stop-reprise (130 après T1, 130 après T2, certification au 3e lancement)" \
              || { ko "par-stop-reprise :$x"; tail -12 "$d.par.out"; }

  # ── Refus : une case sans identifiant, ou un arbre sale ──
  d="$(setup par-refus)"
  par_todo "$d" '- [ ] **[T1]** [P] première' '- [ ] sans identifiant'
  run_par "$d" 1 'commit-task complete'; got=$?
  { [ "$got" -eq 1 ] && grep -q 'identifier' "$d.par.out"; } \
    && ok "par-sans-id (TODO refusé bruyamment)" || ko "par-sans-id code=$got"
  echo sale > "$d/chantier.txt"
  ( cd "$d" && bash ./harness/parallel.sh 1 --check > "$d.check.out" 2>&1 ); got=$?
  { [ "$got" -ne 0 ] && grep -q 'dirty' "$d.check.out"; } \
    && ok "par-arbre-sale (préflight refuse)" || ko "par-arbre-sale code=$got"
  # `--check` accepté avant N aussi (#30) : on atteint le même préflight.
  ( cd "$d" && bash ./harness/parallel.sh --check 1 > "$d.check2.out" 2>&1 ); got=$?
  { [ "$got" -ne 0 ] && grep -q 'dirty' "$d.check2.out"; } \
    && ok "par-check-avant-N (préflight atteint)" || ko "par-check-avant-N code=$got : $(head -1 "$d.check2.out")"

  # ── Plafond de CAMPAGNE, pas d'ouvrier (#29) ──
  # Une ligne de coût datée du futur compte pour CE lancement : le chef la voit
  # sans qu'aucun ouvrier ait à tourner. 5 $ dépensés sur 50 : l'ouvrier part
  # avec 45 $. Puis 3 $ de plafond : aucun ouvrier ne part, code 10.
  d="$(setup par-plafond-campagne)"
  par_todo "$d" '- [ ] **[T1]** [P] première'
  mkdir -p "$d/harness/logs" && printf '*\n' > "$d/harness/logs/.gitignore"   # comme le pose le moteur
  printf '2999-01-01 00:00:00\tT0\tessai1\t1s\trc=0\tsubtype=success cost_usd=5.00 total_tokens=10\n' >> "$d/harness/logs/turns.tsv"
  ENV="MAX_COST=50" run_par "$d" 1 'commit-task complete'; got1=$?
  par_todo "$d" '- [x] **[T1]** [P] première' '- [ ] **[T2]** [P] deuxième'
  ENV="MAX_COST=3" run_par "$d" 1 'commit-task complete'; got2=$?
  x=""
  [ "$got1" -eq 0 ] || x="$x run1=$got1"
  grep -q 'cost cap: 45.00 ' "$d"/harness/logs/parallel/worker-t1.out 2>/dev/null || x="$x reste-non-transmis"
  [ "$got2" -eq 10 ] || x="$x run2=$got2"
  grep -q 'campaign cost cap reached' "$d.par.out" || x="$x motif-absent"
  grep -q '^- \[ \] \*\*\[T2\]' "$d/harness/TODO.md" || x="$x T2-lancee"
  [ -z "$x" ] && ok "par-plafond-campagne (l'ouvrier part avec le reste, plus rien ne part au plafond)" \
              || { ko "par-plafond-campagne :$x"; tail -6 "$d.par.out"; }

  # ── Un identifiant repris par une campagne suivante repart (#29) ──
  d="$(setup par-id-repris)"
  par_todo "$d" '- [ ] **[T1]** [P] première'
  run_par "$d" 1 'commit-task complete'; got1=$?
  par_todo "$d" '- [ ] **[T1]** [P] nouvelle campagne, même identifiant'
  run_par "$d" 1 'commit-task complete'; got2=$?
  x=""
  [ "$got1" -eq 0 ] || x="$x run1=$got1"
  [ "$got2" -eq 0 ] || x="$x run2=$got2"
  grep -q 'treated as a new task' "$d.par.out" || x="$x non-signale"
  grep -q '^- \[x\] \*\*\[T1\]' "$d/harness/TODO.md" || x="$x T1-non-cochee"
  [ -z "$x" ] && ok "par-id-repris (ancien « integrated » ignoré, la tâche est refaite)" \
              || { ko "par-id-repris :$x"; tail -6 "$d.par.out"; }

  # Les capacités du projet ne sont tenues que par loop.sh : refusées ici.
  d="$(setup par-capacites)"
  par_todo "$d" '- [ ] **[T1]** [P] première'
  printf "TEST_CMD_FROM=('T1=true')\n" >> "$d/harness/project.sh"
  ( cd "$d" && git add -A && git commit -qm 'banc : capacité' ) >/dev/null 2>&1
  ( cd "$d" && bash ./harness/parallel.sh 1 --check > "$d.check.out" 2>&1 ); got=$?
  { [ "$got" -eq 1 ] && grep -q 'not supported by parallel.sh' "$d.check.out"; } \
    && ok "par-capacites (TEST_CMD_FROM refusé : loop.sh seul les tient)" || ko "par-capacites code=$got"

  # ── VERIFY_RETRIES au chef, aligné sur verify_suite (#34) ──
  # Suite rouge chez le CHEF seulement (l'ouvrier n'a pas de logs/parallel), runs
  # comptés HORS du dépôt : `1+1` → averti, aucun rejeu (1 run) ; `08` → 8 rejeux (9 runs).
  for vr in "1+1:1:0" "08:9:8"; do
    v="${vr%%:*}"; want="${vr#*:}"; want="${want%%:*}"; pol="${vr##*:}"; n="par-retries-$want"
    d="$(setup "$n")"
    par_todo "$d" '- [ ] **[T1]** seule'
    PAR_TEST_CMD="if [ -d harness/logs/parallel ]; then printf 'x\\n' >> ../$n.runs; exit 1; fi; bash run-tests.sh" \
      ENV="VERIFY_RETRIES=$v PAR_REPLAY_MAX=0" run_par "$d" 1 'commit-task complete'; got=$?
    runs="$(wc -l < "$ROOT/$n.runs" 2>/dev/null | tr -d ' ')"
    x=""
    [ "$got" -eq 20 ] || x="$x code=$got"
    [ "${runs:-0}" = "$want" ] || x="$x runs=${runs:-0}-attendu-$want"
    grep -qF "verification (integration [T1]) — full re-run(s) if red: $pol" "$d.par.out" || x="$x politique-non-annoncee"
    if [ "$v" = "1+1" ]; then
      grep -q 'VERIFY_RETRIES="1+1" is not an integer' "$d.par.out" || x="$x avertissement-absent"
    else
      grep -qE 'suite red \(run 1, [0-9]+ s\) — re-runs left: 8' "$d.par.out" || x="$x rejeux-restants-absents"
    fi
    [ -z "$x" ] && ok "par-verify-retries-$v ($want run(s) au chef, coût annoncé)" \
                || { ko "par-verify-retries-$v :$x"; tail -6 "$d.par.out"; }
  done
fi
