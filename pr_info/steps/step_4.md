# Step 4 — Row action `HISTORY` and its registration

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`) only. `load_history` / `HistoryPayload` from
step 3 exist in `src/mcp_coder/hub/core/history.py`. TDD: write
`tests/hub/core/actions/test_issue_history.py` and update the row-menu test
first, then the action. Run pylint, the fast pytest set (`-n auto`), mypy and
lint-imports; all must pass. Format the code and make exactly one commit.

## WHERE

- Create `src/mcp_coder/hub/core/actions/issue_history.py`
- `src/mcp_coder/hub/core/actions/__init__.py` (import + append `HISTORY` as
  the **last** element of `ACTIONS`)
- Create `tests/hub/core/actions/test_issue_history.py`
- `tests/hub/core/actions/test_refresh_issue.py`

## HOW

```python
from .. import history          # module import: tests patch history.load_history
from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext
```

## WHAT

```python
def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool: ...
def _history(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

HISTORY = Action(
    id="history",
    label="History",
    order=130,
    scope="row",
    applies=_always,
    run=_history,
    busy_label="loading history…",
)
```

## ALGORITHM

```
_history:
  if row is None: return ActionResult(ok=False, message="issue not listed")
  payload = history.load_history(ctx.registry, row.repo_name, row.key, ctx.snapshot.paused_until)
  return ActionResult(ok=True, payload=payload)     # ok even when both parts failed
```

## DATA

`ActionResult(ok=True, payload=HistoryPayload)`; no `issues`, `memory` or
`refresh` — nothing is merged into the snapshot or cached.

## Tests

`tests/hub/core/actions/test_issue_history.py`:
- Registration: `ACTIONS[-1] is HISTORY`; id, label, `order == 130`,
  `scope == "row"`, `inline is False`, `busy_label == "loading history…"`,
  `applies(None, None, make_snapshot())` is `True`.
- Run with `history.load_history` monkeypatched to a recorder returning a
  fixed `HistoryPayload`: called once with `(ctx.registry, row.repo_name,
  row.key, ctx.snapshot.paused_until)`; result `ok=True` and the payload is
  that object. Use a snapshot with `paused_until` set to check it is passed.
- Payload with both errors set → still `ok=True`.
- `row=None` → `ok=False`, `load_history` not called.

`tests/hub/core/actions/test_refresh_issue.py`: rename
`test_row_menu_lists_open_and_refresh_issue` to
`test_row_menu_lists_open_refresh_issue_and_history` and expect
`["Open issue", "Refresh issue", "History"]`.
