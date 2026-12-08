# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_1.md:89 — medium — `test_parent_gone_returns_3_before_reading` sets `parent_alive=lambda: False` from the first poll, so it would also pass if `main()` checked the parent only once before the loop. Nothing tests the issue's main harm: an orphan on a growing file must not print or advance `<FILE>.cursor`. Add one case: `parent_alive` returns True on poll 1 and False after that, and `sleep` appends a second event line. Assert it returns 3, the second line is not printed, and the cursor stays at the end of the first line.
pr_info/steps/step_1.md:95 — low — "Leave the other existing tests unchanged" means `test_prints_only_event_lines…`, `test_cursor_resumes…`, `test_file_gone…` and `test_stdout_error…` now run the real `make_parent_alive()`. On Windows that is a live ctypes snapshot and process handle inside unit tests. Pass `parent_alive=lambda: True` in those tests as well, so only the smoke test touches the real platform check.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 89), add a test case alongside `test_parent_gone_returns_3_before_reading`: `parent_alive` returns True on the first poll and False on every later poll, and the injected `sleep` appends a second event line to the watched file. Assert that `main()` returns 3, that the second event line is not printed, and that `<FILE>.cursor` stays at the end of the first line.
- In pr_info/steps/step_1.md (around line 95), drop the 'leave the other existing tests unchanged' instruction. Instead, have `test_prints_only_event_lines…`, `test_cursor_resumes…`, `test_file_gone…` and `test_stdout_error…` pass `parent_alive=lambda: True`, so the smoke test is the only unit test that calls the real `make_parent_alive()` platform check.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
