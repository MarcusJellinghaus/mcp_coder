# Step 1 — `log_phase` context manager / decorator + `phase_lines` fixture

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`
> exactly. Write the tests first (TDD), then the implementation. Use the MCP
> tools only. Run mypy, ruff and the targeted pytest (unit filter from
> CLAUDE.md) for the touched test files, and the formatter. This step is one
> commit.

## WHERE

- New: `src/mcp_coder/workflow_utils/phase_log.py`
- New: `tests/workflow_utils/test_phase_log.py`
- Modified: `tests/conftest.py` (new fixture `phase_lines`)

## WHAT

```python
# src/mcp_coder/workflow_utils/phase_log.py
class Phase:
    """Handle yielded by ``log_phase``; ``fail()`` marks the phase ``error``."""
    failed: bool
    def fail(self) -> None: ...

@contextmanager
def log_phase(name: str, step: int | None = None) -> Iterator[Phase]: ...
```

```python
# tests/conftest.py
@pytest.fixture
def phase_lines(caplog: pytest.LogCaptureFixture) -> Callable[[], list[dict[str, str]]]:
    """Return a reader of the phase lines logged so far (INFO captured)."""
```

## HOW

- `logger = logging.getLogger(__name__)`; log with `logger.info(fmt, *args)`
  (lazy %-formatting), never `extra=`.
- `from mcp_coder.llm.run_context import get_workflow` at module top
  (`cli/main.py` already loads that package at start-up).
- Do **not** add `log_phase` to `workflow_utils/__init__.py`; callers import
  `from mcp_coder.workflow_utils.phase_log import log_phase`.
- `@contextmanager` objects are `ContextDecorator`s and create a fresh
  generator per decorated call, so `@log_phase("x")` is thread-safe and needs
  no extra code. `ContextDecorator.__call__` is typed `(_F) -> _F`, so
  decorated signatures stay intact for mypy.
- The fixture calls `caplog.set_level(logging.INFO, logger="mcp_coder.workflow_utils.phase_log")`
  and returns a function that parses every record whose `getMessage()` starts
  with `phase=` into a dict via `dict(kv.split("=", 1) for kv in msg.split())`.

## ALGORITHM

```
handle = Phase(); wf = get_workflow() or "unknown"; suffix = f" step={step}" if step is not None else ""
logger.info("phase=%s event=start workflow=%s%s", name, wf, suffix); t0 = time.monotonic(); status = "ok"
try: yield handle; status = "error" if handle.failed else "ok"
except (SystemExit, KeyboardInterrupt): status = "exit"; raise
except BaseException: status = "error"; raise
finally: logger.info("phase=%s event=end status=%s duration_s=%.1f workflow=%s%s", name, status, monotonic()-t0, wf, suffix)
```

## DATA

- Lines exactly as in the summary's "Line format"; `duration_s` with one
  decimal; values contain no spaces.
- `Phase.failed: bool`, default `False`.

## Docstring (module + `log_phase`) must state

- The two line formats and that they are INFO (hidden at OUTPUT level; the
  coordinator runs workflows at INFO by default).
- Status rules: `exit` on `SystemExit`/`KeyboardInterrupt` (also a
  `sys.exit(1)` failure path), `error` on another exception or `fail()`; the
  decorator form takes its status from exceptions only. Exceptions are always
  re-raised unchanged.
- `workflow=unknown` when unset, also on worker threads (hub) that do not see
  the main thread's context.
- Do not decorate an `async def` (the phase would end before the body runs);
  use `with` inside it.
- `step` is not inherited by nested phases.

## Tests (`tests/workflow_utils/test_phase_log.py`) — write first

Use `set_workflow("implement")` from `mcp_coder.llm.run_context` where a
workflow is needed (the root autouse fixture resets it).

1. Success: start + end lines, `status=ok`, `duration_s` matches `^\d+\.\d$`,
   `workflow=implement`, no `step` key.
2. `step=3` appears on both lines.
3. Raised `ValueError` → `status=error`, the same exception object propagates.
4. `phase.fail()` → `status=error`, no exception.
5. Decorated function returning `False` → `status=ok`, return value unchanged;
   decorated function called twice → two start/end pairs.
6. `SystemExit` and `KeyboardInterrupt` → `status=exit`, re-raised.
7. Nesting: outer/inner → order start outer, start inner, end inner, end outer;
   inner has no `step` although outer has one.
8. `return` inside the `with` block (helper function) → end line logged,
   `status=ok`.
9. No workflow set → `workflow=unknown`.
10. All lines are logged at `logging.INFO` (check `record.levelno`), also for
    `status=error`.

## Checks

mypy, ruff, pytest `tests/workflow_utils/test_phase_log.py`, formatter.
