# Summary — Hub: launch interactive sessions (#1572, epic #1561 step F1)

## Goal

The hub runs the vscodeclaude launch + cleanup cycle on a timer for every repo where
Launch interactive is on, logs one line per action, and offers two row actions
(Open session, Force-delete session folder). The `.bat` loop around
`mcp-coder vscodeclaude launch` is no longer needed.

## Architectural / design changes

All changes plug into H1a's extension points (sources, cycles, contributors,
actions, footer segments, toolbar toggles, repo settings). Nothing in `hub/ui`
changes; H1b already renders every registry used here.

1. **New cycle `interactive_launch`** (`hub/core/cycles/interactive_launch.py`).
   `toggle="interactive"`, `cost="github"`, interval 3 min. One call to G2's
   `run_launch_cycle` per run with:
   - `repo_names` = every configured section (`ctx.registry.refs`)
   - `enabled_repos` = the repos of `ctx.repos` that `issue_cache` has delivered
     (`snapshot.repos[name].last_fetched`), `cleanup=True`, `repo_filter=None`,
     `skip_github_install=False`, `log_level=logging.DEBUG`
   - `cached_issues_by_repo` built from the snapshot (no re-fetch)
   - an `outcomes` list
   - `max_sessions` from `load_vscodeclaude_config()`

   An undelivered repo stays in `repo_names`, so G2 leaves its sessions alone;
   a repo whose fetch keeps failing does not block the others. While no enabled
   repo has been delivered, `run_launch_cycle` is not called and the previous
   facts are carried over (first run: an empty `CycleResult`).
   Outcomes become row facts (`LAUNCH_OUTCOMES`, part name = cycle name). Sessions
   N / max becomes the cycle global fact `LAUNCH_CAPACITY`. A `GitHubRateLimitError`
   is caught: the partial facts and the rate limit are returned, and the previous
   `LAUNCH_CAPACITY` fact is copied from `ctx.snapshot`, so the cycle keeps no
   capacity memory. A run stopped before the G2 call (`ctx.stop`, also checked
   every `LOCK_POLL` seconds while waiting for `SESSIONS_LOCK`) returns the
   previous capacity fact and the previous row facts (kept on the instance), so
   nothing is wiped and quitting never waits for an `open_session` launch.
2. **Launch log** (`hub/core/cycles/launch_log.py`). Logger `mcp_coder.hub.launch`,
   INFO. Line format `<repo>[#<n>] <kind>[: reason]`, where `<repo>` is the
   outcome's `owner/repo`. `skipped` lines are logged only when they changed vs.
   the previous cycle. The memory is a `LaunchLog` instance owned by the cycle.
   Repo-level (capacity) reasons are compared without digits. The cycle logs in a
   `finally`, so outcomes before a rate limit are logged. `CycleResult.log_lines`
   stays empty.
3. **One lock rule** (`hub/core/interactive.py`):
   - `SESSIONS_LOCK` (process-local) and `session_change_locks(stop=None)`,
     which takes `SESSIONS_LOCK` then H1a's `DETECTION_LOCK`. With `stop` it
     waits for `SESSIONS_LOCK` in `LOCK_POLL`-second steps and yields `False`
     (no lock held) once `stop` is set.
   - The cycle and the delete action wrap their whole work in it. The order is
     written in one place. `open_session` takes `SESSIONS_LOCK` only: it runs no
     detection, and holding `DETECTION_LOCK` across git clone / setup would
     stall the `sessions` source.
   - The same module holds `snapshot_cache(...)`: snapshot → G2's
     `cached_issues_by_repo`, keyed by `RepoRef.full_name`, plus a
     `session["repo"]` alias where the spelling differs. Shared by the cycle and
     the delete action.
4. **Row contributor `interactive_session`** (`hub/core/assess/interactive_session.py`,
   order 310, after `next_action`/300). It writes one `SESSION_CELL` per row: a
   frozen `SessionCell` with the data the issue lists, plus two precomputed
   decisions, `open_mode` (`"workspace" | "launch" | "intervention" | None`) and
   `can_delete`.
   - All open / delete rules live in this one pure function, so the actions'
     `applies` / `confirm` are one-line cell reads.
   - Why-lines: "launches next cycle" and "skipped: <reason>". Both are shown
     only while the repo is in H1a's `cycle_repos("interactive", …)` (the current
     toggle state).
