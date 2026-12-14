# Step 3 — `Work saved` comment field, wired from `abort_checks`

## LLM prompt

> Read `pr_info/steps/summary.md` (issue #1862), then implement
> `pr_info/steps/step_3.md` exactly: first update/add the tests listed under
> "Tests", then the production change, then the doc line. Steps 1 and 2 are
> already done. One commit for this step.

## WHERE

- `src/mcp_coder/workflow_utils/failure_handling.py` — `FIELD_ORDER`
- `src/mcp_coder/workflows/implement/failure_reporting.py` — `_fail`
- `src/mcp_coder/workflows/implement/core.py` — `abort_checks`
- `docs/processes-prompts/processes/failure-handling.md`
- Tests: `tests/workflows/implement/test_failure_reporting.py`,
  `tests/workflows/implement/test_core_check_abort.py`,
  `tests/workflows/implement/test_core_final_check.py`,
  `tests/workflows/implement/test_core_auth.py`

## WHAT

- `FIELD_ORDER`: insert `"Work saved"` directly after `"Error"`.
- `_fail(project_dir, reason, *, stage, message, start_time,
  update_issue_labels=False, post_issue_comments=False, next_step=None,
  work_saved: str | None = None) -> int` — add `("Work saved", work_saved)`
  to the fields list; docstring: "What the rescue commit saved; omitted when
  None."
- `abort_checks(reason, *, stage, message) -> int` in `core.py`:
  `return fail(reason, stage=stage, message=message, work_saved=rescue)`.

## HOW

`fail` is a `functools.partial` of `_fail`, so the new keyword passes
through. `build_failure_comment` drops `None` fields and sorts by
`FIELD_ORDER`, so non-rescue failures and the `run_guarded` crash path render
exactly as before. `tests/workflow_utils/test_failure_comment.py::test_field_order`
follows `FIELD_ORDER` by itself.

## ALGORITHM

```
abort_checks(reason, stage, message):
    rescue = rescue_commit(project_dir, reason)
    return fail(reason, stage=stage, message=message, work_saved=rescue)
```

## DATA

Comment line `**Work saved:** <rescue_commit result>` right after `**Error:**`.

## Tests (write first)

- `test_failure_reporting.py`
  - `_fail_comment` helper: add keyword `work_saved: str | None = None`,
    forwarded to `_fail`.
  - New test: `_fail_comment(message="boom", work_saved="nothing uncommitted")`
    → the line after `**Error:** boom` is `**Work saved:** nothing uncommitted`.
  - New test: without `work_saved`, `"Work saved"` is not in the comment.
- `test_core_check_abort.py`
  - Remove `_SUFFIX`. `_failure` also returns
    `call.kwargs.get("work_saved")` (4-tuple).
  - Rescued tests: `message == "detail"` (or the given detail) and
    `work_saved == "pushed abc1234"`.
  - `test_other_aborts_are_not_rescued`: `work_saved is None` replaces
    `"rescue commit" not in message`.
  - `test_failed_rescue_keeps_reason`: `message == "2 left"`,
    `work_saved == "commit failed: x"`.
  - `test_config_error_is_check_error_with_message`: expects
    `("check_error", "Final checks", "bad toolkit config", "pushed abc1234")`.
- `test_core_final_check.py`
  - Remove `_SUFFIX`; `_failure` returns the 4-tuple as above.
  - Messages compare to the bare detail (`detail`, `"bad toolkit config"`,
    `"cannot fix"`, `"gave up"`) with `work_saved == "pushed abc1234"`.
- `test_core_auth.py`
  - `test_task_call_auth_fails_without_rescue`: replace
    `"rescue commit" not in message` with
    `mocks.fail.call_args.kwargs.get("work_saved") is None`.
  - `test_fix_turn_auth_is_rescued`: replace the `endswith(" — rescue commit: …")`
    check with `work_saved == "pushed abc1234"` and `" — rescue commit" not in message`.

## Doc

`docs/processes-prompts/processes/failure-handling.md`, step 1 of "General
recovery": "Read the failure comment on the issue (Category / Stage / Error;
after a check-stage abort, `Work saved` says what the rescue commit pushed)."
