# Step 6 — "Assigned to" column

## LLM prompt
Read `pr_info/steps/summary.md` and §3 of issue #1661, then implement this step (`pr_info/steps/step_6.md`). Write the tests first, then the code. Run format, mypy, ruff, and pytest with the unit filter on the test files below. Make one commit.

## WHERE
- `src/mcp_coder/hub/core/assess/status.py` — `ASSIGNEES` cell
- New: `src/mcp_coder/hub/core/columns/assignees.py` — `ASSIGNED_TO_COLUMN`
- `src/mcp_coder/hub/core/columns/__init__.py` — register it between `NEXT_ACTION_COLUMN` and `TASKS_COLUMN`
- Tests:
  - `tests/hub/core/assess/test_status.py`
  - new: `tests/hub/core/columns/test_assignees.py`
  - `tests/hub/core/columns/test_basic.py` (registry list)
  - `tests/hub/core/columns/test_filter_values.py` (set of filterable columns)
  - `tests/hub/ui/test_main_window.py` (only if a count or order assertion breaks)

## WHAT
`status.py`:
```python
ASSIGNEES: CellKey[tuple[str, ...]] = CellKey("assignees")
"""The issue's assignee logins; the current user (casefolded match) shows as ``me``."""

def assignee_names(assignees: list[str], me: str | None) -> tuple[str, ...]
```
`StatusContributor.contribute` ends with `draft.set_cell(ASSIGNEES, assignee_names(issue["assignees"], ctx.me))`.

`columns/assignees.py`:
```python
def _names(row: RowView) -> tuple[str, ...]          # row.cells.get(ASSIGNEES) or ()
def _text(row: RowView) -> str                        # ", ".join(_names(row))

ASSIGNED_TO_COLUMN = ColumnSpec(
    id="assigned_to", header="Assigned to", order=55, width=120, default_visible=False,
    parts=frozenset({ISSUE, ME.name}), text=_text, sort_key=lambda row: _text(row).casefold(),
    background=_none, tooltip=lambda row: _text(row) or None,
    filter_values=lambda row: _names(row) or ("",),
)
```

## DATA
- `assignee_names(["Alice", "bob"], "alice") == ("me", "bob")`
- `assignee_names([], "alice") == ()`
- `assignee_names(["bob"], None) == ("bob",)`

## Tests
- `test_status.py`: the `ASSIGNEES` cell value for me / other / none.
- `test_assignees.py`: text, sort key, tooltip, filter values (one value per login; `("",)` for an unassigned row), and hidden by default.
- `test_basic.py`:
  - The registry order includes `"assigned_to"` before `"tasks"`.
  - The hidden list is `["assigned_to", "tasks"]`.
- `test_filter_values.py`: `test_filterable_columns_are_repo_status_pr_jenkins_session` expects `{"repo", "status", "pr", "jenkins", "session", "assigned_to"}`. Rename the test to match.
