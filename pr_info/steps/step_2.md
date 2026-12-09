# Step 2 — Stop CLI command unit tests from calling the real `enable_crash_logging`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 is already committed. Keep the change minimal. Run the checks listed
> at the end; all must pass. Make exactly one commit for this step.

## WHERE

- `tests/cli/commands/conftest.py`
- `vulture_whitelist.py`

## WHAT

```python
@pytest.fixture(autouse=True)
def _mock_enable_crash_logging() -> Generator[None, None, None]:
    """Auto-mock enable_crash_logging across the workflow command modules."""
```

## HOW

- Place it directly after `_mock_resolve_claude_settings_path` and follow the
  same `ExitStack` pattern (`Generator`, `patch` are already imported).
- Patch target per module: `f"{mod}.enable_crash_logging"` for these six
  modules under `mcp_coder.cli.commands`:
  `create_plan`, `create_pr`, `fix_ci`, `fix_conflict`, `implement`, `review`.
- Docstring: keeps tests from writing empty crash logs to the real filesystem
  and from repointing the pytest worker's faulthandler; tests can override by
  patching the function explicitly.
- Tests that already use `@patch("...enable_crash_logging")` stack on top of
  this mock and keep their `assert_called_once_with` checks — no edits there.
- `vulture_whitelist.py`: after the `_._mock_resolve_claude_settings_path`
  entry, add

  ```python
  # cli/commands/conftest.py - Autouse fixture to mock enable_crash_logging
  _._mock_enable_crash_logging
  ```

## ALGORITHM

```
modules = [six module paths]
with ExitStack() as stack:
    for mod in modules: stack.enter_context(patch(f"{mod}.enable_crash_logging"))
    yield
```

## DATA

- Fixture yields `None`; each patched name is a default `MagicMock`.

## Tests

No new test: the fixture itself is the deliverable (TDD not applicable). The
existing tests in the six command test files are the verification.

## Checks

- `mcp__mcp-tools-py__run_pytest_check` with the unit-filter `markers` from
  CLAUDE.md and `extra_args` = `tests/cli/commands/test_create_plan.py`,
  `tests/cli/commands/test_create_pr.py`, `tests/cli/commands/test_fix_ci.py`,
  `tests/cli/commands/test_fix_conflict.py`,
  `tests/cli/commands/test_implement.py`, `tests/cli/commands/test_review.py`
- `mcp__mcp-tools-py__run_mypy_check`
- `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_vulture_check`
- Full unit suite once (unit-filter `markers`, no `extra_args`)
- `mcp__mcp-tools-py__run_format_code`, then commit:
  `test(cli): mock enable_crash_logging in command tests`