5. **Footer segment `sessions`** (`hub/core/footer/sessions.py`). Text:
   "sessions N / max" from `LAUNCH_CAPACITY`, or "sessions paused until HH:MM"
   during a rate-limit pause. Tooltip: the last cycle run (time, ok / rate-limited / error).
6. **Engine split + `long_running` pool**:
   - The action dispatch moves from `hub/core/engine.py` into
     `hub/core/engine_actions.py` (`ActionRunner`, like `CycleRunner` in
     `engine_cycles.py`). `engine.run_action` builds the `ActionContext` and
     delegates.
   - New field `Action.long_running: bool = False`. Long-running actions go to
     their own `DaemonWorkers("hub-action-long", 2)` with the same row / repo busy
     slots. Both action pools are joined up to `stop_timeout`.
7. **Row actions** (`hub/core/actions/sessions.py`, both `long_running=True`;
   delete under `session_change_locks()`, open under `SESSIONS_LOCK`):
   - `delete_session_folder`. It re-assesses the one session
     (`build_assessments([session], cache, fetch_missing=False)`), then calls G2's
     `delete_session_folder`. A locked folder ends in `.to_be_deleted` and the
     action returns `ok=False` with a message.
   - `open_session`, by `open_mode`:
     - `workspace`: `launch_vscode(get_workspace_file_path(...))`
     - `launch`: G2's `process_eligible_issues` for this one issue
       (`max_sessions=1, current_count=0`). This is the cycle's own per-issue
       launch path: eligibility, branch lookup, existing-session re-check, status
       commands, not intervention.
     - `intervention`: G2's `run_intervention`.
     - `launch` and `intervention` write one `mcp_coder.hub.launch` line per
       launch (R-83) with `format_outcome`: the collected `started` outcome,
       or `started: intervention` on exit code 0.
   - A rate limit inside an action is already turned into `ok=False` with the
     reset time by the engine (`_action_error`); no pause.
8. **Registrations**:
   - Toolbar toggle `launch_interactive` → `launch.interactive`.
   - Repo settings `interactive` (toggle, `repos.{repo}.interactive`) and
     `auto_merge` (read-only, read with `get_config_values` by section).
   - `--no-launch` handling is H1b's `locked_by_no_launch` plus H1a's
     `cycle_repos`. The contributor sets `open_mode=None` / `can_delete=False`
     under `--no-launch`.

### Simplification vs. the issue text (requirements preserved)

The issue's step 5 extracts a new single-issue launch helper in
`workflows/vscodeclaude`. This plan instead calls the existing
`process_eligible_issues` with a one-issue list and `max_sessions=1, current_count=0`.

- It is exactly the per-issue path the cycle uses, so the session is the one the
  cycle would start.
- A `create` / `create_untrusted` status row comes from the same eligibility
  filter, status-eligible check and linked-branch check.
- Its `get_session_for_issue` check prevents a duplicate launch.

As a result `workflows/vscodeclaude` is not changed at all, which meets the
acceptance criterion "changes beyond G2 are limited to the single-issue launch
helper". F12 does not depend on that helper (only on the `long_running` executor).

### Decisions taken in this plan

- `enabled_repos` is the delivered subset of `ctx.repos`, not `list(ctx.repos)`
  as the issue's call parameters say. The issue's first-run rule (no G2 call
  before `issue_cache` has delivered) is kept per repo, so one repo whose fetch
  keeps failing does not stop cleanup, restart and launch for the others.

- Capacity unknown (no `LAUNCH_CAPACITY` yet) → no capacity gate in
  "launches next cycle" and no "start anyway?" text.
- Unknown sessions (`SESSIONS_SUMMARY` missing or in error, or the row's
  `SESSIONS` fact has an error) → `open_mode=None`, `can_delete=False`.
- `delete_session_folder` holds `session_change_locks()` and `open_session`
  holds `SESSIONS_LOCK` for their whole `run()`: an action waits for a running
  cycle (busy label shown).

## Files

### Created

