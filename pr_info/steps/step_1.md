# Step 1 — Workflow context variable, set by the CLI

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> TDD: write the tests first, then the code. Keep it minimal. Run format, mypy, ruff,
> the targeted unit tests, `run_lint_imports_check` and `run_tach_check`. One commit.

## WHERE

- New: `src/mcp_coder/llm/run_context.py` (leaf module: imports only `contextvars`)
- Modify: `src/mcp_coder/cli/main.py`
- Modify: `tests/conftest.py` (autouse reset fixture)
- New: `tests/llm/test_run_context.py`
- Modify: `tests/cli/test_main.py`

## WHAT

```python
# src/mcp_coder/llm/run_context.py
"""Process-wide run context for LLM logging: the workflow (CLI command) name.

Workflows call prompt_llm sequentially on the main thread; code that moves
prompt_llm into threads must run it under contextvars.copy_context().
"""
_workflow: ContextVar[str | None] = ContextVar("mcp_coder_workflow", default=None)

def set_workflow(name: str | None) -> None: ...
def get_workflow() -> str | None: ...
```

Do **not** re-export from `llm/__init__.py`.

## HOW

`cli/main.py`, inside the existing `if args.command:` block (around line 340):

```python
command = _command_name(args)
set_traffic_log_context(command)
set_workflow(command.replace(" ", "-"))
```

Import: `from ..llm.run_context import set_workflow` (cli already depends on `mcp_coder.llm`).

`tests/conftest.py` — new autouse fixture:

```python
@pytest.fixture(autouse=True)
def reset_workflow_context() -> Generator[None, None, None]:
    """Clear the workflow context variable around every test (it outlives a test on a worker)."""
    from mcp_coder.llm.run_context import set_workflow
    set_workflow(None)
    yield
    set_workflow(None)
```

## ALGORITHM

```
set_workflow(name): _workflow.set(name)
get_workflow():     return _workflow.get()
main(): name = _command_name(args); set_traffic_log_context(name); set_workflow(name.replace(" ", "-"))
```

## DATA

- `get_workflow()` → `str | None` (`None` when unset), e.g. `"implement"`, `"check-branch-status"`.

## Tests (write first)

`tests/llm/test_run_context.py`:
- unset → `get_workflow() is None`;
- `set_workflow("implement")` → `"implement"`; `set_workflow(None)` → `None`.

`tests/cli/test_main.py` (next to `test_main_sets_context_before_dispatch`):
- `sys.argv = ["mcp-coder", "check", "branch-status", ...]` with the command handler patched →
  `get_workflow() == "check-branch-status"` observed inside the patched handler
  (use a side effect that records `get_workflow()`).
- a single-word command (e.g. `implement` with `execute_implement` patched) → `"implement"`.
