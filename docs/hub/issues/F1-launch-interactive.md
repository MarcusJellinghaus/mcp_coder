<!--
title: Hub: launch interactive sessions (replaces the vscodeclaude .bat loop)
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: F1
depends_on: [H1]
blocks: [F12, F13, P1]
-->

**Blocked by** {{H1}}. Part of epic {{EPIC}} (step F1).

## Purpose

Interactive sessions are started today by `mcp-coder vscodeclaude launch` in a `.bat` loop. After this issue the hub runs the same launch + cleanup cycle on a timer, per repo where Launch interactive is on, and logs one line per launch. The `.bat` loop is no longer needed.

## Scope

- **Cycle** `hub/core/cycles/interactive_launch.py` (H1 `Cycle`, default 2 min, D-08): runs only when the global toggle is on and `CycleContext.options.no_launch` is false (`mcp-coder hub --no-launch`, D-26: off for this run, toggle shown off, `hub.json` unchanged); `enabled_for(repo)` reads the per-repo toggle. Calls G2's launch orchestration in `workflows/vscodeclaude` (today the body of `execute_coordinator_vscodeclaude` in `cli/commands/coordinator/commands_vscodeclaude.py`): `build_assessments` → `cleanup_stale_sessions(dry_run=False)` → `restart_closed_sessions` → `apply_assessments(write_audit=True)` → `process_eligible_issues` per repo with `max_sessions` from `load_vscodeclaude_config()`.
  - Pass the hub's cached issues (from the snapshot) instead of re-fetching.
  - Restart, cleanup and launch touch only sessions and issues of repos with Launch interactive on; filter the assessments by `session["repo"]`.
  - `CycleResult` carries the last outcome per issue (started / restarted / deleted / skipped + reason, time); a small read-only source `hub/core/sources/launch_outcomes.py` exposes it as row facts, and the `next_action` contributor adds "launches next cycle" / "skipped: <reason>" to `why`.
  - A rate limit stops the cycle as the CLI does (H1 pauses GitHub sources and cycles).
- **One log line per launch** (R-83), logger `mcp_coder.hub.launch`, INFO: `interactive <repo>#<n> <status>: started|restarted|deleted|skipped (<reason>)`.
- **Toggles**: global Launch interactive checkbox next to the filters; per repo in the dialog. `hub.json` key `interactive`: `{"enabled": bool, "repos": {<name>: {"enabled": bool}}}`.
- **Repo settings entries** registered in H1's `REPO_SETTINGS` (H1 builds the dialog shell): Show (`repos.<name>.show`), Launch interactive, `auto_merge` read-only (`load_repo_config(name)`). F4 registers Launch bot independently. A repo with every toggle off is paused: `issue_cache` skips it (R-60).
- **IDE / assistant table** (D-06, prepares R-107): today `launch_vscode` (`session_launch.py`) hard-codes `code` and `build_claude_argv` (`session_setup.py`) hard-codes `claude`. Replace both with one lookup table in `workflows/vscodeclaude` keyed by IDE / assistant, defaulting to `vscode` / `claude`. No setting, no dialog entry, no `hub.json` keys: only these two work today, and a setting with one valid value is just UI. The setting (global with per-repo override) comes with the first second IDE or assistant (e.g. iCoder, Copilot CLI); the table makes it one small change.
- **Force-delete folder** (R-65): row action `delete_session_folder` in `hub/core/actions/` (`confirm` text names folder and git status; dirty → "uncommitted changes will be lost"). Applies to rows with a session whose verdict is not active. Uses `delete_session_folder(session, workspace_base)` (`cleanup.py`), which already queues a locked folder in `.to_be_deleted`.
- Docs: `docs/coordinator-vscodeclaude.md` describes the hub as the replacement for the `.bat` loop.

## Requirements covered

- R-60, R-61, R-64 — Show and Launch interactive toggles in the repo dialog, read-only `auto_merge`.
- R-62 — launch + cleanup cycle, pausable.
- R-65 — force-delete with confirmation.
- R-83 — one log line per launch (interactive part).
- R-107 — prepared only: the lookup table; the setting itself is Phase 3 (D-06).

## Out of scope

Launch bot toggle and cycle (F4); GitHub link, chore issues, Verify and "open session" per repo in the dialog (F12); removing the CLI command and `.bat` loop (P1); context-menu double-click mapping (F7); the IDE / assistant setting (R-107: Phase 3, once a second IDE or assistant works).

## Acceptance criteria

- [ ] With Launch interactive on, the hub starts, restarts and cleans up sessions as `mcp-coder vscodeclaude launch --cleanup` would, for enabled repos only.
- [ ] Sessions of repos with the toggle off are neither restarted nor deleted.
- [ ] With `--no-launch` no session is started, restarted or deleted, whatever `hub.json` says; the saved toggles are unchanged after exit.
- [ ] Each launch, restart, delete and skip writes exactly one `mcp_coder.hub.launch` line.
- [ ] Repo dialog changes persist in `hub.json` and take effect without restart; all toggles off → no polling for that repo.
- [ ] Force-delete asks for confirmation and removes folder, workspace file and session record; a locked folder ends in `.to_be_deleted` with a message.
- [ ] `code` and `claude` come from the lookup table (defaults `vscode` / `claude`); sessions launch as before from the hub and the CLI.
- [ ] Unit tests: cycle with injected orchestration; repo filtering of assessments; lookup table defaults.

## Decisions

- Applied: D-06 (IDE / assistant: lookup table now, setting when a second option exists), D-08, D-14, D-26 (`--no-launch`), D-94.
- To settle in analysis: cycle interval default.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-60..R-65, R-83, R-107), docs/hub/architecture.md (§3 extension points, §4 launch toggles, §5 persistence), docs/hub/open-decisions.md (D-06).
- Epic {{EPIC}}; depends on {{H1}} (and G2's move, via H1); blocks {{F12}}, {{F13}}, {{P1}}.
