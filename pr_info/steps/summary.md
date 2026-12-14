# Summary — #1865: rebase rendered-prompt test must not require `run_pylint_check`

## Goal

`tests/workflows/rebase/test_prompt.py::test_rendered_prompt_python_toolkit` asserts that
`mcp__mcp-tools-py__run_pylint_check` appears in the rendered "Rebase Regression Fix"
prompt. MarcusJellinghaus/mcp-tools-py#335 changes `check@standard` (the depth the
`rebase` binding requests) to mypy + ruff, so the rebase session will no longer be granted
`run_pylint_check`. mcp_coder installs mcp-tools-py from GitHub HEAD, so this test would
fail on `main` the moment #335 merges.

The test is changed to assert only tools that are granted both before and after #335:
`run_pytest_check` and `run_mypy_check`.

## Architectural / design changes

None. This is a test-only change:

- No production code changes (`src/` untouched).
- The test keeps using the **real** `PythonToolkit` (via the autouse fixture
  `_resolvable_formatter` in `tests/conftest.py`). It is the only check that the
  regression prompt matches what mcp-tools-py actually grants.
- Tools are still asserted by name, via the existing loop over a fixed tuple of tool
  names. It does not loop over the granted permissions.
- The shell-ban assertions (`"no shell commands of any kind"`, no `"Bash"`) stay.
- `run_ruff_check` is deliberately **not** asserted: it is granted only after #335.
  #1860 may add that assertion later.

## Files to modify

| File | Change |
|------|--------|
| `tests/workflows/rebase/test_prompt.py` | In `test_rendered_prompt_python_toolkit`: remove `run_pylint_check` from the asserted tuple, and add a one-line comment saying why only pytest/mypy are asserted |

## Files to create

None (apart from these plan files).

## Steps

1. `step_1.md`: drop the `run_pylint_check` assertion from the rebase rendered-prompt test.
