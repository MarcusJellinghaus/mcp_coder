# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

pr_info/steps/step_3.md:54 — high — The test passes `settings=SettingsStore(path)` through `engine_factory(...)`, but `EngineFactory.__call__` (`tests/hub/conftest.py:636-649`) takes `settings` as a `Mapping` and runs `json.dumps` on it. That raises a TypeError. The factory also always uses `tmp_path / "hub{n}.json"`, so the `tmp_path / "hub.json"` written at line 52 is never loaded. Fix: write the NUL bytes to `tmp_path / "hub0.json"`, or build the store from the written path and pass it through a different override that does not go through the `settings` parameter.
pr_info/steps/step_2.md:83 — medium — The step 2 test list does not update step 1's `test_corrupt_file_is_copied_and_good_backup_kept` (step_1.md:86-90). That test asserts "store gives defaults" with a valid `.bak`, which fails once step 2 restores from `.bak`. Say that step 2 changes that assertion to the restored values, or drop the `.bak` from the step 1 test.
pr_info/steps/step_2.md:97 — low — `test_load_retries_once_on_permission_error` repeats step 1's `test_read_object_retries_once_on_permission_error` (step_1.md:95-97) through the same `Path.read_text` patch. Merge the two or keep only one.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 52-54), fix the test setup. `EngineFactory.__call__` (tests/hub/conftest.py:636-649) takes `settings` as a Mapping and calls `json.dumps` on it, so do not pass a `SettingsStore` through `settings=`. The factory also reads its file from `tmp_path / "hub{n}.json"`, so write the NUL bytes to `tmp_path / "hub0.json"` (not `tmp_path / "hub.json"`) so the engine loads that corrupt file.
- In pr_info/steps/step_2.md's test list (around line 83), add an update to step 1's `test_corrupt_file_is_copied_and_good_backup_kept` (step_1.md:86-90). Once step 2 restores from `.bak`, that test must assert the values restored from `.bak` instead of defaults.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

pr_info/steps/summary.md:76 — medium — The plan puts routing into `hub-launch.log` out of scope without conditions. Issue #1723 change 4 says the notice also goes to #1722's launch log if #1722 merges first. Only a missing record is covered (step_2.md:17). If #1722 has landed, nothing adds the `mcp_coder.hub.core.settings` logger to the launch-log prefix filter, and nothing adds the `hub-launch.log` acceptance check. Add a conditional sub-task to step 3.
pr_info/steps/step_2.md:17 — medium — The issue's constraint is that #1722's migration rule "file exists and has no marker" counts only data loaded from `hub.json` or `.bak`, and a reset to defaults sets `settings_version`. Step 2 rewrites `_load` but has no conditional for #1722 landing first. The new `.bak` restore and defaults branches could then skip or wrongly trigger #1722's marker logic. Add an "if #1722 merged" instruction with a test: reset to defaults → marker set; restore → migration rule applies to the `.bak` data.
pr_info/steps/step_1.md:90 — low — "`hub.json` exists at all times" can't be tested as written. Turn it into concrete checks: `hub.json` exists after the load and after the `update`, and the corrupt file was copied, not moved.

**Decisions**:

tasks

- Add a conditional sub-task to pr_info/steps/step_3.md for the case where #1722 merges first. Add the `mcp_coder.hub.core.settings` logger to the launch-log prefix filter, so the reset/restore notice is also written to `hub-launch.log`. Add a matching acceptance check that the notice appears in `hub-launch.log`. Update the out-of-scope line in pr_info/steps/summary.md:76 to say the routing is conditional on #1722, not out of scope.
- Add an 'if #1722 merged first' instruction to pr_info/steps/step_2.md (near line 17). #1722's migration rule ('file exists and has no marker') must count only data loaded from `hub.json` or `.bak`, and a reset to defaults must set `settings_version`. Add tests for both: a reset to defaults leaves the marker set, and a restore from `.bak` applies the migration rule to the `.bak` data.
- In pr_info/steps/step_1.md:90, replace '`hub.json` exists at all times' with concrete assertions: `hub.json` exists after the load, `hub.json` still exists after the `update`, and the corrupt file was copied, not moved (the original path still exists next to the copy).

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
