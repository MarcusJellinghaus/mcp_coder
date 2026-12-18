# Step 4 — Turn on PR rows without an issue

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`) only. Write the tests first, then the code. One
commit.

## Precondition
`src/mcp_coder/hub/core/sources/pr_health.py` must stay within the project's
file-size limit after adding one line. If it does not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE
- `src/mcp_coder/hub/core/sources/open_prs.py` — `PrRowData`
- `src/mcp_coder/hub/core/sources/pr_health.py` — the `PrRowData(...)` call
- `src/mcp_coder/hub/core/pr_rows.py`
- `tests/hub/core/test_pr_rows.py`

## WHAT
```python
# PrRowData, new last field:
requested_reviewers: tuple[str, ...] = ()
"""Logins of the PR's requested reviewers."""

# pr_health.py, in the PrRowData(...) call:
requested_reviewers=tuple(pr.get("requested_reviewers", [])),

# pr_rows.py
def pr_turn(data: PrRowData, text: str, me: str | None) -> str:
    """Return 👤 when I am the author or a requested reviewer, 👥 while
    waiting for someone else, else ``""``."""
```
In `_row`, add `TURN_CELL.name: turn` to the `CellMap` only when `turn` is
not empty.

## ALGORITHM
```
if _is_me(data.author, me) or any(_is_me(r, me) for r in data.requested_reviewers):
    return TURN_ME
if text.startswith(PR_NEXT_ACTIONS[4]):   # "waiting for"
    return TURN_OTHERS
return ""
```

## Tests (`test_pr_rows.py`)
- Author me → 👤.
- Requested reviewer me (casefolded) → 👤.
- Author `alice`, approved PR (text `waiting for @alice`) → 👥.
- Author `alice`, not approved, me not requested (text `review`) → no
  `TURN_CELL`.
