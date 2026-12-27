# Step 2 — A failed finalisation aborts the implement run

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Update and add the tests first, then change `finalise`, and make the step's checks pass.
> Produce exactly one commit for this step.

## WHERE

- `src/mcp_coder/workflows/implement/steps.py`: `finalise(run: RunContext) -> None`

## WHAT

`finalise` raises instead of warning when `run_finalisation` returns `False`:

```python
def finalise(run: RunContext) -> None:
    """Run finalisation to complete any remaining tasks.

    Raises:
        WorkflowAbort: ``auth`` when the LLM rejects the credentials;
            ``general`` when finalisation fails (task tracker, LLM response,
            commit or push; the cause is logged before).
    """
    try:
        ok = run_finalisation(run.project_dir, run.provider, run.mcp_config, run.settings_file)
    except LLMAuthError as exc:
        raise WorkflowAbort("auth", "Finalisation", exception_summary(exc)) from exc
    if not ok:
        raise WorkflowAbort(
            "general",
            "Finalisation",
            "Finalisation failed (task tracker, LLM response, commit or push); see the log",
        )
```

## HOW

- Raise `WorkflowAbort` directly, not through `abort_after_checks`, so there is
  no rescue commit. After a failed push the tree is clean, and the rescue would
  report a misleading "nothing uncommitted".
- Add no extra `logger.error`: `run_finalisation` already logs the cause, and the
  runtime reports the abort.
- Remove the `logger.warning("Finalisation encountered issues - continuing anyway")` line.
- Leave `run_finalisation` (`finalisation.py`) unchanged.
- The runtime maps `general` to `implementing_failed`, posts the failure comment and
  returns 1. `check_ci` and the success label are skipped because the steps stop.

## ALGORITHM

```
ok = run_finalisation(...)          # LLMAuthError -> WorkflowAbort("auth", ...)
if not ok:
    raise WorkflowAbort("general", "Finalisation", message)
```

## DATA

`WorkflowAbort(reason="general", stage="Finalisation", message=<text above>)`.
`finalise` still returns `None` on success.

## TESTS

`tests/workflows/implement/test_steps_checks.py::TestFinalise`:
- Replace `test_issues_only_warn` with a test where `run_finalisation` returns `False`:
  - `finalise` raises `WorkflowAbort` with reason `general`, stage `Finalisation`,
    and `"see the log"` in the message
  - `run_finalisation` was called once with `(tmp_path, "claude", "mcp.json", "settings.json")`
- Update the class docstring ("finalise aborts on failure; auth maps to auth").
- Keep `test_auth_aborts` and `test_other_error_propagates`.

`tests/workflows/implement/test_core.py::test_run_implement_workflow_no_tasks_initially`:
- Add `@patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)`
  as the outermost decorator, with a matching last parameter.
- Don't soften the abort. The test passed only because the real
  `run_finalisation` found no tracker and returned `False`.

`tests/workflows/implement/test_core_final_check.py`:
- Add a `ci: MagicMock` field to `_Mocks`. Bind the existing
  `patch(f"{_STEPS}.check_and_fix_ci", return_value=True)` in the fixture
  `as ci` and pass it to `_Mocks`.
- New test (e.g. class `TestFinalisationFailure::test_failure_aborts_run`):
  - `mocks.finalisation.return_value = False`
  - patch `mcp_coder.workflow_utils.runtime.apply_final_label` as `final_label`
  - run `run_implement_workflow(tmp_path, "claude", update_issue_labels=True, post_issue_comments=True)`;
    `update_issue_labels=True` is required, otherwise the success label is skipped anyway
  - assert:
    - the result is `1`
    - `mocks.fail` was called once
    - `reported(mocks.fail)` gives a failure with `category == "implementing_failed"`
      and `stage == "Finalisation"`, and a non-empty comment
    - `comment_reason(comment) == "general"`
    - the handler kwargs have `update_issue_labels=True`
    - `mocks.ci.assert_not_called()` and `final_label.assert_not_called()`
  - Don't assert `status=error` on the `phase=finalisation` line: it still
    ends `status=ok`.

Slow / integration tests: none.