| File | Content |
|---|---|
| `src/mcp_coder/hub/core/interactive.py` | `SESSIONS_LOCK`, `session_change_locks()`, `snapshot_cache()` |
| `src/mcp_coder/hub/core/cycles/launch_log.py` | `format_outcome`, `LaunchLog` (change-only `skipped` logging) |
| `src/mcp_coder/hub/core/cycles/interactive_launch.py` | `InteractiveLaunchCycle`, `LAUNCH_OUTCOMES`, `LAUNCH_CAPACITY`, `LaunchCapacity` |
| `src/mcp_coder/hub/core/assess/interactive_session.py` | `InteractiveSessionContributor`, `SessionCell`, `SESSION_CELL` |
| `src/mcp_coder/hub/core/footer/sessions.py` | `render_sessions`, `SESSIONS_SEGMENT` |
| `src/mcp_coder/hub/core/engine_actions.py` | `ActionRunner`, `action_error` (moved from `engine.py`) |
| `src/mcp_coder/hub/core/actions/sessions.py` | `DELETE_SESSION_FOLDER`, `OPEN_SESSION` |
| `tests/hub/core/test_interactive.py` | lock order, snapshot cache |
| `tests/hub/core/cycles/test_launch_log.py` | formatter, change-only logging |
| `tests/hub/core/cycles/test_interactive_launch.py` | cycle |
| `tests/hub/core/assess/test_interactive_session.py` | contributor |
| `tests/hub/core/footer/test_sessions.py` | footer segment |
| `tests/hub/core/actions/test_sessions.py` | both actions |
| `tests/hub/ui/test_interactive_launch_ui.py` | `hub_ui_integration` test |

### Modified

| File | Change |
|---|---|
| `src/mcp_coder/hub/core/ui_registry.py` | `launch_interactive` toolbar toggle |
| `src/mcp_coder/hub/core/settings_ui.py` | `INTERACTIVE`, `AUTO_MERGE` repo settings |
| `src/mcp_coder/hub/core/cycles/__init__.py` | register the cycle |
| `src/mcp_coder/hub/core/assess/__init__.py` | register the contributor |
| `src/mcp_coder/hub/core/footer/__init__.py` | register the segment |
| `src/mcp_coder/hub/core/actions/base.py` | `Action.long_running` |
| `src/mcp_coder/hub/core/actions/__init__.py` | register both actions |
| `src/mcp_coder/hub/core/engine.py` | delegate to `ActionRunner`; shrinks well below 750 lines |
| `tests/hub/core/test_ui_registry.py`, `tests/hub/core/test_settings_ui.py`, `tests/hub/core/assess/test_next_action.py`, `tests/hub/core/footer/test_basic.py`, `tests/hub/core/test_engine_actions.py` | registry assertions, `long_running` pool tests |
| `docs/coordinator-vscodeclaude.md` | hub replaces the `.bat` loop; run only one; unconfigured repos |
| `docs/hub/data-model.md`, `docs/hub/architecture.md` | drop the stale `launch_outcomes` source; sessions lock; `long_running` pool |

`src/mcp_coder/workflows/vscodeclaude/` is not modified.

## Steps (one commit each)

1. Registrations: toolbar toggle, repo settings.
2. Launch log: formatter + change-only `skipped` logging.
3. Shared `interactive.py` (locks, snapshot cache) + the `interactive_launch` cycle.
4. Row contributor `interactive_session`.
5. Footer segment `sessions`.
6. `engine_actions.py` split + `long_running` pool.
7. `delete_session_folder` row action.
8. `open_session` row action.
9. `hub_ui_integration` test.
10. Docs.

## Checks for every step

- `mcp__mcp-tools-py__run_format_code`
- `mcp__mcp-tools-py__run_pylint_check`
- `mcp__mcp-tools-py__run_mypy_check`
- `mcp__mcp-tools-py__run_pytest_check` with
  `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration"]`
- `mcp__mcp-tools-py__run_lint_imports_check`

All must pass before the step's commit. Tests use events and `FakeClock`, no
wall-clock bounds.

Steps that change a real registry (1 toggles / repo settings, 4 contributor,
5 footer, 7 / 8 actions) and step 9 also run the whole hub UI suite:
`mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/hub/ui"], markers=["hub_ui_integration"])`.
If Qt is missing (tests skipped), write one line to `pr_info/.blocked.txt` and stop.
