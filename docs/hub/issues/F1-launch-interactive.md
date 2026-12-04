<!--
title: Hub: launch interactive sessions (replaces the vscodeclaude .bat loop)
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: F1
depends_on: [H1]
blocks: [F12, P1]
-->

**Blocked by** {{H1}}. Part of epic {{EPIC}} (step F1).

## Purpose

Interactive sessions are started today by `mcp-coder vscodeclaude launch` in a `.bat` loop. After this issue the hub runs the same launch + cleanup cycle on a timer, per repo where Launch interactive is on, and logs one line per launch. The `.bat` loop is no longer needed.

## Scope

- **Cycle** `hub/core/cycles/interactive_launch.py` (H1 `Cycle`, default 2 min, D-08): runs only when the global toggle is on; `enabled_for(repo)` reads the per-repo toggle. Calls G2's launch orchestration in `workflows/vscodeclaude` (today the body of `execute_coordinator_vscodeclaude` in `cli/commands/coordinator/commands_vscodeclaude.py`): `build_assessments` → `cleanup_stale_sessions(dry_run=False)` → `restart_closed_sessions` → `apply_assessments(write_audit=True)` → `process_eligible_issues` per repo with `max_sessions` from `load_vscodeclaude_config()`.
  - Pass the hub's cached issues (from the snapshot) instead of re-fetching.
  - Restart, cleanup and launch touch only sessions and issues of repos with Launch interactive on; filter the assessments by `session["repo"]`.
  - `CycleResult` carries the last outcome per issue (started / restarted / deleted / skipped + reason, time); a small read-only source `hub/core/sources/launch_outcomes.py` exposes it as row facts, and the `next_action` contributor adds "launches next cycle" / "skipped: <reason>" to `why`.
  - A rate limit stops the cycle as the CLI does (H1 pauses GitHub sources and cycles).
- **One log line per launch** (R-83), logger `mcp_coder.hub.launch`, INFO: `interactive <repo>#<n> <status>: started|restarted|deleted|skipped (<reason>)`.
- **Toggles**: global Launch interactive checkbox next to the filters; per repo in the dialog. `hub.json` key `interactive`: `{"enabled": bool, "ide": str, "assistant": str, "repos": {<name>: {"enabled": bool, "ide"?: str, "assistant"?: str}}}`.
- **Repo settings entries** registered in H1's `REPO_SETTINGS` (H1 builds the dialog shell): Show (`repos.<name>.show`), Launch interactive, `auto_merge` read-only (`load_repo_config(name)`). F4 registers Launch bot independently. A repo with every toggle off is paused: `issue_cache` skips it (R-60).
- **IDE / assistant** (R-107, D-06): global setting with per-repo override. Today `launch_vscode` (`session_launch.py`) hard-codes `code` and `build_claude_argv` (`session_setup.py`) hard-codes `claude`; put both behind one lookup table in `workflows/vscodeclaude` keyed by IDE / assistant and thread the choice through `prepare_and_launch_session`. Values working today: `vscode` / `claude`.
- **Force-delete folder** (R-65): row action `delete_session_folder` in `hub/core/actions/` (`confirm` text names folder and git status; dirty → "uncommitted changes will be lost"). Applies to rows with a session whose verdict is not active. Uses `delete_session_folder(session, workspace_base)` (`cleanup.py`), which already queues a locked folder in `.to_be_deleted`.
- Docs: `docs/coordinator-vscodeclaude.md` describes the hub as the replacement for the `.bat` loop.

## Requirements covered

- R-60, R-61, R-64 — Show and Launch interactive toggles in the repo dialog, read-only `auto_merge`.
- R-62 — launch + cleanup cycle, pausable.
- R-65 — force-delete with confirmation.
- R-83 — one log line per launch (interactive part).
- R-107 — IDE / assistant, global with per-repo override.

## Out of scope

Launch bot toggle and cycle (F4); GitHub link, chore issues, Verify and "open session" per repo in the dialog (F12); removing the CLI command and `.bat` loop (P1); context-menu double-click mapping (F7).

## Acceptance criteria

- [ ] With Launch interactive on, the hub starts, restarts and cleans up sessions as `mcp-coder vscodeclaude launch --cleanup` would, for enabled repos only.
- [ ] Sessions of repos with the toggle off are neither restarted nor deleted.
- [ ] Each launch, restart, delete and skip writes exactly one `mcp_coder.hub.launch` line.
- [ ] Repo dialog changes persist in `hub.json` and take effect without restart; all toggles off → no polling for that repo.
- [ ] Force-delete asks for confirmation and removes folder, workspace file and session record; a locked folder ends in `.to_be_deleted` with a message.
- [ ] IDE / assistant resolve per repo (override) or globally; the CLI path is unchanged.
- [ ] Unit tests: cycle with injected orchestration; repo filtering of assessments; settings resolution.

## Decisions

- Applied: D-06 (IDE / assistant global + per-repo), D-08, D-14, D-94.
- To settle in analysis: cycle interval default; whether iCoder is added as an assistant here or later (the table makes it one entry); whether the CLI should also read the IDE / assistant setting.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-60..R-65, R-83, R-107), docs/hub/architecture.md (§3 extension points, §4 launch toggles, §5 persistence).
- Epic {{EPIC}}; depends on {{H1}} (and G2's move, via H1); blocks {{F12}}, {{P1}}.
