# Step 1 — `open_issue` row action

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only. TDD: write the tests first, then the code. Use `src/mcp_coder/hub/core/actions/open_pr.py` and `tests/hub/core/actions/test_open_pr.py` as the pattern. Run the checks listed in the summary; all must pass. Then make one commit.

## WHERE

- New: `src/mcp_coder/hub/core/actions/open_issue.py`
- New: `tests/hub/core/actions/test_open_issue.py`
- Modify: `src/mcp_coder/hub/core/actions/__init__.py`

## WHAT

```python
# open_issue.py
"""Row action ``open_issue``: open the row's GitHub issue in the browser."""
import webbrowser

def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool: ...
def _open(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

OPEN_ISSUE = Action(
    id="open_issue",
    label="Open issue",
    order=110,
    scope="row",
    applies=_always,
    run=_open,
)  # no busy_label
```

## HOW

- `__init__.py`: `from .open_issue import OPEN_ISSUE` and append `OPEN_ISSUE` to `ACTIONS`, after `OPEN_PR`.
- `webbrowser` is imported at module level, so tests patch `f"{open_issue.__name__}.webbrowser.open"` as `test_open_pr.py` does.

## ALGORITHM

```
_open(ctx, row):
    if row is None: return ActionResult(ok=False, message="issue not listed")
    if not webbrowser.open(row.url): return ActionResult(ok=False, message=f"could not open {row.url}")
    return ActionResult(ok=True)
```

## DATA

`ActionResult(ok=True)` or `ActionResult(ok=False, message=...)`. No `issues`, `memory` or `refresh`.

## Tests (`test_open_issue.py`)

Helpers: `make_row`, `make_snapshot`, `make_registry` from `tests.hub.conftest`; an `ActionContext` like `_ctx()` in `test_open_pr.py`; a `_patch_open(monkeypatch, returns)` that records the URLs.

1. `test_run_opens_issue_url`: `returns=True` → calls `== [row.url]`, result `== ActionResult(ok=True)`.
2. `test_run_browser_failure_is_not_ok`: `returns=False` → `ok is False`, message names the url.
3. `test_run_without_row_is_not_ok`: `row=None` → `ok is False`, browser not called.
4. `test_open_issue_is_registered_row_action`: `OPEN_ISSUE in ACTIONS`; `id == "open_issue"`, `label == "Open issue"`, `scope == "row"`, `busy_label is None`; `applies(make_row(), None, make_snapshot()) is True`.

## Commit

`feat(hub): add open_issue row action`
