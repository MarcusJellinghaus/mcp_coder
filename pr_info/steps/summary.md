# #1876 — `mcp-coder watch` as a front-end of `hub/core`

## Goal

`mcp-coder watch` builds the headless, read-only engine of #1899 (`build_watch_engine`) for the watched issues, turns its snapshots into the event lines of the watch contract (`docs/hub/watch-contract.md`) and ends with one `RESULT:` line and the contract's exit code. It never changes GitHub, Jenkins or sessions. The old watcher (`jenkins_tools/watch*.py`, `tools/jenkins_watch.py`) keeps working unchanged; the switch is a later sub-issue.

**The contract is the specification.** Every scenario `WC-nn` becomes one test; line formats, exit codes and the `WX-nn` differences are taken from it, not restated in these steps.

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Architectural / design changes

### 1. Typed values in `hub/core` (front-ends parse no display text)

| Value | Where | What it carries |
|---|---|---|
| `StatusInfo.bots_follow_up`, `StatusInfo.commands` | `hub/core/labels.py` | `labels.json` `bots_follow_up` and the `vscodeclaude.commands` list (for `PR created`, epic membership and the `next:` line) |
| `WHOSE_TURN` cell (`WhoseTurn`) | new contributor `hub/core/assess/whose_turn.py` | The old watcher's label rule (`decide`) as a typed value: `your_turn` / `keep_watching` / `done`, the status labels, the ignore labels (incl. `blocked by dependency`), the PR reason (`no_open_pr` / `lookup_ambiguous`). Reads the **cached GitHub labels**, not the pending log label, so label results wait for an issue read (WC-18). Runs on context rows; independent of `LAUNCH_PREVIEW`, sessions and assignment |
| `MISMATCH` cell (`MismatchResult`) | `hub/core/assess/jenkins_mismatch.py` | The fired rule (`M1`/`M2`/`M3`/`waiting`) and its reason. "Launch bot off" is read from `snapshot.launch_repos["bot"]` (already in the snapshot), so the cell needs no flag |
| `newest_build_failed(cell)` | `hub/core/assess/jenkins_cell.py` | The failed-newest-build signal over `PROBLEM_STATUSES` |
| `BUILD_LIST` global fact (`BuildList`) | `hub/core/sources/jenkins.py` | Every build of the poll plus the listed job paths: display names, `<n> builds known`, `--since`, all-builds mode, the per-job waiting build |

Engine behaviour change (WX-35): the mismatch contributor counts an unnamed running build on the repo's executor job as the step being queued, for `M1` and `waiting`. This also changes the hub window's M1 and its `waiting:` why-line.

### 2. One watch package in `hub/core` (D-24 thin CLI)

New package `hub/core/watch/` (covered by `hub_core_ui_free`, `argparse_free_logic`, `hub_no_jenkins_tools`):

- `Watch.step(snapshot, now) -> StepOutput` holds all snapshot → line logic. Timers run on the given `now`, so tests drive them with a fake clock.
- **One code path for every mode.** A mode is a list of entries: `issue` = one entry without a name, `issues` = the listed entries, `epic` = entries derived from the snapshot on each step, `all` = no entries (rows of the repos with an executor job at start). Mode differences are small switches: entry-name prefix, `; listed`, `RESULT:` vs `EVENT:`, end on first result or not.
- **Epic membership is computed from each snapshot**; the only epic state is the set of `(entry, state)` pairs already reported.
- `run_watch(options, ...) -> int` is the loop: a latest-wins slot filled by `on_snapshot` (runs on the `hub-publish` worker), `step()` on every snapshot and on a 1 s timeout (timers fire without new snapshots), lines printed from the main thread only, `scope.set_keys` when the step asks for other keys, `engine.stop()` in `finally`. The loop lives in `hub/core` (not `cli`) so it is testable without argparse; the CLI makes one call.
- `build_watch_engine` / `watch_sources` gain `quiet_after` (for `--stall`) and a shared `log_cache`: the same `LogCache` instance feeds `JenkinsSource` and the watch, which reads saved logs via `LogCache.path()` (no new request; tests use a temp root).
- The step function writes saved logs itself (to `--log-dir`); no separate effects layer.

