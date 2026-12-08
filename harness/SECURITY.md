# Security

## Threat model

harness-loop runs a coding agent unattended, so it starts the agent CLI with
its permission prompts disabled:

- **Claude Code** runs with `--dangerously-skip-permissions`: within a turn the
  agent can run any command, with your user's rights;
- **Codex** runs with `approval_policy="never"` inside its own `workspace-write`
  sandbox (`read-only` for the reviewer).

What the harness does:

- passes a **tool denylist** to Claude Code (`DISALLOWED` in `project.sh`: web,
  scheduling and messaging tools by default) — this reduces what the agent can
  reach; **it is not a sandbox**;
- verifies every turn **after the fact**: tests, test count, task list, frozen
  objective, branch, and an independent read-only review;
- stops on cost, token and duration caps.

What it does not do: confine the agent. So:

- run campaigns in a **VM, a container or a dedicated machine**, not on a
  workstation holding credentials you care about;
- work on a **dedicated branch**, and review before merging;
- give the agent only the credentials the task needs.

The local monitor binds to `127.0.0.1`, refuses foreign `Host` headers, serves
only files under the harness folder, and loads no external resource.

## Reporting a vulnerability

Please report vulnerabilities privately through
[GitHub security advisories](https://github.com/MicheHak/harness-loop/security/advisories/new),
not in a public issue. You will get an answer within a week.
