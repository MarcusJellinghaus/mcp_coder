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

- **Cycle** `hub/core/cycles/interactive_launch.py` (H1 `Cycle`, `toggle="interactive"`, default 2 min, D-08). The engine runs it once per interval with the enabled repos (D-28: global Launch interactive on, no `--no-launch`, repo Show and Launch interactive on); `--no-launch` (D-26) empties the set for this run, toggle shown off, `hub.json` unchanged. One call to G2's `run_launch_cycle(repo_names, vscodeclaude_config, *, max_sessions, cleanup=True, enabled_repos=ctx.repos, cached_issues_by_repo=<from the snapshot>, …)`: cleanup → restart → `apply_assessments(write_audit=True)` → launch, with `max_sessions` from `load_vscodeclaude_config()`.
  - The hub's cached issues (snapshot) are passed in; no re-fetch.
  - `enabled_repos` limits restart, cleanup and launch to those repos; `max_sessions` still counts every repo's active sessions (G2).
  - `CycleResult` carries `LaunchCycleResult.outcomes` (started / restarted / deleted / skipped + reason, time); a small read-only source `hub/core/sources/launch_outcomes.py` exposes them as row facts, and the `next_action` contributor adds "launches next cycle" / "skipped: <reason>" to `why`.
  - A rate limit stops the cycle as the CLI does (H1 pauses GitHub sources and cycles).
- **One log line per launch** (R-83), logger `mcp_coder.hub.launch`, INFO: `interactive <repo>#<n> <status>: started|restarted|deleted|skipped (<reason>)`.
- **Toggles** (H1's schema, D-28): global Launch interactive in H1's `TOOLBAR_TOGGLES` (key `launch.interactive`); per repo in the dialog (`repos.<name>.interactive`). No key of F1's own.
- **Repo settings entries** registered in H1's `REPO_SETTINGS` (H1 builds the dialog shell): Show (`repos.<name>.show`), Launch interactive (`repos.<name>.interactive`), `auto_merge` read-only (`load_repo_config(name)`). F4 registers Launch bot independently. Show off pauses the repo (R-60, H1).
- **Open session** (R-50): row action `open_session` in `hub/core/actions/`: brings up an existing session's VS Code window, or starts / restarts the session for an eligible issue through the same `workflows/vscodeclaude` calls the cycle uses. Applies to rows with a session or a session-eligible status.
- **IDE / assistant table** (D-06, prepares R-107): today `launch_vscode` (`session_launch.py`) hard-codes `code`, `build_claude_argv` (`session_setup.py`) hard-codes `claude`, the prompt argv passes `--llm-method claude` (`session_setup.py:156`), and detection hard-codes VS Code (`VSCODE_PROCESS_NAMES` and window-title matching in `detection.py`). Replace all of them with one lookup table in `workflows/vscodeclaude` keyed by IDE / assistant, defaulting to `vscode` / `claude`. No setting, no dialog entry, no `hub.json` keys: only these two work today, and a setting with one valid value is just UI. The setting (global with per-repo override) comes with the first second IDE or assistant (e.g. iCoder, Copilot CLI); the table makes it one small change.
- **Force-delete folder** (R-65): row action `delete_session_folder` in `hub/core/actions/` (`confirm` text names folder and git status; dirty → "uncommitted changes will be lost"). Applies to rows with a session whose verdict is not active. Uses `delete_session_folder(session, workspace_base)` (`cleanup.py`), which already queues a locked folder in `.to_be_deleted`.
- Docs: `docs/coordinator-vscodeclaude.md` describes the hub as the replacement for the `.bat` loop.

## Requirements covered

- R-60, R-61, R-64 — Show and Launch interactive toggles in the repo dialog, read-only `auto_merge`.
- R-62 — launch + cleanup cycle, pausable.
- R-65 — force-delete with confirmation.
- R-50 — open session (row action).
- R-83 — one log line per launch (interactive part).
- R-107 — prepared only: the lookup table; the setting itself is Phase 3 (D-06).

## Out of scope

Launch bot toggle and cycle (F4); GitHub link, chore issues, Verify and "open session" per repo in the dialog (F12); removing the CLI command and `.bat` loop (P1); context-menu double-click mapping (F7); the IDE / assistant setting (R-107: Phase 3, once a second IDE or assistant works).

## Acceptance criteria

- [ ] With Launch interactive on, the hub starts, restarts and cleans up sessions as `mcp-coder vscodeclaude launch --cleanup` would, for enabled repos only.
- [ ] Sessions of repos with the toggle off are neither restarted nor deleted.
- [ ] With `--no-launch` no session is started, restarted or deleted, whatever `hub.json` says; the saved toggles are unchanged after exit.
- [ ] Each launch, restart, delete and skip writes exactly one `mcp_coder.hub.launch` line.
- [ ] Repo dialog changes persist in `hub.json` (H1's `repos` / `launch` keys) and take effect without restart; Show off → no polling and no launch for that repo.
- [ ] Open session brings up or starts the session of the row.
- [ ] Force-delete asks for confirmation and removes folder, workspace file and session record; a locked folder ends in `.to_be_deleted` with a message.
- [ ] `code`, `claude`, `--llm-method claude` and the VS Code detection names come from the lookup table (defaults `vscode` / `claude`); sessions launch and are detected as before from the hub and the CLI.
- [ ] Unit tests: cycle with injected `run_launch_cycle` (repo set and cached issues passed through; outcomes become log lines and facts); lookup table defaults.
- [ ] One `hub_ui_integration` test: the repo dialog shows F1's entries and the context menu shows `open_session` / `delete_session_folder` on a scripted snapshot (H1 fixtures).

## Decisions

- Applied: D-06 (IDE / assistant: lookup table now, setting when a second option exists), D-08, D-14, D-26 (`--no-launch`), D-28 (one toggle rule and schema, one run per interval), D-94.
- To settle in analysis: cycle interval default.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-60..R-65, R-83, R-107), docs/hub/architecture.md (§3 extension points, §4 launch toggles, §5 persistence), docs/hub/open-decisions.md (D-06).
- Epic {{EPIC}}; depends on {{H1}} (and G2's move, via H1); blocks {{F12}}, {{F13}}, {{P1}}.
