# Step 1 — `WorkflowAbort` and the `run_guarded` abort branch

## LLM prompt

> Read `pr_info/steps/summary.md` (design and rules), then implement
> `pr_info/steps/step_1.md`. Write the tests first, then the implementation. Change
> only the files listed in this step. Finish with all checks passing; one commit.

## Precondition

The local `.venv` must be current: `mcp_workspace` must provide `UpdateBranchResult`
(test collection fails with an `ImportError` naming it otherwise). If it does not,
write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflow_utils/failure_handling.py` (modify)
- `tests/workflow_utils/test_workflow_abort.py` (new)

## WHAT

```python
class WorkflowAbort(BaseException):
    """A step's deliberate workflow failure; reported by the runtime, never swallowed."""

    def __init__(
        self, reason: str, stage: str, message: str, next_step: str | None = None
    ) -> None: ...

    @classmethod
    def from_llm_error(
        cls, exc: BaseException, stage: str, message: str | None = None
    ) -> "WorkflowAbort": ...


def run_guarded(
    body: Callable[[], int],
    *,
    ...,                                   # existing keyword parameters unchanged
    on_abort: Callable[[WorkflowAbort], None] | None = None,
) -> int: ...
```

## HOW

- Place `WorkflowAbort` directly after `WorkflowFailure`. It lives in this module
  (not a new one) because `run_guarded` catches it and the runtime imports this
  module; a separate module would create an import cycle.
- `WorkflowAbort` is a **plain** `BaseException` subclass: `super().__init__(message)`
  so `str(abort) == message`; store `reason`, `stage`, `message`, `next_step` as
  attributes. Not a dataclass (a frozen one raises `FrozenInstanceError` inside
  `log_phase` because `contextlib` sets `__traceback__`). The class docstring states
  why it derives from `BaseException` (the many `except Exception` lines must not
  swallow it) and that it must never be raised in async / langchain code or worker
  threads, and must never escape `run_workflow`.
- `run_guarded`: add `on_abort` as the last keyword parameter (default `None`) and
  document it in the docstring. Turn `_safe_net` into a generic helper so the hook
  is wrapped the same way:

```python
def _safe(handler: Callable[[Any], None], arg: Any) -> None:
    try:
        handler(arg)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.error("Safety net failure handling also failed: %s", exc, exc_info=True)
```

  Existing callers of `_safe_net(x)` become `_safe(_net, x)`.

## ALGORITHM

```
from_llm_error(exc, stage, message=None):
    reason = llm_failure_reason(exc) or "general"
    if message is None:
        message = format_mcp_unavailable_message(exc) if isinstance(exc, McpServersUnavailableError) else str(exc)
    return cls(reason, stage.format(reason=reason), message)

run_guarded try/except (new clause between `except SystemExit` and `except Exception`):
    except WorkflowAbort as abort:
        if on_abort is None:            # today's crash path, unchanged texts
            logger.error("Unexpected exception in workflow: %s", abort, exc_info=True)
            _safe(_net, abort)
        else:
            _safe(on_abort, abort)
        return 1
```

Callers write `raise WorkflowAbort.from_llm_error(e, "Prompt 1 ({reason})") from e`,
so `__cause__` is kept.

## DATA

- `WorkflowAbort` attributes: `reason: str` (key of a definition's `failure_labels`;
  unknown keys map to `general` later), `stage: str`, `message: str`,
  `next_step: str | None`.
- `run_guarded` return value: unchanged; `1` after a caught `WorkflowAbort`.

## Tests first (`tests/workflow_utils/test_workflow_abort.py`)

Reuse the patterns of `tests/workflow_utils/test_run_guarded.py` (autouse stub of
`failure_handling._branch_head`, patch `failure_handling.handle_workflow_failure`).

1. `WorkflowAbort` is a `BaseException` and not an `Exception`; a
   `try: raise … except Exception:` block does not catch it.
2. Attributes are stored; `str(abort) == message`; `next_step` defaults to `None`.
3. `from_llm_error`:
   - `LLMTimeoutError("t")` → reason `timeout`, stage `"Prompt 1 (timeout)"` from the
     template `"Prompt 1 ({reason})"`;
   - `McpServersUnavailableError("boom", unavailable_servers={"mcp-tools-py": "failed"})`
     → reason `mcp_unavailable`, message names `mcp-tools-py`;
   - `LLMAuthError(AUTH_MESSAGE)` (from `tests.logged_out_capture`) → reason `auth`,
     message `str(exc)`;
   - `RuntimeError("boom")` → reason `general`, message `"boom"`;
   - an explicit `message="x"` wins.
4. Raised inside `with log_phase("p"):` it propagates unchanged (same object) and the
   phase does not raise anything else.
5. `run_guarded` with a body raising `WorkflowAbort` and **no** `on_abort` → returns 1,
   `handle_workflow_failure` called once with the general category and a comment
   starting `"## ❌ Test Workflow Crashed"`.
6. With `on_abort=hook` → returns 1, `hook` called once with the same abort object,
   `handle_workflow_failure` not called.
7. With an `on_abort` that raises `RuntimeError` → returns 1 and logs
   "Safety net failure handling also failed" at ERROR.
8. Existing `test_run_guarded.py` tests keep passing unchanged.

## Done when

- The tests above pass; `run_guarded` stays at C901 ≤ 15.
- No caller of `run_guarded` changed behaviour (no caller passes `on_abort` yet).
