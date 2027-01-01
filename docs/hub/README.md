# Hub

The hub is a window showing the active work of all configured repos: per row the status, PR, Jenkins build, session and next action, with actions in the row's context menu.

## When to use it

Use the hub when you work on single issues assigned to you. To have one session work through an epic or a list of issues, use [`/epic_run`](../processes-prompts/development-process.md#hub-and-epic_run).

## What it needs

```bash
pip install "mcp-coder[hub]"
mcp-coder hub
```

In `~/.mcp_coder/config.toml` ([Configuration](../configuration/config.md)):

- a `[coordinator.repos.<name>]` section per repo
- `[vscodeclaude]` for interactive sessions
- `[jenkins]` for bot runs

## Launch interactive and Launch bot

Both toolbar switches are **off by default and have to be switched on**. Each repo also has its own toggle for each in Settings → Repos… (on by default).

- **Launch interactive** opens VS Code Claude sessions for issues that need a human and are assigned to you; it opens none for other issues. Details: [VSCodeClaude](../coordinator-vscodeclaude.md).
- **Launch bot** does the coordinator's job: it starts the automated steps as Jenkins jobs, so it needs Jenkins, and checks open PRs.

## Who runs the bot work

| Way | Setup |
|---|---|
| Hub only | Launch bot on, no scheduled job |
| Scheduled job only | `mcp-coder coordinator --all` runs on a schedule; hub closed or Launch bot off |
| Both | Only when the hub and the Jenkins agent share the same `~/.mcp_coder` ([dispatch lock](../repository-setup/jenkins.md#dispatch-lock)) |

## More

- [VSCodeClaude](../coordinator-vscodeclaude.md): sessions, issue selection, dispatch
- [`mcp-coder hub`](../cli-reference.md#hub): command options
- [Configuration](../configuration/config.md)
- [Development Process](../processes-prompts/development-process.md): stages, labels, slash commands

## Design documents

| Document | Contents |
|---|---|
| [requirements.md](requirements.md) | Purpose, terms, what goes where, requirements (`R-nn`, `N-nn`) |
| [architecture.md](architecture.md) | Layers, core model, extension points, runtime, persistence, logging, testing |
| [data-model.md](data-model.md) | Reference for core types and fields: identity keys, entities, sources, layers, rules |
| [implementation-plan.md](implementation-plan.md) | Step IDs mapped to their GitHub issues |
| [mcp-workspace-improvements.md](mcp-workspace-improvements.md) | Changes needed in mcp-workspace (items `W-n`, steps `MW1`–`MW3`) |
| [open-decisions.md](open-decisions.md) | Decided questions (`D-nn`) |
| [watch-contract.md](watch-contract.md) | Contract of mcp-coder watch: modes, line formats, exit codes, deliberate differences (WX-nn), scenarios (WC-nn) |
| [data-inventory/](data-inventory/README.md) | Field-by-field analysis of sources, owners and gaps (snapshot) |

Work is tracked in epic [#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561) (label `hub`); the issues are the source of truth for scope.
