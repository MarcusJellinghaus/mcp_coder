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
