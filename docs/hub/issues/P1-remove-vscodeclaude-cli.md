<!--
title: Remove the vscodeclaude launch / status CLI and retire the .bat loop
repo: MarcusJellinghaus/mcp_coder
labels: [refactor, vscodeclaude, CLI, documentation]
step: P1
depends_on: [F1, H1b]
blocks: []
-->

**Blocked by** {{F1}}, {{H1b}}. Part of epic {{EPIC}} (step P1, Phase 2).

## Purpose

Once the hub launches and cleans up interactive sessions (F1) and shows their status (H1a, H1b), `mcp-coder vscodeclaude launch` / `status` and the local `.bat` loop that calls them in a cycle are dead weight. After this issue there is one way to run interactive sessions: the hub. The orchestration code stays; only the CLI front-end and its docs go.

## Scope

The commands are `mcp-coder vscodeclaude launch` and `mcp-coder vscodeclaude status`.

**Code to remove** (after G2 the logic lives in `workflows/vscodeclaude`; only the CLI layer goes):
- `src/mcp_coder/cli/interactive_parsers.py`: `add_vscodeclaude_parsers` (keep `add_icoder_parser`).
- `src/mcp_coder/cli/main.py`: imports of `execute_coordinator_vscodeclaude*`, `add_vscodeclaude_parsers(subparsers)`, `_handle_vscodeclaude_command`, the `args.command == "vscodeclaude"` route.
- `src/mcp_coder/cli/command_catalog.py`: `"vscodeclaude launch"` / `"vscodeclaude status"` in `COMMAND_DESCRIPTIONS` and in the interactive category list.
- `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py` and its exports in `cli/commands/coordinator/__init__.py`.
- `workflows/vscodeclaude/status.py` `display_status_table` and its re-export in `workflows/vscodeclaude/__init__.py`, if nothing but the status CLI uses it after H1a. Keep the `--explain` signals if the hub's why-tooltip (R-15) uses them.

**Keep**: `workflows/vscodeclaude` (detect, assess, launch, cleanup, sessions file), the `[vscodeclaude]` config section, `.vscodeclaude_start.bat/.sh` and `.vscodeclaude_status.txt` (per-session files — not the `.bat` loop), `update_gitignore` used by `mcp-coder init`.

**Tests to remove or move** (behaviour of workflow logic moves to `tests/workflows/vscodeclaude/` if G2 has not already):
- `tests/cli/commands/coordinator/test_vscodeclaude_cli.py`, `test_vscodeclaude_rate_limit.py`, `test_vscodeclaude_trust.py`.
- vscodeclaude cases in `tests/cli/test_main.py` and `tests/cli/commands/test_help.py`.
- With `display_status_table`: `tests/workflows/vscodeclaude/test_status_display*.py`, `test_status_untrusted.py`, the status parts of `test_closed_issues_integration.py`, `test_explain.py`, `test_active_set_invariant.py` (check each: keep what tests assessment, drop what tests the table).

**Docs to change**:
- `docs/cli-reference.md`: rows and sections `vscodeclaude launch` / `vscodeclaude status`; the `coordinator` section's remark about `vscodeclaude launch`.
- `docs/coordinator-vscodeclaude.md`: rewrite as the hub's interactive-session doc (selection, folders, cleanup, rate limits) or fold into the hub docs; drop CLI examples and the `status` / `--explain` / `--cleanup` usage.
- `README.md` (getting-started step 2), `docs/architecture/architecture.md` (Interactive sessions), `docs/processes-prompts/development-process.md` (Interactive LLM sessions), `docs/repository-setup/github.md` (untrusted-body table, lookup count), `docs/configuration/project-config.md` (`setup` row): replace the CLI with the hub.
- **Retiring the `.bat` loop**: it is a local script outside this repo. Add a short migration note (hub docs or release notes): stop the loop, start `mcp-coder hub`, turn on Launch interactive; existing session folders and the sessions file are picked up as they are.

## Requirements covered

- Phase 2 removal (requirements §5, D-15, D-93): `vscodeclaude` CLI and the `.bat` loop.

## Out of scope

- Coordinator CLI and the scheduled job: P2.
- `Overview` label: P3.

## Acceptance criteria

- [ ] `mcp-coder vscodeclaude …` is gone from parser, help and catalog; `mcp-coder help` lists no vscodeclaude commands.
- [ ] No module under `cli/` imports vscodeclaude launch / status code; the hub still launches, restarts and cleans up sessions.
- [ ] Removed tests either covered CLI-only behaviour or moved to `tests/workflows/vscodeclaude/`.
- [ ] No doc mentions `vscodeclaude launch` / `status` except a migration note; links into `coordinator-vscodeclaude.md` still resolve.
- [ ] pylint, mypy, pytest, lint-imports, vulture green (no orphaned helpers).

## Decisions

- D-15 / D-93 decided: Phase 2 removes the vscodeclaude CLI.
- Open: keep `coordinator-vscodeclaude.md` under a new name or merge into hub docs. Settle in analysis.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (§5 Phases), `docs/hub/architecture.md` (§9 Phase 2), `docs/hub/open-decisions.md` (D-15, D-93).
- Epic {{EPIC}}; depends on {{F1}} (Launch interactive in the hub), {{H1b}} (the window that replaces `vscodeclaude status`); G2 moved the orchestration out of `cli`.
