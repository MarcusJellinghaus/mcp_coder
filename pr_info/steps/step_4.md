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
WAITING_RANK = 4
"""Rank ``pr_next_action`` returns for ``waiting for @author``."""

def pr_turn(data: PrRowData, rank: int, me: str | None) -> str:
    """Return 👤 when I am the author or a requested reviewer, 👥 while
    waiting for someone else (``WAITING_RANK``), else ``""``."""
```
`pr_next_action` returns `WAITING_RANK` instead of the literal `4`. In `_row`,
`turn = pr_turn(data, rank, ctx.me)` with the `rank` already returned by
`pr_next_action`; add `TURN_CELL.name: turn` to the `CellMap` only when
`turn` is not empty. The Next Action text is not read.

## ALGORITHM
```
if _is_me(data.author, me) or any(_is_me(r, me) for r in data.requested_reviewers):
    return TURN_ME
if rank == WAITING_RANK:
    return TURN_OTHERS
return ""
```

## Tests (`test_pr_rows.py`)
- Author me → 👤.
- Requested reviewer me (casefolded) → 👤.
- Author `alice`, approved PR (`pr_next_action` rank `WAITING_RANK`) → 👥.
- Author `alice`, not approved, me not requested (rank 3, review) → no
  `TURN_CELL`.
- `pr_turn` unit cases by rank: `WAITING_RANK` with another author → 👥;
  ranks 0–3 with another author and me not requested → `""`.