### 3. Shared helpers moved out of modules #1878 deletes

| Helper | From | To |
|---|---|---|
| `describe(build)` | `jenkins_tools/watch_output.py` | `jenkins_operations/builds.py` |
| log-block formatting of `inspect_log` | `jenkins_tools/watch_labels.py` | `jenkins_operations/console_log.py` (`log_block` → `LogBlock`); both watchers use it, so the format cannot drift; the new watch passes `scrub_text` |
| `positive_float`, `since_arg` | `jenkins_tools/watch_output.py`, `watch_since.py` | `utils/argparse_types.py` (`watch_since.since_arg` stays as an F401 re-export until #1878) |
| `Tee`, `tee_output` | `jenkins_tools/watch_output.py` | new `utils/tee_output.py`; `tee_output(output: Path)` no longer reads `args`/`parser` (raises `FileExistsError`) |

### 4. Thin CLI command

`cli/commands/watch.py`: `configure_watch`, `validate_watch` (argument combinations, exit 2 via `parser.error`), `execute_watch` (start checks → `--output` → one call to `run_watch`). `hub` imports stay function-local (for #1905's `--follow`). Its own catch-all maps a crash to exit 1. Registered in `cli/registry.py` (`COMMANDS`, `HELP_CATEGORIES`), `vulture_whitelist.py`, and an `.importlinter` `ignore_imports` line `mcp_coder.cli.commands.watch -> mcp_coder.hub.**`.

Start checks in `execute_watch`, before the engine starts: GitHub token (exit 2), repo resolution with `utils/repo_config.resolve_repo_section` and config errors from the hub's `RepoRegistry` (`errors`, `executor_job_path`) (exit 2, WC-17, WC-63, WC-70), `create_jenkins_client()` `ValueError` (exit 3, WC-06), then `--output` (exit 2, WC-09).

## Decisions taken in this plan

- Run loop in `hub/core/watch/run.py`; the CLI makes one call (D-24).
- `WHOSE_TURN` reads the cached labels, not the pending log label.
- No rate-limit-pause scenarios under the fake clock (`BudgetIntervalPolicy` is not given the clock); WC-14 / WC-59 are source errors.
- Repo resolution keeps `resolve_repo_section` (decision 6); only the WC-17 "missing part" text comes from the registry.
- The scenario tests are the step function's tests (one test layer). They run the real `JenkinsSource` over a fake client and the real `IssueCacheSource` with `build_cached_issues_by_repo` monkeypatched; only `pr_health` is a `FakeSource`.

## Files

### Created

| Path | Purpose |
|---|---|
| `src/mcp_coder/hub/core/assess/whose_turn.py` | `WhoseTurn`, `WHOSE_TURN`, `WhoseTurnContributor` |
| `src/mcp_coder/hub/core/watch/__init__.py` | package; exports `WatchOptions`, `Entry`, `Watch`, `run_watch` |
| `src/mcp_coder/hub/core/watch/options.py` | `Mode`, `Entry`, `WatchOptions`, fixed timers |
| `src/mcp_coder/hub/core/watch/lines.py` | pure line formatters |
| `src/mcp_coder/hub/core/watch/step.py` | `Watch`, `StepOutput`; start gate, Jenkins / GitHub error lines, timers, results |
| `src/mcp_coder/hub/core/watch/builds.py` | build lines, new-finished dedup, log block and saved logs, stalled, heartbeat |
| `src/mcp_coder/hub/core/watch/labels.py` | label / `next:` / `PR created` / `waiting:` lines and label results |
| `src/mcp_coder/hub/core/watch/since.py` | `--since` look-back |
| `src/mcp_coder/hub/core/watch/epic.py` | epic candidates, membership, done |
| `src/mcp_coder/hub/core/watch/run.py` | `run_watch`, latest-wins slot |
| `src/mcp_coder/utils/tee_output.py` | `Tee`, `tee_output` |
| `src/mcp_coder/cli/commands/watch.py` | `configure_watch`, `validate_watch`, `execute_watch` |
| `tests/hub/core/assess/test_whose_turn.py` | cell tests |
| `tests/hub/core/watch/` (`harness.py`, `test_run.py`, `test_scenarios_start.py`, `test_scenarios_issue.py`, `test_scenarios_all.py`, `test_scenarios_issues.py`, `test_scenarios_epic.py`) | run loop and WC scenarios |
| `tests/utils/test_tee_output.py` | `Tee` / `tee_output` |
| `tests/cli/commands/test_watch.py` | arguments, start checks, exit codes |

### Modified

| Path | Change |
|---|---|
| `src/mcp_coder/hub/core/labels.py` | `StatusInfo.bots_follow_up`, `StatusInfo.commands` |
| `src/mcp_coder/hub/core/assess/__init__.py` | register `WhoseTurnContributor` |
| `src/mcp_coder/hub/core/assess/jenkins_mismatch.py` | `MISMATCH` cell; WX-35 waiting build counts as queued |
| `src/mcp_coder/hub/core/assess/jenkins_cell.py` | `newest_build_failed` |
| `src/mcp_coder/hub/core/sources/jenkins.py` | `BuildList`, `BUILD_LIST` fact |
| `src/mcp_coder/hub/core/app.py` | `quiet_after`, `log_cache` pass-through |
| `src/mcp_coder/jenkins_operations/builds.py` | `describe` |
| `src/mcp_coder/jenkins_operations/console_log.py` | `LogBlock`, `log_block` |
| `src/mcp_coder/utils/argparse_types.py` | `positive_float`, `since_arg` |
| `src/mcp_coder/jenkins_tools/watch_output.py`, `watch_since.py`, `watch_labels.py`, `watch_cli.py` | import the moved helpers (behaviour unchanged; `watch.py` untouched — it is at the 750-line limit) |
| `src/mcp_coder/cli/registry.py` | `watch` entry, `HELP_CATEGORIES` |
| `vulture_whitelist.py` | `execute_watch`, `validate_watch`, `configure_watch` |
| `.importlinter` | `mcp_coder.cli.commands.watch -> mcp_coder.hub.**` |
| `docs/cli-reference.md` | command list row and a `watch` section (≤ ~70 lines; the file is at 671) |
| `docs/hub/watch-contract.md` | line 3 name, WX-37 `snapshot.repos[name].error`, new accepted WX row for scrubbed lines |
| `docs/hub/architecture.md` | one row for `cli.commands.watch` in the §2 table |
| existing tests of the touched modules | follow the moves and the WX-35 change |

## File-size limits to respect

- `hub/core/sources/pr_health.py` (749) and `jenkins_tools/watch.py` (750): no added lines.
- `hub/core/sources/jenkins.py` (618): only the few lines of the build-list fact.
- `docs/cli-reference.md` (671): `watch` section ≤ ~70 lines (#1905 adds `--follow` there).
- Every new module stays well below 600 lines; split by concern as listed above.

## Steps

1. Label model and `WHOSE_TURN` cell.
2. `MISMATCH` cell and `newest_build_failed`.
3. `BUILD_LIST` fact and WX-35.
4. `describe` and `log_block` moved to `jenkins_operations`.
5. `positive_float`, `since_arg`, `Tee`, `tee_output` moved to `utils`.
6. Watch core: package, start gate, errors, idle, `run_watch`, engine pass-throughs, test harness; WC start scenarios.
7. Single-issue mode scenarios (labels, results, stuck, waiting, stalled, heartbeat, failed-build logs).
8. CLI command, registration, docs, contract fixes; CLI scenarios.
9. All-builds mode and `--since`.
10. List mode (`--issues`).
11. Epic mode (`--epic`).
