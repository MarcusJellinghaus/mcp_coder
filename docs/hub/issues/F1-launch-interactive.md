<!--
title: Hub: launch interactive sessions (replaces the vscodeclaude .bat loop)
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: F1
depends_on: [H1a]
blocks: [F13, P1]
-->

**Blocked by** {{H1a}}. Part of epic {{EPIC}} (step F1).

## Purpose

Interactive sessions are started today by `mcp-coder vscodeclaude launch` in a `.bat` loop. After this issue the hub runs the same launch + cleanup cycle on a timer, per repo where Launch interactive is on, and logs one line per launch. The `.bat` loop is no longer needed.

## Scope

- **Cycle** `hub/core/cycles/interactive_launch.py` (H1a `Cycle`, `toggle="interactive"`, default 2 min, D-08). The engine runs it once per interval with the enabled repos (D-28: global Launch interactive on, no `--no-launch`, repo Show and Launch interactive on); `--no-launch` (D-26) empties the set for this run, toggle shown off, `hub.json` unchanged. One call to G2's `run_launch_cycle(repo_names, vscodeclaude_config, *, max_sessions, cleanup=True, enabled_repos=ctx.repos, cached_issues_by_repo=<from the snapshot>, …)`: cleanup → restart → `apply_assessments(write_audit=True)` → launch, with `max_sessions` from `load_vscodeclaude_config()`.
  - The hub's cached issues (snapshot) are passed in; no re-fetch.
  - `enabled_repos` limits restart, cleanup and launch to those repos; `max_sessions` still counts every repo's active sessions (G2).
  - `CycleResult` carries `LaunchCycleResult.outcomes` (started / restarted / deleted / skipped + reason, time); a small read-only source `hub/core/sources/launch_outcomes.py` exposes them as row facts, and the `next_action` contributor adds "launches next cycle" / "skipped: <reason>" to `why`.
  - A rate limit stops the cycle as the CLI does (H1a pauses GitHub sources and cycles).
- **One log line per launch** (R-83), logger `mcp_coder.hub.launch`, INFO: `interactive <repo>#<n> <status>: started|restarted|deleted|skipped (<reason>)`.
- **Toggles** (H1a's schema, D-28): global Launch interactive in H1a's `TOOLBAR_TOGGLES` (key `launch.interactive`); per repo in the dialog (`repos.<name>.interactive`). No key of F1's own.
- **Repo settings entries** registered in H1a's `REPO_SETTINGS` (H1b renders the dialog; H1a registers Show and its pause rule): Launch interactive (`repos.<name>.interactive`), `auto_merge` read-only (`load_repo_config(name)`). F4 registers Launch bot independently.
- **Open session** (R-50): row action `open_session` in `hub/core/actions/`. Applies to open rows of configured repos and to rows with a session.
  - Session exists → `launch_vscode(get_workspace_file_path(...))` without the status file (`session_launch.py`): `code <workspace>` focuses the window that already has the workspace open (analytical: confirm in analysis; only if it opens a second window is new focus code needed).
  - No session, session-eligible row → the normal launch Launch interactive would make for that issue: `prepare_and_launch_session(..., is_intervention=False)` with the same branch lookup, so the session gets the status's commands. Not `run_intervention`: `--intervene` starts a bare `claude` with a warning banner and no commands (`session_setup.orchestrate`), a different session than the issue would get. Settle in analysis whether a manual start counts against `max_sessions`.
  - No session, row not session-eligible → G2's `run_intervention` (today's `--intervene` path), unchanged; the confirmation names it an intervention session.
- **Footer segment** `hub/core/footer/sessions.py`: "sessions N / max_sessions" (the CLI's capacity line) and the last cycle run (time, result).
- **Force-delete folder** (R-65): row action `delete_session_folder` in `hub/core/actions/`, reusing `delete_session_folder(session, workspace_base)` (`cleanup.py`); new: the confirmation text (folder, git status; dirty → "uncommitted changes will be lost"). Applies to rows with a session whose verdict is not active.
- Session launch itself is unchanged: no change to `workflows/vscodeclaude` beyond G2's move.
- Docs: `docs/coordinator-vscodeclaude.md` describes the hub as the replacement for the `.bat` loop, and says to run only one of the two (the sessions file has no lock; the hub shows a duplicate session as dark red).

## Requirements covered

- R-60, R-61, R-64 — Launch interactive toggles (global and in the repo dialog), read-only `auto_merge`.
- R-62 — launch + cleanup cycle, pausable.
- R-65 — force-delete with confirmation.
- R-50 — open session (row action).
- R-83 — one log line per launch (interactive part).

## Out of scope

Launch bot toggle and cycle (F4); GitHub link, chore issues, Verify and "open session" per repo in the dialog (F12); removing the CLI command and `.bat` loop (P1); context-menu double-click mapping (F7); the IDE / assistant lookup table and setting (R-107: Phase 3, D-06); a lock on the sessions file (run only one of `.bat` loop / Launch interactive).

## Acceptance criteria

- [ ] With Launch interactive on, the hub starts, restarts and cleans up sessions as `mcp-coder vscodeclaude launch --cleanup` would, for enabled repos only.
- [ ] Sessions of repos with the toggle off are neither restarted nor deleted.
- [ ] With `--no-launch` no session is started, restarted or deleted, whatever `hub.json` says; the saved toggles are unchanged after exit.
- [ ] Each launch, restart, delete and skip writes exactly one `mcp_coder.hub.launch` line.
- [ ] Repo dialog changes persist in `hub.json` (H1a's `repos` / `launch` keys) and take effect without restart; Show off → no polling and no launch for that repo.
- [ ] Open session brings an existing session's window to the front; on an eligible row without a session it starts the same session Launch interactive would (status commands, not intervention mode); elsewhere it starts an intervention session through `run_intervention`.
- [ ] Force-delete asks for confirmation and removes folder, workspace file and session record; a locked folder ends in `.to_be_deleted` with a message.
- [ ] The footer shows sessions N / max_sessions and the last cycle run.
- [ ] Sessions launch and are detected exactly as with `mcp-coder vscodeclaude launch` (no change in `workflows/vscodeclaude` beyond G2).
- [ ] Unit tests: cycle with injected `run_launch_cycle` (repo set and cached issues passed through; outcomes become log lines and facts).
- [ ] One `hub_ui_integration` test: the repo dialog shows F1's entries and the context menu shows `open_session` / `delete_session_folder` on a scripted snapshot (H1b fixtures).

## Decisions

- Applied: D-06 (IDE / assistant: nothing in F1; table and setting come together in Phase 3), D-08, D-14, D-26 (`--no-launch`), D-28 (one toggle rule and schema, one run per interval), D-94.
- To settle in analysis: cycle interval default.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-60..R-65, R-83), docs/hub/architecture.md (§3 extension points, §4 launch toggles, §5 persistence), docs/hub/open-decisions.md (D-94).
- Epic {{EPIC}}; depends on {{H1a}} (and G2's move, via H1a); its `hub_ui_integration` test uses {{H1b}}'s fixtures; blocks {{F13}}, {{P1}}.
