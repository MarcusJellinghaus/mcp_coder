# Step 2: one helper for the label swap

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2
> only, tests first. Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/workflow_utils/issue_helpers.py`
- `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/hub/core/actions/hand_to_bot.py`, `merge.py`
- `src/mcp_coder/hub/core/cycles/launch_bot_records.py`

## WHAT

```python
def swap_label(issue: IssueData, old: str, new: str) -> IssueData:
    """Return a copy of ``issue`` without ``old`` and with ``new`` once.

    The input dict and its labels list are shared with caches and snapshots,
    so neither is mutated.
    """
```

## HOW

- Add to `__all__` and to the module docstring's topics.
- `cycle.py`: delete `_apply_escalations` and the `copy` import. At its call site:
  ```python
  swapped = [
      swap_label(i, PR_CREATED_LABEL, escalated[i["number"]])
      if i["number"] in escalated else i
      for i in all_issues
  ]
  ```
- `hand_to_bot.py`: `replacement = swap_label(fresh, PR_CREATED_LABEL, label)`.
- `merge.py`: `replacement = swap_label(issue, cache_old, new)`. `cache_old` is not
  on the issue when `old is None`, so `new` is still added.
- `launch_bot_records.py`: delete `_swap` and the `copy` import; use `swap_label`.
- Remove `cast` imports that become unused.

## ALGORITHM

```
labels = [l for l in issue["labels"] if l != old]
if new not in labels: labels.append(new)
swapped = copy.copy(issue); swapped["labels"] = labels
return swapped
```

## DATA

A new `IssueData`; other fields are shallow-copied.

## TESTS

- `tests/workflow_utils/test_issue_helpers.py`: old removed and new appended;
  new already present → once; old absent → new still added; input dict and list
  unchanged.
- Existing hub action and cycle tests must pass. A changed label order is allowed
  after "Hand to bot" and merge.
- Slow / integration: none.
