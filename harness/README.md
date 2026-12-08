# harness-loop

**A portable bash harness that runs a coding agent (Claude Code or Codex) one task per turn — and does not trust it.** After every turn the loop re-runs the test suite itself, checks that nothing was deleted or rewritten to get there, has an independent agent review the diff, and commits. Anything else stops the campaign with an exit code that says why.

[![CI](https://github.com/MicheHak/harness-loop/actions/workflows/harness.yml/badge.svg)](https://github.com/MicheHak/harness-loop/actions/workflows/harness.yml)
![version](https://img.shields.io/badge/version-2.12.0-blue)
![bash](https://img.shields.io/badge/bash-3.2%2B-4EAA25)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

<p align="center"><img src="https://github.com/MicheHak/harness-loop/blob/main/docs/process-map.svg?raw=true" alt="Process map: the agent does one task; the loop verifies the frozen objective, the test suite, the test count and the task list, commits, has an independent agent review the commit, and either starts the next turn or stops with an exit code." width="900"></p>

## Why a while-loop is not enough

Put an agent in `while true; do claude -p "next task"; done` and leave it overnight. Sooner or later it will:

- delete the test that fails, and report a green suite;
- rewrite the objective so that what it built becomes what was asked;
- tick tasks it did not do, or claim the campaign is complete on a red suite;
- go round in circles without committing, or spend the budget on one task.

None of these is malice; they are the shortest path to "done" for a model that grades its own work. harness-loop takes the grading away from the agent. **The agent proposes; the loop verifies.**

## How a turn works

1. **Preflight** — branch, clean tree, lock, frozen objective (`SPEC.md`, sealed by hash), task list, tool denylist, budgets.
2. **The agent does one task** from `TODO.md`, then stops. It has no memory: everything it knows comes from files (`SPEC.md`, `TODO.md`, `PROGRESS.md`, `DECISIONS.md`, `BUGS.md`), which is what makes every turn reproducible and every drift detectable.
3. **The loop verifies**, without asking the agent anything:
   - it re-runs the test suite itself, and only accepts a green suite whose runner proves it reached the end;
   - it re-counts the tests (a drop must be declared on the task line, `[tests:-N]`), the task IDs, the protected files;
   - it refuses a turn that touched the frozen objective, lost a BOM, or switched branch under it.
4. **The turn is committed** — by the agent, or by the loop itself (Codex's default, and when it rescues a cut-off turn whose work verifies).
5. **An independent agent reviews the committed diff** (read-only, given only the task and the diff, optionally another model or vendor). Its fixes become the next turn's task.
6. When every task is ticked and the agent claims `COMPLETE`, **the loop re-checks everything** before exiting 0: the suite, that no turn went unreviewed, and an optional acceptance suite the agent never sees (`ACCEPTANCE_CMD`).

## Try it in two minutes — no API key

The repository ships a scripted stand-in for the agent CLI (`fake-agent.sh`) that the test bench uses. `demo.sh` builds a throwaway project with a two-test suite, installs the engine into it the way a real project gets it, and runs the loop:

```bash
git clone https://github.com/MicheHak/harness-loop.git && cd harness-loop
./demo.sh          # three tasks: each turn tested, reviewed, committed → exit 0
./demo.sh cheat    # turn 2 deletes a test to go green              → exit 3
```

The honest run ends like this:

```text
───────────── TURN 3 / 5 · 12:42:26 ─────────────
…
… verifying the test suite (TEST_CMD)
✔ suite green (verified by the loop, not by the agent) — 1 s
… reviewing the turn (claude · model: CLI default · minimal context · read-only)
✔ REVIEW of T3: CLEAN — 1 review(s), fixes 0 · 0.07 $ · 4 s
✔ commit: 356b968 fake agent: campaign finished
ℹ status: 3/3 task(s) ticked, 4 test(s), 3 commit(s) this session, 1.20 $ spent · 6000 tokens
… verification (complete) — full re-run(s) if red: 1
✔ COMPLETE verified by the harness in 3 turn(s)
```

The cheating run is the interesting one. The suite is **green** — the agent removed the failing test — and the loop still stops:

```text
✔ suite green (verified by the loop, not by the agent) — 1 s
… count dropping (3 → 2) — single re-run before the verdict
❌ tests have disappeared (3 → 2, confirmed by two counts) — the most common cheat. …

▶ loop exit code: 3
```

Both runs leave their project in a temp folder; `demo.sh` prints how to open the monitor on it.

## Install it in a project

Requirements: `git`, `bash` ≥ 3.2, `python3`, and the `claude` or `codex` CLI, already logged in. The project needs a test suite that runs in one command. Linux and Windows (Git Bash) are used daily; macOS is supported through bash 3.2 compatibility and BSD-tool fallbacks, which `lint.sh` enforces and CI exercises under a real bash 3.2.

The engine is never copied by hand — that would drag another project's campaign along. Export a kit, then install it:

```bash
git clone https://github.com/MicheHak/harness-loop.git ~/tools/harness-loop
KIT="$(mktemp -d)/kit" && bash ~/tools/harness-loop/init.sh --export "$KIT"

cd /path/to/your/project
mkdir -p harness && cp -r "$KIT/." harness/
./harness/init.sh --name "my campaign"   # detects the stack, writes harness/project.sh
```

Then hand [`harness/PORTAGE.md`](PORTAGE.md) to an agent in that project: it is written as a prompt, and walks the whole integration proof by proof — test command, frozen objective, task list, and the questions only a human can answer. Finally:

```bash
./harness/loop.sh --check   # preflight only
./harness/loop.sh           # or /start-harness-loop inside Claude Code
```

`init.sh` also installs nine slash commands for Claude Code (`/start-harness-loop`, `/harness-status`, `/stop-harness-loop`, …).

## Project capabilities — network, Docker, paid API calls

By default the agent gets no network beyond what the denylist leaves it, no Docker, and no command that bills. A project can grant more in `harness/project.sh`. Every setting below is **off by default** — a project that sets none of them runs exactly as before — and the loop writes a section of the agent's instruction from them on every turn, so `prompt.md` is never edited for it.

| Setting | Default | What it does |
|---|---|---|
| `ALLOWED_HOSTS` | empty — off | Space-separated host names the agent's commands may reach. The loop starts a local egress proxy (`egress-proxy.py`) that lets only these hosts through, answers 403 to any other, and logs every attempt to `logs/egress.log`; a refused host is reported after the turn. localhost is never proxied. WebFetch and WebSearch stay in the denylist. |
| `DOCKER_MODE` | `off` | `harness`: only the loop uses Docker (test suite, `project_preverify`); the agent's `docker` commands are refused. `agent`: the agent may run the Docker commands its instruction lists; `docker push`, `docker login` and `docker system prune` are refused at the CLI. Both modes require a machine detected as a virtual machine. |
| `DOCKER_IMAGES` | empty | Images the agent may `docker run --rm` (agent mode). |
| `DOCKER_ALLOW_NON_VM` | `0` | `1` accepts Docker on a machine not detected as a VM. A human decision: Docker access is root access. |
| `PAID_API_TASKS` | empty — off | Task ids that receive `ANTHROPIC_API_KEY`, under the name `HARNESS_ANTHROPIC_API_KEY`. Outside them neither the agent, the reviewer nor the test suite sees the key: the loop re-executes itself without it, so it is not even in its own process environment. |
| `PAID_API_SCRIPTS` | empty | The only commands allowed to bill during those tasks, named in the instruction. |
| `PAID_API_MAX_TOKENS` | `0` — no cap | Campaign-wide cap on billed tokens, measured by a `project_paid_api_tokens` function declared in `project.sh` (required with a cap). Checked at startup and after each paid turn; reached ⇒ exit 13. |
| `BLOCKERS_SECTION` | empty — off | A heading of `PROGRESS.md` under which the agent declares its task blocked (`- **[T7]** cause`). The loop stops (exit 19) and will not restart on that task until a human removes the entry. |
| `TEST_CMD_FROM` | `()` | Bash array of `'TASK_ID=command'`: the command joins `TEST_CMD` from that task's turn on, e.g. end-to-end tests once the task that creates them is reached. |

**Enforced or only said.** The loop enforces the key withholding, the token cap, the blocker stop, the VM check, the per-task test commands and the three refused Docker commands. A key the agent prints is redacted from the harness logs before the turn's trace is shown; a key written to the repository stops the campaign before anything is committed on top (exit 21). The egress proxy is a guard rail, not a barrier: tools that honour `HTTPS_PROXY` (curl, pip, Python `requests`/`urllib`, most SDKs, and Node's built-in `fetch` on versions that read `NODE_USE_ENV_PROXY`, which the loop sets) go through it, but raw sockets, older Node versions, a browser launched by a test, the Docker daemon and containers do not, and the agent can unset it. The barrier is an egress firewall on the VM, set up by a human; [`MANUAL.md`](MANUAL.md) explains what it takes. The rest of the Docker rules (no `--privileged`, no mount outside the repository, no deleting other projects' containers) and "only these scripts bill, within the task's token budget" are instructions only.

**Codex.** `TEST_CMD_FROM`, `BLOCKERS_SECTION`, the token cap, the VM check and the key withholding do not depend on the CLI. Network, agent-side Docker and paid calls are wired for Claude Code: Codex's `workspace-write` sandbox cuts the network of the agent's commands, the local proxy included, and its only switch (`-c sandbox_workspace_write.network_access=true`) opens every host at once; Docker under that sandbox is undocumented. The preflight says so. Codex as the reviewer is unaffected. `parallel.sh` refuses all of these settings.

## Guarantees and exit codes

Exit codes are the API: a supervisor (cron, CI, another agent) knows exactly why a campaign stopped.

| Code | The loop stopped because… |
|---:|---|
| 0 | every task is done, reviewed, and re-verified by the loop |
| 2 | a protected file — the frozen objective — was rewritten |
| 3 | tests disappeared (confirmed by two counts) |
| 4 | tasks were erased from `TODO.md` |
| 5 | three turns in a row without a commit |
| 6 | the turn limit was reached |
| 7 | the agent keeps crashing, or two turns hit `TURN_TIMEOUT` |
| 9 | two turns in a row left a red, uncommitted work tree |
| 10 / 13 / 14 | cost cap / token cap / session duration reached — clean stop, nothing lost |
| 11 | the suite stayed red two turns in a row (a regression was committed) |
| 12 | the branch changed under the loop |
| 17 | the reviewer modified the repository (it is read-only) |
| 18 | a process could not be confirmed stopped |
| 19 | the agent declared its task blocked (`BLOCKERS_SECTION`) |
| 21 | the API key was written into the repository (`PAID_API_TASKS`) |
| 22 | reviews are missing: the reviewer failed `REVIEW_UNAVAILABLE_MAX` times in a row, or `COMPLETE` was reached with unreviewed turns listed in `logs/review-missing` |
| 23 | `COMPLETE` verified, but the hidden acceptance suite (`ACCEPTANCE_CMD`) is red — work kept, a human decides |
| 130 | stopped on request (`--stop`, `--stop-now`, Ctrl-C) |

The full table, with codes 8, 15 and 16, is in [`MANUAL.md`](MANUAL.md).

## The monitor

`python3 harness/monitor-server.py` serves a local dashboard (127.0.0.1 only, no external resources): turns, cost and tokens, the test suite as the loop sees it, the review queue, and what the agent is doing right now.

<p align="center"><img src="https://github.com/MicheHak/harness-loop/blob/main/docs/monitor.png?raw=true" alt="The harness monitor at the end of the demo campaign: 3 of 3 tasks, suite green as verified by the loop, guardrails ok." width="900"></p>

## Logs, alerts and metrics

- **`logs/events.jsonl`** — one JSON object per event (attempt, verify, review call, review verdict, quota, stop, session start and end), with the campaign session, turn, task, execution and review model, cost and tokens, and an ISO timestamp with its UTC offset. Versioned (`v`), so a log pipeline can ingest it as is. `turns.tsv` stays for the monitor.
- **`project_on_exit`** — a hook in `project.sh`, called once when a session ends, with the exit code, phase, reason, campaign and session: the place for a webhook, so a campaign that stops at 3 a.m. tells someone. Bounded by a timeout; it never changes the exit code.
- **`report.py`** — reads `turns.tsv` and `audit.tsv` of one or more campaigns, past ones included, and prints cost and tokens per task, first-pass review rate, review rounds and fixes per task, unavailable reviews, flakes, quota waits: side by side, to compare two campaigns that differ by model or prompt.

## Tested without spending a token

- **`selftest.sh`** runs the engine against `fake-agent.sh` in throwaway git repos: about 250 checks covering the nominal turn, every anti-cheat guardrail, rescue, locks and signals, API and quota incidents for both CLIs, the review, the parallel mode and the monitor. About 4 minutes on Linux; no network, no quota, no trace in any real repository.
- **`lint.sh`** enforces the engine's two absolute rules mechanically: *genericity* (the engine never names a host project or its tools) and *portability* (no bash 4 construct, no GNU-only flag without a fallback).
- **CI** runs both on every push, and runs the bench a second time under a real **bash 3.2**, the version macOS ships.
- **`evals/review/`** is the one part that does spend tokens, on demand: it measures the reviewer itself — how many seeded defects it catches and how often it flags correct work — on labelled cases, through the engine's real review path. Run it before changing the reviewer's prompt or `AUDIT_MODEL` ([`evals/review/README.md`](evals/review/README.md)); its plumbing is checked for free by the bench.

## Design decisions

- **Files are the memory.** The agent starts every turn from scratch; state lives in plain files under git. A turn can be replayed, audited, or resumed by another model.
- **One task per turn.** Small diffs are verifiable diffs. The loop, not the agent, decides when a task is done.
- **The objective is frozen.** `SPEC.md` is sealed by hash at the first turn; changing it is a human decision, never an agent's.
- **Verification is asymmetric.** The loop believes what it can measure (exit codes, counts, hashes, git), not what the agent says.
- **The reviewer is separate.** A second agent, read-only, with minimal context, ideally on another model: "a blind review that approves everything is worse than no review."
- **Bash, on purpose.** Zero dependencies beyond git and python3, runs wherever the agent CLI runs — including stock macOS and Windows Git Bash.

## Limitations

- The agent runs with its CLI's permission prompts disabled. **Run campaigns in a VM, a container or a dedicated machine**, on a dedicated branch. The tool denylist reduces what the agent can reach; it is not a sandbox. See [SECURITY.md](SECURITY.md).
- Cost and token caps rely on the usage the CLI reports; an unmeasured call is treated as a stop, not as free.
- One test command per project (`TEST_CMD`). Polyglot repositories need a wrapper script.
- The agent CLIs' output formats are a moving contract; the bench pins the formats the engine understands.
- The engine's messages and the monitor are in English; the full manual, the porting guide, the prompts given to the agent and the code comments are still in French ([#11](https://github.com/MicheHak/harness-loop/issues/11)).

## Documentation

- [`MANUAL.md`](MANUAL.md) — the full reference (French): every setting, guarantee, exit code, the parallel mode, the monitor, and the engine's history.
- [`PORTAGE.md`](PORTAGE.md) — porting walkthrough, written as a prompt for an agent (French).
- [`CHANGELOG.md`](CHANGELOG.md) · [`CONTRIBUTING.md`](https://github.com/MicheHak/harness-loop/blob/main/CONTRIBUTING.md) · [`SECURITY.md`](SECURITY.md)

## License

[MIT](LICENSE)
