# Step 1 — Runtime additions: `crash_label_id`, `auto_merge`, `run_workflow_result`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the implementation. Keep every existing runtime behaviour;
> all three additions are backward-compatible. One commit.

## WHERE

- `src/mcp_coder/workflow_utils/runtime.py`
- `tests/workflow_utils/test_runtime.py`
- `docs/architecture/workflows.md`

## WHAT

```python
@dataclass(frozen=True)
class WorkflowDefinition:
    ...                                   # existing fields unchanged
    crash_label_id: str | None = None     # new, last field

@dataclass(frozen=True)
class RunContext:
    ...                                   # existing fields unchanged
    auto_merge: bool = False              # new, last field

def run_workflow_result(
    run: RunContext, script: Callable[[RunContext], object]
) -> tuple[int, object | None]: ...

def run_workflow(run: RunContext, script: Callable[[RunContext], object]) -> int:
    return run_workflow_result(run, script)[0]
```

## HOW

- Move the body of `run_workflow` into `run_workflow_result`; `run_workflow` delegates.
- `general_category` passed to `failure_handling.run_guarded` becomes
  `definition.crash_label_id or definition.failure_labels["general"]`.
- `_report_abort` keeps mapping `abort.reason` through `failure_labels` (crash label not used).
- Update the module docstring: notice steps (comment posted, run continues) are a second
  exception to "a step never touches comments", next to terminal outcome steps.
- Docstrings of both dataclasses document the new attributes.

## ALGORITHM

```
results = []
def body():
    value = script(run); results.append(value)
    return _finish(run, value)
rc = run_guarded(body, ..., general_category=crash_label_id or failure_labels["general"], ...)
return rc, (results[0] if results else None)
```

## DATA

- `run_workflow_result` returns `(exit_code, script_return_value)`; the value is `None` when
  the script did not return (abort or crash).

## Tests (write first) — `tests/workflow_utils/test_runtime.py`

- crash with `crash_label_id="c_crash"` → `handle_workflow_failure` gets category `c_crash`.
- crash without `crash_label_id` → category `failure_labels["general"]` (existing behaviour).
- `WorkflowAbort` with `crash_label_id` set → category still from `failure_labels`.
- `RunContext(...)` without `auto_merge` → `False`.
- `run_workflow_result`: result object → `(0, result)`; script returning `3` → `(3, 3)`;
  abort → `(1, None)`; crash → `(1, None)`.
- `run_workflow` still returns only the int.

## Docs — `docs/architecture/workflows.md`

- Definition contract bullet: add `crash_label_id` (crash label, defaults to `failure_labels["general"]`).
- Run-context bullet: add `auto_merge`.
- Runtime contract: add `run_workflow_result(run, script)` (exit code + script result; used
  for a handover between two runtime calls).
- Remove the `crash_label_id` and `auto_merge` lines from "Later extensions".
