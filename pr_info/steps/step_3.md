# Step 3 — Double-click ids on the Issue and Status columns

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only. Steps 1–2 are done. TDD: write the test first, then the code. No change in `hub/ui`. Run the checks listed in the summary (including lint-imports); all must pass. Then make one commit.

## WHERE

- Modify: `src/mcp_coder/hub/core/columns/basic.py`
- Modify: `tests/hub/core/columns/test_basic.py`

## WHAT

```python
# basic.py
from ..actions.open_issue import OPEN_ISSUE
from ..actions.refresh_issue import REFRESH_ISSUE

ISSUE_COLUMN = ColumnSpec(..., double_click=OPEN_ISSUE.id)
STATUS_COLUMN = ColumnSpec(..., double_click=REFRESH_ISSUE.id)
```

One added line per spec; no other column changes.

## HOW

- `hub.core.actions` imports nothing from `hub.core.columns`, so the import is cycle-free. Confirm it with `run_lint_imports_check` and the test run.
- H1b's view already dispatches `ColumnSpec.double_click` through the registry.

## ALGORITHM

None (data only).

## DATA

`ISSUE_COLUMN.double_click == "open_issue"`, `STATUS_COLUMN.double_click == "refresh_issue"`. The Title, Repo and Next Action columns keep `None`.

## Tests (`test_basic.py`)

1. `test_double_click_ids`: `ISSUE_COLUMN.double_click == "open_issue"`, `STATUS_COLUMN.double_click == "refresh_issue"`, and `TITLE_COLUMN`, `REPO_COLUMN` and `NEXT_ACTION_COLUMN` have `double_click is None`.

## Commit

`feat(hub): double-click Issue opens it, Status refreshes it`
