# Step 2 — `LABELS` cell + Labels column

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Write the tests first, then the code. One commit: tests + implementation, checks passing.

## WHERE
- Modify `src/mcp_coder/hub/core/assess/status.py` (new cell, set in `StatusContributor.contribute`)
- Create `src/mcp_coder/hub/core/columns/labels.py`
- Modify `src/mcp_coder/hub/core/columns/__init__.py` (`COLUMNS`)
- Modify `tests/hub/core/assess/test_status.py`
- Create `tests/hub/core/columns/test_labels.py`
- Modify `tests/hub/core/columns/test_basic.py` (pinned `COLUMNS` ids),
  `tests/hub/core/test_column_filters.py` (`test_filterable_columns_of_registry` pins the filterable ids) and
  `tests/hub/core/columns/test_filter_values.py` (`test_filterable_columns` pins the filterable ids: add `"labels"`)

## WHAT
`assess/status.py`:
```python
LABELS: CellKey[tuple[str, ...]] = CellKey("labels")
"""The issue's labels without ``status-*`` ones, in issue order."""
```
In `StatusContributor.contribute`, next to `draft.set_cell(ASSIGNEES, ...)`:
```python
status = set(status_labels(issue["labels"]))
draft.set_cell(LABELS, tuple(l for l in issue["labels"] if l not in status))
```
(Use the cached labels, not the pending label.)

`columns/labels.py`, modelled on `columns/assignees.py`:
```python
def _names(row: RowView) -> tuple[str, ...]  # row.cells.get(LABELS) or ()
def _text(row: RowView) -> str               # ", ".join(_names(row))

LABELS_COLUMN = ColumnSpec(
    id="labels", header="Labels", order=58, width=140, default_visible=False,
    parts=frozenset({ISSUE}), text=_text,
    sort_key=lambda row: _text(row).casefold(), background=_none,
    tooltip=lambda row: _text(row) or None,
    filter_values=lambda row: _names(row) or ("",),
)
```

## HOW
- Register `LABELS_COLUMN` in `COLUMNS` after `AUTHOR_COLUMN` (order 58 sits between Author 57 and Tasks 60).
- PR rows (`pr_rows.py`) set no `LABELS` cell → blank text, filter value `""`. No change to `pr_rows.py`.

## DATA
- Cell value: `tuple[str, ...]`, may be empty.
- Column text: `"bug, hub"`; filter values: `("bug", "hub")` or `("",)`.

## Tests
- `test_status.py`: `LABELS` holds the non-status labels in issue order; empty tuple when the issue has only status labels.
- `columns/test_labels.py`: text joins labels; blank when no cell (e.g. a `make_row` without the cell, standing in for a PR row); `filter_values` → labels or `("",)`; hidden by default; sort key casefolded.
- Update the pinned column ids in `columns/test_basic.py` and the filterable ids sets in `test_column_filters.py` and `columns/test_filter_values.py` (add `"labels"`).
