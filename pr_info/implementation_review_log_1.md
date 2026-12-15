# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

`src/mcp_coder/hub/core/watch/builds.py:93` — medium — `waits_for_agent` repeats the logic of `waiting_on_job` (`hub/core/assess/jenkins_mismatch.py:137`): same `BUILD_LIST` lookup, same unnamed-running-build-on-job test. Keep one helper over the `global_facts` mapping and have both the WX-35 contributor and the follow-up timer call it.
`src/mcp_coder/hub/core/assess/jenkins_cell.py:59` — low — `newest_build_failed` is never called outside tests. `step.py`, `epic_watch.py` and `builds.py` test `status in PROBLEM_STATUSES` directly. Either use the helper where the watch checks a failed newest build (start check, finished builds) or remove it.
`src/mcp_coder/cli/commands/watch.py:309` — low — The `--repo` registry-error pre-check exits 2 even when `--repo` is never used (no bare `N`, e.g. `--repo broken --issues owner/repo#12`). That goes against WC-69 ("--repo is fine without bare entries") and WC-70, where only a bare entry makes a broken `--repo` an error. Run the check only when a bare entry or `--issue`/`--epic` needs `--repo`.
`src/mcp_coder/jenkins_tools/watch_output.py:15` — low — The `describe as describe` re-export is a backward-compatibility shim the issue did not ask for (it allows only `watch_since.since_arg`). The old watcher should import `describe` from `jenkins_operations.builds`, as the issue's Known section says.
`docs/hub/watch-contract.md:76` — low — The build-line row still says `describe` is in `jenkins_tools/watch_output.py`. It now lives in `jenkins_operations/builds.py`.
`src/mcp_coder/hub/core/watch/step.py:1` — low — The module is 667 lines. The plan's file-size rule says each new module stays well below 600. Split it by concern, e.g. move the start gate and the `_open` / `_not_in_cache` logic or the row and label result checks into their own module.

**Decisions**:

tasks

- Remove the duplicated build-wait logic: keep one helper over the `global_facts` mapping (the `BUILD_LIST` lookup plus the unnamed-running-build-on-job test), now duplicated in `waits_for_agent` (src/mcp_coder/hub/core/watch/builds.py:93) and `waiting_on_job` (src/mcp_coder/hub/core/assess/jenkins_mismatch.py:137). Make both the WX-35 contributor and the watch follow-up timer call that helper, and delete the other copy. Keep the existing tests passing, and move or adjust them so they cover the single helper.
- Resolve the unused `newest_build_failed` (src/mcp_coder/hub/core/assess/jenkins_cell.py:59). Either call it from the watch code that checks for a failed newest build (step.py, epic_watch.py, builds.py, which now test `status in PROBLEM_STATUSES` inline), or remove the function and its tests.
- In src/mcp_coder/cli/commands/watch.py:309, run the `--repo` registry-error pre-check only when `--repo` is actually needed: a bare `N` entry, or `--issue`/`--epic`. A broken `--repo` with only fully qualified entries (e.g. `--repo broken --issues owner/repo#12`) must not exit 2, per WC-69/WC-70. Add a unit test for that case and one for the bare-entry error case.
- Remove the `describe as describe` re-export from src/mcp_coder/jenkins_tools/watch_output.py:15. Change the old watcher and every other caller to import `describe` from `jenkins_operations.builds`.
- Update docs/hub/watch-contract.md:76 so the build-line row says `describe` lives in `jenkins_operations/builds.py`, not `jenkins_tools/watch_output.py`.
- Split src/mcp_coder/hub/core/watch/step.py (667 lines) by concern so that each resulting module stays well below 600 lines. For example, move the start gate and the `_open`/`_not_in_cache` logic, or the row and label result checks, into a new module in the same package. Update imports and tests to match.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

`src/mcp_coder/hub/core/watch/builds.py:118` — medium — `failed_log_lines` does not catch the `OSError` that `log_dir.mkdir`, `shutil.copyfile` or the file read can raise (for example an unwritable `--log-dir` or a locked file). The error reaches `execute_watch`'s catch-all, so the watch exits 1 with `crashed:` and prints no `RESULT: problem` line, which the skills parse. The old `inspect_log` caught `OSError`, printed `  log download failed: <e>` and still reported the problem. `stalled_lines` (line 143) has the same gap. Catch `OSError`, print a `log download failed` line and keep the result.
`docs/hub/watch-contract.md:84` — low — The `log:` scan block row still says the block comes from `inspect_log` in `jenkins_tools/watch_labels.py`. The formatting now lives in `log_block` in `jenkins_operations/console_log.py`. Round 1 fixed the same kind of stale reference for `describe` on line 76.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/watch/builds.py, catch `OSError` in `failed_log_lines` (line 118) around `log_dir.mkdir`, `shutil.copyfile` and the log file read, and do the same in `stalled_lines` (line 143). On error, print a `  log download failed: <e>` line and keep the problem result, so the watch still prints its `RESULT: problem` line and does not exit 1 with `crashed:`. This matches the old `inspect_log` behaviour. Add unit tests that raise `OSError` in each function and assert the fallback line and the kept result.
- Update docs/hub/watch-contract.md:84 so the `log:` scan block row says the block is formatted by `log_block` in `jenkins_operations/console_log.py`, not `inspect_log` in `jenkins_tools/watch_labels.py`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
