# Step 1: Move `_classify_ci_exception` to `workflow_steps/ci_errors.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`). It is a pure refactor that makes room in
`workflow_steps/ci.py` (742 of 750 lines) for the log-level changes of step 2.
No behaviour changes. Run the checks listed in the summary; one commit.

## Precondition

`_classify_ci_exception` is defined in `src/mcp_coder/workflow_steps/ci.py`.
If it is not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/workflow_steps/ci_errors.py`
- Modified: `src/mcp_coder/workflow_steps/ci.py`
- Moved: `tests/workflow_steps/test_ci_exception_classification.py` →
  `tests/workflow_steps/test_ci_errors.py` (import only), so the tests mirror
  the source module

## WHAT

`ci_errors.py` holds, unchanged in logic:

```python
def _classify_ci_exception(exc: Exception) -> str: ...
```

Use `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/workflow_steps/ci.py",
symbol_names=["_classify_ci_exception"], dest_file="src/mcp_coder/workflow_steps/ci_errors.py")`.

## HOW

- `ci_errors.py` gets a module docstring ("Classification of CI-lookup
  exceptions for the CI_API_ERROR lines.") and imports `datetime, UTC` and
  `GithubException` (from `mcp_coder.mcp_workspace_github`).
- `ci.py` imports it: `from .ci_errors import _classify_ci_exception`.
- Remove imports in `ci.py` that become unused (`datetime`, `UTC`,
  `GithubException` if nothing else uses them).
- Adjust the function docstring: "callers do the ``logger.info(...)``" →
  "callers log the line".
- Tests that import `_classify_ci_exception` import it from
  `mcp_coder.workflow_steps.ci_errors`; its test module moves to
  `tests/workflow_steps/test_ci_errors.py` (see Tests). `_wait_for_new_ci_run` stays imported
  from `mcp_coder.workflow_steps.ci`. Do not re-export from `ci.py` beyond the
  import `ci.py` itself needs.
- If any test patches `mcp_coder.workflow_steps.ci._classify_ci_exception` by
  string, point it at the name `ci.py` imports (still
  `mcp_coder.workflow_steps.ci._classify_ci_exception`, since `ci.py` looks it
  up there).

## ALGORITHM

None (move only).

## DATA

Unchanged: returns the classification string.

## Tests

Move `tests/workflow_steps/test_ci_exception_classification.py` to
`tests/workflow_steps/test_ci_errors.py` with `mcp__mcp-workspace__move_file`
(git-aware), then change only its import to
`from mcp_coder.workflow_steps.ci_errors import _classify_ci_exception`. Its
tests pass unchanged; the test count is the same before and after. No new test.

## Done when

`ci.py` is under 710 lines, all checks pass, `lint-imports` passes.
