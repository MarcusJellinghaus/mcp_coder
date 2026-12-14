# Step 1 — Drop the `run_pylint_check` assertion from the rebase rendered-prompt test

See `pr_info/steps/summary.md` for context.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement
> exactly this step: in `tests/workflows/rebase/test_prompt.py`, change
> `test_rendered_prompt_python_toolkit` so that it no longer asserts
> `mcp__mcp-tools-py__run_pylint_check`. Keep everything else in the test unchanged.
> Do not touch production code. Run the project's required checks, then make one commit.

## WHERE

- `tests/workflows/rebase/test_prompt.py`, function `test_rendered_prompt_python_toolkit`.

## WHAT

Signature unchanged:

```python
def test_rendered_prompt_python_toolkit(tmp_path: Path) -> None:
```

Target body:

```python
    """``PythonToolkit``: the MCP check tools are named; shell stays banned."""
    prompt = _render(llm_permissions(tmp_path, "claude", "rebase"))
    # Only tools granted at the rebase depth by every mcp-tools-py version.
    for tool in (
        "mcp__mcp-tools-py__run_pytest_check",
        "mcp__mcp-tools-py__run_mypy_check",
    ):
        assert tool in prompt
    assert "no shell commands of any kind" in prompt
    assert "Bash" not in prompt
```

## HOW

- No new imports, fixtures or patches.
- The test keeps using the real `PythonToolkit` from the autouse fixture
  `_resolvable_formatter` in `tests/conftest.py`. Do not mock the toolkit.
- Do not add a `run_ruff_check` assertion. That tool is granted only after
  mcp-tools-py#335.

## ALGORITHM

```
perms  = llm_permissions(tmp_path, "claude", "rebase")   # real PythonToolkit
prompt = _render(perms)
for tool in (run_pytest_check, run_mypy_check): assert tool in prompt
assert shell ban sentence in prompt
assert "Bash" not in prompt
```

## DATA

- `llm_permissions(...)` returns `list[str]` of granted tool names.
- `_render(...)` returns the rendered prompt as `str`.

## TDD note

This is a test-only change that relaxes an assertion, so there is no failing-test-first
phase. Verify that the edited test passes with the currently installed mcp-tools-py.

## Done when

- `test_rendered_prompt_python_toolkit` passes and does not reference `run_pylint_check`.
- The project's required checks pass.
- There is exactly one commit for this step.
