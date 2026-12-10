# Step 3 — First click on Status sorts descending

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly.
> TDD: tests first, then code. Run the checks listed below; all must pass. Produce one commit.

## WHERE

- `src/mcp_coder/hub/core/columns/base.py` — `ColumnSpec.first_order`
- `src/mcp_coder/hub/core/columns/basic.py` — `STATUS_COLUMN(first_order="desc")`
- `src/mcp_coder/hub/ui/tree_model.py` — `HubTreeModel.headerData`
- `tests/hub/core/columns/test_basic.py`, `tests/hub/ui/test_filter_header.py`
- `docs/hub/requirements.md` — R-14

## Tests first

`tests/hub/core/columns/test_basic.py`:
- `test_first_order`: `STATUS_COLUMN.first_order == "desc"`; every other column in
  `COLUMNS` has `"asc"`.

`tests/hub/ui/test_filter_header.py` (marker `hub_ui_integration`, file already marked):
- New parametrized `test_first_label_click_sort_order` over
  `(REPO_COL, AscendingOrder)` and `(STATUS_COL, DescendingOrder)`: open a fresh window
  (`_open`), `_click(qtbot, window, _label_centre(window, col))`, assert
  `header.sortIndicatorSection() == col` and `header.sortIndicatorOrder() == expected`.

## WHAT

```python
# hub/core/columns/base.py  (import Literal from typing)
first_order: Literal["asc", "desc"] = "asc"
"""Sort direction of the first click on the header."""
```

```python
# hub/ui/tree_model.py, in headerData after the DisplayRole branch
if role == Qt.ItemDataRole.InitialSortOrderRole:
    return (
        Qt.SortOrder.DescendingOrder
        if spec.first_order == "desc"
        else Qt.SortOrder.AscendingOrder
    )
```

Update the `headerData` docstring: "...; the first-click sort order."

## HOW

- `first_order` is a keyword field with a default, placed after the existing defaulted
  fields; no other `ColumnSpec` construction changes.
- Qt reads `InitialSortOrderRole` when a section that is not the current sort section is
  clicked. No click handler; `persistence.restore_table` is unaffected.
- If the click test shows ascending for Status, return the int value
  (`Qt.SortOrder.DescendingOrder.value`) instead of the enum and re-run.

## DATA

`ColumnSpec.first_order: Literal["asc", "desc"]`; `headerData(..., InitialSortOrderRole)`
→ `Qt.SortOrder`.

## Docs

`docs/hub/requirements.md` R-14: add "The first click sorts ascending, except Status:
descending (furthest along on top; `99` / `99f`, merged rows included, come first)."

## Checks

- `run_pytest_check` with the unit filter and `extra_args=["tests/hub/core/columns"]`.
- `run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_filter_header.py", "tests/hub/ui/test_tree_model_roles.py"])`.
- `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check` (Hub Core UI-Free contract);
  `run_format_code`; `git_commit(paths=[...])`.

Commit message: `feat(hub): first click on Status sorts descending`
