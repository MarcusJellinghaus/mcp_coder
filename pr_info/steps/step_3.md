# Step 3 — Shared formatter-config step (`workflow_steps/commit.py`)

## LLM prompt

> Read `pr_info/steps/summary.md` (design and rules), then implement
> `pr_info/steps/step_3.md`. Steps 1–2 (`WorkflowAbort`, `workflow_utils/runtime.py`)
> are done. Write the tests first, then the implementation. Change only the files
> listed in this step. Finish with all checks passing; one commit.

## WHERE

- `src/mcp_coder/workflow_steps/commit.py` (modify: add one function)
- `tests/workflow_steps/test_commit_formatter_step.py` (new)

## WHAT

```python
def require_formatter_config(run: RunContext, *, reason: str, stage: str) -> None:
    """Stop the run when the formatter configuration cannot be used.

    Raises:
        WorkflowAbort: With ``reason``, ``stage`` and the configuration error as
            message, when ``check_formatter_config`` reports one.
    """
```

## HOW

- Place it directly after `check_formatter_config`.
- Imports: `from mcp_coder.workflow_utils.failure_handling import WorkflowAbort` and
  `from mcp_coder.workflow_utils.runtime import RunContext`.
- `check_formatter_config` itself is **unchanged** and keeps returning `str | None`
  (`workflows/rebase_guards.py` and `cli/commands/check_branch_status.py` rely on it).
- The new function calls `check_formatter_config` by name from its own module, so
  tests patch `mcp_coder.workflow_steps.commit.check_formatter_config`.
- `check_formatter_config` carries `@log_phase("formatter_config")`; the abort is
  raised after it has returned, so the phase still ends with status `ok`, as today.
- Docstring: a shared step for workflows run by `run_workflow`; reason and stage are
  parameters because each workflow reports the failure under its own taxonomy.
- No existing caller changes in this step (`create_plan` uses it in step 4;
  `implement` / `fix_ci` move to it in #1887 / #1889).

## ALGORITHM

```
error = check_formatter_config(run.project_dir, warn_legacy_key=True)
if error:
    raise WorkflowAbort(reason, stage, error)
```

## DATA

- Returns `None`; raises `WorkflowAbort(reason, stage, message=<error text>)`.

## Tests first (`tests/workflow_steps/test_commit_formatter_step.py`)

Build a `RunContext` with a minimal `WorkflowDefinition`
(`failure_labels={"general": "x"}`, `step_texts={}`) and `project_dir=tmp_path`.

1. `check_formatter_config` patched to return `None` → returns `None`; called once
   with `(tmp_path, warn_legacy_key=True)`.
2. Patched to return `"No formatter declared"` → `pytest.raises(WorkflowAbort)` with
   `reason`, `stage` equal to the passed values and `message == "No formatter declared"`.

## Done when

- Tests pass; no other module changed.
