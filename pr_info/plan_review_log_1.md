# review-plan review log 1

## Round 1 — 2026-12-06

**Findings**:

pr_info/steps/step_4.md:9 — medium — Passing `parked=to_park` to the `get_eligible_issues` fallback breaks `tests/cli/commands/coordinator/test_integration.py:175` (`mock_get_eligible_issues.assert_called_once_with(mock_issue_mgr)`). The test is not in step 4's WHERE/Tests or in summary.md's Modified list, so step 4 cannot finish green as written. Add the assertion update to step 4.
pr_info/steps/step_5.md:75 — medium — The test "`stop` set before a started dispatch finishes → no `sleep` call" cannot fail: with a stop event, `_wait` always calls `stop.wait` and never the module `sleep`, so the assertion holds whether or not the tail wait runs. Assert on the wait itself instead, e.g. a `MagicMock` event or patching `cycle._wait`, and check that the tail returns at once and does not wait 15 s.
pr_info/steps/step_1.md:108 — medium — The body-exception test does not name an exception type. To pin the issue's "no broad `except OSError`, network errors keep exit 2" rule, raise an `OSError` subclass (e.g. `ConnectionError`) in the body and assert it comes out unchanged, not as `DispatchLockError`.
pr_info/steps/step_7.md:45 — medium — The acceptance criterion "network errors keep exit 2" has no CLI test. Add one: an `OSError` subclass (e.g. `requests.ConnectionError`) raised inside the cycle still re-raises through the generic handler, is not turned into exit 1, and is not logged as a dispatch-lock error.
pr_info/steps/step_5.md:28 — low — "There `pending` is always None" is true, but the fail-fast `except` also catches errors that `dispatch_workflow` raises after `start_job` succeeded (a `get_job_status` failure, or a label-swap error that is not a rate limit). Such a cycle may have started a Jenkins job and still releases the lock without the hold. Either state this as accepted in the step and the docs, or set `pending = repo` before the fail-fast return.
pr_info/steps/summary.md:76 — low — tach and lint-imports run only in step 7, but steps 1 and 6 add the new imports: the shim's `mcp_workspace.utils.file_lock`, the `workflows.coordinator → mcp_coder.mcp_workspace` dependency, and tests importing the shim. A contract violation would only show up four or more steps late. Run `run_lint_imports_check` and `run_tach_check` at the end of steps 1 and 6 as well.
pr_info/steps/summary.md:53 — low — The Modified list leaves out `tests/workflows/coordinator/test_cycle.py`, where step 5 adds `TestHold`, and `tests/cli/commands/coordinator/test_integration.py` (see the step 4 finding).

**Decisions**:

tasks

- In pr_info/steps/step_4.md, add tests/cli/commands/coordinator/test_integration.py to WHERE/Tests and instruct updating the assertion at line 175 to `mock_get_eligible_issues.assert_called_once_with(mock_issue_mgr, parked=...)` so it matches the new `parked=to_park` argument; add this file to the Modified list in pr_info/steps/summary.md.
- In pr_info/steps/step_5.md (~line 75), replace the test "`stop` set before a started dispatch finishes → no `sleep` call" with one that can fail: use a MagicMock stop event or patch `cycle._wait`, and assert the tail returns at once without a 15 s wait.
- In pr_info/steps/step_1.md (~line 108), make the body-exception test raise an OSError subclass (e.g. `ConnectionError`) inside the lock body and assert it propagates unchanged, not wrapped as `DispatchLockError`.
- In pr_info/steps/step_7.md (~line 45), add a CLI test: an OSError subclass (e.g. `requests.ConnectionError`) raised inside the cycle re-raises through the generic handler with exit 2, not exit 1, and is not logged as a dispatch-lock error.
- In pr_info/steps/step_5.md (~line 28), set `pending = repo` before the fail-fast return when `dispatch_workflow` raises after `start_job` succeeded (e.g. a `get_job_status` failure or a non-rate-limit label-swap error), so the hold still applies to a job that may have started. Add a test for that path, and correct the statement that `pending` is always None there.
- In pr_info/steps/summary.md, add tests/workflows/coordinator/test_cycle.py (TestHold, step 5) to the Modified list.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
