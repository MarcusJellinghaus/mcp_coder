# review-plan review log 1

## Round 1 — 2026-12-05

**Findings**:

pr_info/steps/step_6.md:87 — medium — The "Finished build read once" test expects `client.get_console_output` to be called once for #1, but it will be called at least twice. With listings `[build(1,"running")]` then `[build(1,"success")]`, the start-up stall check (`stalled_build(previous)`, `watch.py:368`) already fetches the running build's log before the finished fetch. Count only the fetches after the build finishes, or start from a listing where the build has already finished.
pr_info/steps/step_6.md:95 — medium — The "same output with and without a cache" test is flaky as written. Each run prints `log: <log_dir>/jenkins_log_…_<YYYY-MM-DD_HH-MM-SS>.txt` (`watch_labels.py:239`, `saved_at=datetime.now()`), so stripping only the `[HH:MM:SS]` prefixes leaves differing paths and timestamps. The test must also normalise the `log:` line (and the separate log dirs), and compare `--log-dir` file contents by glob rather than by name.
pr_info/steps/step_3.md:134 — medium — The no-ERROR check filters on logger `mcp_coder.utils.log_utils`, so it can never fail. `log_function_call` logs through the decorated function's module logger (`mcp_coder.jenkins_operations.client`; see `mcp_coder_utils/log_utils.py:343`), so the test would still pass with the decorator on. Assert that no ERROR record exists at all, and use the same assertion in `step_4.md:118`.
pr_info/steps/step_4.md:60 — medium — The plan has no line budget for `client.py`, which is 661 of 750 lines (the per-step check uses the 750 limit). `_get_json`, `get_builds_overview`, `get_executor_summary`, the new imports, `TypeVar` and the two query constants together come to roughly 90 lines, which could fail the size check in step 4. Put the query constants in `builds.py`, keep the docstrings short, or state a budget.
pr_info/steps/step_6.md:19 — low — The new file `tests/jenkins_tools/test_watch_log_cache.py` goes against the letter of the acceptance criterion: "`tests/jenkins_tools/` changes only by" the moves, the autouse fixture and the `fake_watch` edits. Either record this as an accepted deviation or put the new tests where the acceptance criterion allows.
pr_info/steps/summary.md:77 — low — `tach.toml` is missing from the modified files. Its `jenkins_operations` comment ("uses utils only for logging and user config") stops being accurate once `log_cache` uses `utils.user_app_data`, and the issue asks for tach comments to be updated when the wording no longer fits.
pr_info/steps/step_1.md:132 — low — `tests/jenkins_operations/test_builds_watch.py` imports `build` from `tests.jenkins_tools.test_watch`, so a lower-layer test pulls in a `jenkins_tools` test module (which imports `watch`). It also keeps a second copy of `_build`, and it splits the `builds.py` tests off from the existing `test_builds.py`.
pr_info/steps/step_5.md:103 — low — The Location test can never fail: after `get_user_app_data_dir` is monkeypatched to return `tmp_path`, comparing against `get_user_app_data_dir("mcp_coder") / "jenkins_logs"` checks the patched function against itself. Assert `root == tmp_path / "jenkins_logs"` and that the function was called with `"mcp_coder"`.

**Decisions**:

tasks

- pr_info/steps/step_6.md:87 — Fix the 'Finished build read once' test: the start-up stall check (stalled_build(previous), watch.py:368) already fetches the running build's log. Either assert only on get_console_output calls made after the build finishes, or start from a listing where build #1 has already finished, so that exactly one fetch is expected.
- pr_info/steps/step_6.md:95 — Make the 'same output with and without a cache' test deterministic. Normalise the `log: <log_dir>/jenkins_log_…_<timestamp>.txt` line (path and timestamp) as well as the [HH:MM:SS] prefixes. Compare the --log-dir files by glob and content, not by file name.
- pr_info/steps/step_3.md:134 and pr_info/steps/step_4.md:118 — Change the no-ERROR check to assert that no ERROR-level record exists at all, with no filter on logger `mcp_coder.utils.log_utils`. log_function_call logs through the decorated function's module logger, so the current filter can never fail.
- pr_info/steps/step_4.md:60 — Add a line budget for client.py, now 661 of 750 lines. Move the two query constants (and any pure helpers that fit) into builds.py, keep the new docstrings short, and state the expected client.py line count after step 4 so it stays under 750.
- pr_info/steps/summary.md — Record the new file tests/jenkins_tools/test_watch_log_cache.py (step_6.md:19) as an explicit, justified deviation from the acceptance criterion that tests/jenkins_tools/ changes only by the moves, the autouse fixture and the fake_watch edits.
- pr_info/steps/summary.md:77 — Add tach.toml to the modified files, with a step that updates the jenkins_operations module comment so it also names utils.user_app_data (used by log_cache).
- pr_info/steps/step_1.md:132 — In tests/jenkins_operations/test_builds_watch.py, stop importing `build` from tests.jenkins_tools.test_watch. Define the build helper locally, or in a jenkins_operations test helper/conftest, so the lower-layer tests do not depend on a jenkins_tools test module. Put the builds.py tests in the existing tests/jenkins_operations/test_builds.py rather than a separate file, with no duplicate `_build` copy.
- pr_info/steps/step_5.md:103 — Make the Location test able to fail: assert root == tmp_path / 'jenkins_logs', and assert that the monkeypatched get_user_app_data_dir was called with 'mcp_coder'. Do not compare against the patched function's own return value.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-05

**Findings**:

pr_info/steps/step_1.md:69 — medium — The plan removes `GROUP_NAME` from `jenkins_tools/watch_since.py` but never says to import it back. `look_back()` still calls `GROUP_NAME.match(build.display_name)` at `watch_since.py:141`, so after the edits as written `watch_since` has an undefined name and the pure-move commit breaks. Add `GROUP_NAME` from `mcp_coder.jenkins_operations.executor` to `watch_since`'s import list, next to `build_end` and `log_label`.

**Decisions**:

tasks

- pr_info/steps/step_1.md:69 — Once GROUP_NAME moves out of jenkins_tools/watch_since.py, have the plan import it back from mcp_coder.jenkins_operations.executor, in watch_since's import list next to build_end and log_label. look_back() at watch_since.py:141 still calls GROUP_NAME.match(...).

**Changes**:

applied
applied

## Round 3 — 2026-12-05

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
