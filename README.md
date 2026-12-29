# Agent FDE

**An AI "Forward Deployed Engineer" that interviews you about the agent you need, then writes the whole project for you.**

> Status: in development. Tested end to end against the real Anthropic API; not yet deployed behind a public domain. The app's UI, prompts and specs are in French. Documentation in French: [README.fr.md](README.fr.md).

![Live build: the workshop shows each file as the agent writes it](docs/captures/atelier-direct.png)

## Why

Most AI-agent projects fail before the first line of code: the need is vague, the scope is oversized, nobody wrote down the edge cases, the guardrails or how success will be measured. A Forward Deployed Engineer fixes that by sitting with the customer, asking the right questions and turning the answers into a buildable plan.

Agent FDE automates that loop:

1. **Discovery interview.** A streamed conversation (Claude Sonnet) that asks one question at a time, offers multiple-choice answers when they are predictable, challenges oversized requests and picks a project tier: **POC**, **Team** or **Production**.
2. **Validated brief.** The interview ends with a structured brief (JSON Schema plus business rules) that the user reviews and approves before anything is built.
3. **Autonomous build.** A tool-using agent (Claude Sonnet) writes the full project folder: scoping docs, process maps, architecture, guardrails, evals, code, Docker setup. It runs as a background task. A side **workshop** shows the build live: the file tree fills up, the current file is written in front of you (Markdown rendered, diagrams drawn when the file is done), and an animated agent cursor follows the text.
4. **Validator and adversarial review.** Before delivery, the folder must pass a deterministic validator (25 rules: structure, compose hardening, permissions of the generated agent, Mermaid grammar, handling of untrusted content, etc.). At every tier, a second, stronger model (Claude Opus) then checks it against the brief and reviews it as an attacker, as a user and from the business side (missed cases, wrong answers, failures). Blocking findings are sent back to the builder.
5. **Download** the result as a `.zip`, or ask for changes.

## Architecture

```mermaid
flowchart LR
    U["Browser"] -->|HTTPS| C["Caddy<br/>TLS, security headers"]
    C --> A["FastAPI<br/>REST + SSE"]
    A --> D["Discovery engine<br/>streaming, ask_user, set_level"]
    A --> B["Build engine<br/>background tool loop,<br/>token budget, compaction"]
    B --> V["Validator<br/>rules V1-V25"]
    B --> R["Adversarial review"]
    D --> S[("/data<br/>JSON sessions + files")]
    B --> S
    D -->|Messages API| X["Anthropic API"]
    B -->|tool use| X
    R --> X
```

| Choice | Why |
|---|---|
| FastAPI, one Uvicorn worker, JSON files on a volume | Zero infrastructure for a self-hosted tool serving a few dozen projects. Limits are documented. |
| Front end with no build step (vanilla JS, vendored `marked`, `DOMPurify`, `mermaid`) | Trivial deploy, strict CSP (`script-src 'self'`) |
| Prompts, tool schemas, brief schema and blueprints in `backend/app/resources/` and `backend/app/prompts/` | Nothing hard-coded. Behaviour is tuned without touching code. |
| Build tools restricted to a sandboxed `output/` folder (no shell, no network) | Prompt injection cannot reach the host |
| Hard caps on turns, tokens and concurrent builds | Bounded cost per build |

Main modules: [`discovery.py`](backend/app/discovery.py), [`build.py`](backend/app/build.py), [`blueprints.py`](backend/app/blueprints.py) (validator), [`review.py`](backend/app/review.py), [`untrusted_rules.py`](backend/app/untrusted_rules.py), [`tools.py`](backend/app/tools.py), [`llm.py`](backend/app/llm.py). Full design: [`specs/02-architecture.md`](specs/02-architecture.md).

## Evaluation

The product is measured, not just demoed. Each eval calls the real API and writes a dated report to [`docs/evals/`](docs/evals/).

- **Interview evals** ([runner](evals/run_interview_evals.py), [personas](evals/personas.jsonl)): six simulated users (marketing watch POC, support team, bank customer experience, oversized request, "I don't know", accounting). Deterministic checks D1-D9 (right tier, at most two questions per message, tier chosen early, question count in range, no secret ever requested, schema-valid brief, key facts preserved…) plus an LLM judge scoring question relevance, depth, challenge, brief fidelity and UX.
- **Dossier evals** ([runner](evals/run_dossier_evals.py)): build one folder per tier from a fixed brief, then check that the validator accepts it, the generated image builds and starts, the generated tests pass, every Mermaid diagram renders, and an LLM judge scores it (coherence, brief fidelity, proportionality, actionability, security).

