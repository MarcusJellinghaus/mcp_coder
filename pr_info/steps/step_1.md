# Step 1 — Failure reason `check_error` with Category "Check Error"

## LLM prompt

> Read `pr_info/steps/summary.md` (issue #1862), then implement
> `pr_info/steps/step_1.md` exactly: first update/add the tests listed under
> "Tests", then the production change, then the doc line. Keep the change
> minimal. Do not touch the rescue-commit suffix in the message — that is
> step 3. One commit for this step.

## WHERE

- `src/mcp_coder/workflows/implement/failure_reporting.py`
- `src/mcp_coder/workflows/implement/core.py`
- `docs/migration/multi-language.md`
- Tests: `tests/workflows/implement/test_failure_reporting.py`,
  `tests/workflows/implement/test_core_check_abort.py`,
  `tests/workflows/implement/test_core_final_check.py`

## WHAT

- `FAILURE_LABELS["check_error"] = "implementing_failed"` — comment: a check
  stage returned an `error` result (tool timeout, missing tool, toolkit config
  error); shares the general label so the label set and the coordinator stay
  unchanged.
- `CATEGORY_DISPLAY["check_error"] = "Check Error"`.
- `_final_check_failure(checks: CheckOutcome) -> tuple[str, str]`:
  status `error` returns `("check_error", checks.detail)`.
- Per-task branch in `run_implement_workflow.body()`
  (`if outcome.reason == "error":`): the reason passed to `task_fail` becomes
  `"check_error" if outcome.checks_failed else "general"`. Stage and message
  unchanged.

## HOW

No new imports. `task_fail` is already `abort_checks` when
`outcome.checks_failed`, else `fail`; only the reason string changes.

## ALGORITHM

```
_final_check_failure:
    if status == "error": return "check_error", detail
per-task loop:
    if outcome.reason == "error":
        reason = "check_error" if outcome.checks_failed else "general"
        return task_fail(reason, stage="Task implementation", message=...)
```

## DATA

- New reason string `check_error`; label `implementing_failed`;
  Category text `Check Error`.
- Rescue commit message for these aborts: `wip(implement): checks failed (check_error)`.

## Tests (write first)

- `test_failure_reporting.py`
  - `TestFailureLabels`: new `test_check_error_maps_to_implementing_failed`
    asserting `FAILURE_LABELS["check_error"] == "implementing_failed"` and
    `CATEGORY_DISPLAY["check_error"] == "Check Error"`.
  - `TestFailComment`: new test that `_fail_comment("check_error")` contains
    `**Category:** Check Error`.
- `test_core_check_abort.py`
  - Keep `_TASK_REASONS` as is for `test_other_aborts_are_not_rescued` (a
    plain task `error` stays `general`).
  - Add `_CHECK_REASONS = [("error", "check_error"), *_TASK_REASONS[1:]]` and
    use it for `test_check_abort_is_rescued`.
  - `TestFinalCheckAbort.test_aborts_are_rescued`: `("error", "check_error")`.
  - Rename `test_config_error_is_general_with_message` →
    `test_config_error_is_check_error_with_message`; expected reason
    `check_error` (message assertion unchanged in this step).
- `test_core_final_check.py`
  - Rename `test_error_is_general_with_detail` →
    `test_error_is_check_error_with_detail`; expected reason `check_error`,
    docstring adjusted (message assertion unchanged in this step).

## Doc

`docs/migration/multi-language.md`: the bullet "An `error` result aborts the
step." becomes "An `error` result aborts the step (Category `Check Error`,
label `implementing_failed`)."
