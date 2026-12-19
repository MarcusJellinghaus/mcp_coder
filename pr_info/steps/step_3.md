# Step 3 — Runtime hook `abort_report_guard`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Write the tests first, then the code. The hook is optional and defaults to
> `None`; no existing workflow changes behaviour. One commit for this step.

## WHERE

- `src/mcp_coder/workflow_utils/runtime.py`
- `tests/workflow_utils/test_runtime.py`
- `docs/architecture/workflows.md` — add the field to the "Definition" bullet
  list and one sentence under "Runtime".

## WHAT

```python
@dataclass(frozen=True)
class WorkflowDefinition:
    ...
    crash_label_id: str | None = None
    abort_report_guard: Callable[["RunContext"], bool] | None = None
```

Docstring: "Called before an abort is reported; False means the issue moved on
(closed or another status): the abort is only logged, with no label and no
comment. Crashes are not guarded."

## HOW

In `_report_abort(run, abort)`, first lines:

```python
guard = run.definition.abort_report_guard
if guard is not None and not guard(run):
    logger.error("Issue #%s moved on; abort not reported: %s: %s",
                 run.issue_number, abort.stage, abort.message)
    return
```

`run_guarded` still returns 1 after `on_abort`, so the exit code stays 1.

## DATA

No new return values.

## Tests (write first)

- Guard returns False → `handle_workflow_failure` not called, exit code 1,
  the log line contains the stage.
- Guard returns True → abort reported as before (label + comment).
- No guard → unchanged behaviour (existing tests keep passing).
- A crash (plain exception) with a guard returning False is still netted
  (guard not consulted).
