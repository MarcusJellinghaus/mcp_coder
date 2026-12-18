# Step 7 — Priority rank 1 only for open issues

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_7.md`) only. Write the tests first, then the code. One
commit.

## WHERE
- `src/mcp_coder/hub/core/assess/priority.py`
- `tests/hub/core/assess/test_priority.py`

## WHAT
`rank_of`: rank 1 additionally needs `issue["state"] == "open"`. Update
the docstring item 1 ("An open issue with a session-eligible …").

## ALGORITHM
```
if (issue["state"] == "open" and status is not None and status.session_eligible
        and not status.failure and draft.assignment == "me"
        and not draft.held and no_ignore):
    return (1, 0)
```

## Tests
- A closed `S04` issue assigned to me ranks `(5, 0)` (parametrise via the
  existing `_rank(..., state="closed")`).
- The open cases are unchanged.
