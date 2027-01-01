# Step 1: one helper for the first workflow label

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1
> only, tests first. Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/config/workflow_mapping.py`
- `src/mcp_coder/workflows/coordinator/core.py`, `cycle.py`

## WHAT

```python
def first_workflow_label(labels: Iterable[str]) -> str | None:
    """Return the first label that is a key of WORKFLOW_MAPPING, or None."""
```

## HOW

- Add it to `__all__` and to the module docstring's list.
- Delete `core._workflow_label`. `dispatch_workflow`, `_drop_running_issues` and
  `cycle._run_cycle` call `first_workflow_label(issue["labels"])`.
- `hub/core/cycles/launch_bot_records.py` is not touched: step 3 removes its copy.
- The `label in WORKFLOW_MAPPING` checks in `launch_bot.py` test any label and stay.

## ALGORITHM

```
return next((label for label in labels if label in WORKFLOW_MAPPING), None)
```

## DATA

A label name or `None`.

## TESTS

- `tests/config/test_workflow_mapping.py`: first of two workflow labels (input
  order), non-workflow labels skipped, no match and empty input → `None`.
- Slow / integration: none.