Results so far, failures included:

| Report | Verdict | Notes |
|---|---|---|
| [Interview, 2026-12-08](docs/evals/entretien-2026-12-08.md) | Pass | Judge averages 4.0–5.0 / 5 |
| [Interview with multiple-choice questions, 2026-12-09](docs/evals/entretien-confirmation-2026-12-09.md) | Fail | UX: turns with choices but no surrounding text. Fixed in code (PR #6), not yet re-measured. |
| [Dossier POC and Team, 2026-12-08](docs/evals/dossier-2026-12-08.md) | Fail (token cap) | POC and Team passed their checks; the run hit the cumulative budget |
| [Dossier Production, 2026-12-08](docs/evals/dossier-production-2026-12-08.md) | Pass | |
| [Dossier POC, 2026-12-11, system design](docs/evals/dossier-poc-2026-12-11-conception.md) | Pass | After proportionality fixes for the POC tier |

Measured cost: about **1M tokens** for a POC build and **3M** for Team or Production, about **34 minutes** each. Details are in the "Coûts constatés" section of [README.fr.md](README.fr.md).

## How this was built

This repository is also an experiment in **spec-driven development with autonomous coding agents**. I wrote the specs and built the harness ([harness-loop](https://github.com/MicheHak/harness-loop)); Claude wrote the code.

```mermaid
flowchart LR
    S["Specs + task list<br/>(written by me, frozen)"] --> T["Implementer<br/>Claude Sonnet<br/>one task per turn"]
    T --> V["Harness verifies<br/>tests, test count,<br/>protected files"]
    V --> R["Independent review<br/>Claude Opus, read-only,<br/>sees task + diff only"]
    R -->|"fixes requested"| T
    R -->|"approved"| N["Next task"]
```

- **Specs, written by me** in [`specs/`](specs/) (about 2,600 lines): vision, FDE methodology, architecture, API, JSON schemas, agent prompts, threat model, eval protocol, definition of done, and a 14-step implementation plan in which each step lists the files to read, the tests to write and the commands that verify it.
- **Implementation, by Claude Sonnet**, one task per turn with no memory between turns, following [`AGENTS.md`](AGENTS.md): write the tests first, then the code, run the step's checks, and record decisions and deviations in [`PROGRESS.md`](PROGRESS.md). The agent cannot edit the specs, and an unexplained drop in the test count stops the run.
- **Verification and review, by the harness.** The harness is a separate open-source tool I built, [harness-loop](https://github.com/MicheHak/harness-loop). It re-runs the tests itself instead of trusting the agent. It then sends each committed diff to a separate, read-only Claude Opus reviewer. Fixes the reviewer requests become the next task, with at most 3 rounds. Network egress goes through an allowlist proxy, and paid API usage by evals is capped.
- **Steering, by evals.** Features F1–F13 (multiple-choice questions, progress estimation, hardening of generated folders, diagram quality, untrusted-content rules, POC proportionality, system-design sections) came from reading eval reports and real builds, then writing a new spec for each.

Numbers for the campaign (2026-12-08 to 2026-12-13): 63 implementer turns, 58 independent reviews, 69% of tasks approved on first review, 17 fix-up commits from review findings. Agent cost: about $20 for implementation and $18 for review.

## Quality

- 384 tests plus 30 browser tests (Playwright), **98% coverage** (CI threshold: 80%), no real API calls (scripted fake client).
- `ruff` lint, plus CI on every push: lint, tests, Docker image build.
- Threat review: each threat maps to the test or file that proves the mitigation ([`docs/securite.md`](docs/securite.md)).
- Container runs as non-root with a read-only filesystem. Caddy handles HTTPS, HSTS and CSP. Password compared in constant time, login rate-limited.

## Quick start

```bash
python3 -m venv .venv && make install
make demo          # http://localhost:8000, simulated answers, no API key needed
make test          # tests + coverage, no API calls
```

With a real key: `ANTHROPIC_API_KEY=... make dev`. To deploy on a VPS with Docker Compose and Caddy (five commands), see [README.fr.md](README.fr.md#installation).

## Known limitations

- Single worker: locks, queue and background tasks live in memory.
- Single shared password, no multi-user accounts.
- No document import: everything goes through the conversation.
- Builds are slow and token-heavy (see above). Costs are capped by configuration.
- Not yet verified on a VPS behind a real domain.
- The UI and generated folders are in French.

## License

No license yet: all rights reserved.
