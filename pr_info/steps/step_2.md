# Step 2 — Delegate: custom painting only where needed, one lookup per cell

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`
> (this file) only. Step 1 (`PAINT_ROLE`, `multiData`) is already in. Write the
> tests first, then the code, then make the project's checks pass. One commit
> for this step.

## WHERE

- `src/mcp_coder/hub/ui/delegate.py`
- `src/mcp_coder/hub/ui/main_window.py` (`__init__`, `_setup_tree`)
- `docs/hub/architecture.md` (UI thread budget: new rule U8)
- Tests: new `tests/hub/ui/test_repaint_calls.py`; update
  `tests/hub/ui/test_delegate.py`, `tests/hub/ui/test_attention_marker.py`,
  `tests/hub/ui/test_scale.py` (`_view`)

## WHAT

```python
class RowHeightDelegate(QStyledItemDelegate):
    """Tree-wide: only the row height (font height + _ROW_PADDING). Paints in C++."""
    def sizeHint(self, option, index) -> QSize          # moved from CellDelegate unchanged

class CellDelegate(RowHeightDelegate):
    def paint(self, painter, option, index) -> None     # one data(PAINT_ROLE) call

def custom_columns(columns: Sequence[ColumnSpec]) -> list[int]:
    """Positions of the columns with a chip, a link, or the next_action "!"."""

def install_delegates(tree: QAbstractItemView, columns: Sequence[ColumnSpec]) -> CellDelegate:
    """RowHeightDelegate tree-wide, one CellDelegate on every custom column; returns it."""
```

Export `RowHeightDelegate`, `custom_columns`, `install_delegates` in `__all__`.
Update the module docstring (no longer "installed for every column").

## HOW

- `install_delegates`: both delegates are parented to `tree` (`CellDelegate._view()`
  relies on its parent being the view).
  `tree.setItemDelegate(RowHeightDelegate(tree))`; one `CellDelegate(tree)` set
  with `tree.setItemDelegateForColumn(i, cell)` for each `i` in `custom_columns`.
- `main_window.HubMainWindow.__init__`: replace `self._delegate =
  CellDelegate(self.tree)` (today at `main_window.py:99`) with
  `self._delegate = install_delegates(self.tree, self._columns)` — it stays in
  `__init__` (pylint W0201, attribute-defined-outside-init). In `_setup_tree`
  only remove `tree.setItemDelegate(self._delegate)`; keep the viewport event
  filter and `link_clicked` wiring.
- With uniform row heights the tree asks `sizeHint` only for the first row, so
  the tree-wide `RowHeightDelegate` keeps the padding even when every custom
  column is hidden, at no per-paint cost.
- Hover / hit-testing (`link_rect`, `_marker_of`, `helpEvent`) keep their
  existing role lookups (issue Finding 4: negligible).
- Tests that build a view by hand use `install_delegates` instead of
  `view.setItemDelegate(CellDelegate(view))`.

## ALGORITHM

```text
custom_columns(columns):
    return [i for i, spec in enumerate(columns)
            if spec.chip is not None or spec.link is not None or spec.id == "next_action"]

CellDelegate.paint(painter, option, index):
    cell = index.data(PAINT_ROLE)
    if not isinstance(cell, CellPaint): super().paint(...); return
    if cell.chip:   _paint_cell(..., _chip_drawer(cell.chip))
    elif cell.link: _paint_cell(..., _link_drawer(cell.link, cell.plain))
    elif cell.marker: _paint_cell(..., _marker_drawer(cell.marker[0]))
    else: super().paint(...)
```

## DATA

`install_delegates` returns the `CellDelegate` (the window connects its
`link_clicked` and installs it as viewport event filter).

## Tests (write first)

- `test_delegate.py`: replace `test_window_uses_one_cell_delegate_for_the_whole_tree`
  — the window's tree-wide delegate is a `RowHeightDelegate` and not a
  `CellDelegate`; `itemDelegateForColumn` is the window's `CellDelegate`
  exactly for `issue`, `status`, `jenkins`, `pr`, `next_action` and `None`
  elsewhere.
- Row height: with every custom column hidden, the first row's
  `rowHeight`/`visualRect` height is still ≥ font height + 10.
- The existing chip / link / marker painting and hover tests pass unchanged
  apart from the setup.
- New `tests/hub/ui/test_repaint_calls.py` (marker `hub_ui_integration`, like
  the other Qt tests), no timing:
  - Before creating model and delegates, `monkeypatch` counting wrappers onto
    every Qt virtual that `HubTreeModel`, `RowHeightDelegate` or `CellDelegate`
    overrides in Python: of the model names `data`, `multiData`, `index`,
    `parent`, `rowCount`, `columnCount`, `headerData`, `flags`, `hasChildren`,
    `sibling`, and of the delegate names `paint`, `sizeHint`, `helpEvent`,
    `eventFilter`, `initStyleOption`, wrap each one that is in the class's own
    `vars()` (wrappers call the original; `parent` takes `*args`). Do not
    wrap an inherited C++ method: the wrapper would add a crossing that does
    not exist. Assert `"flags" not in vars(HubTreeModel)` (step 1 removed it).
  - Fixed tree: 17 rows from `tests.hub.builders` (`make_row`, `make_snapshot`),
    some with a status chip and an attention marker, one label-only group
    with children; `QTreeView` with uniform row heights, `install_delegates`,
    `expandAll()`, resized to show every row (the group's children included),
    shown; `processEvents`. Assert the number of painted rows is 17 (walk the
    expanded tree with `indexBelow` from the first row).
  - Reset counters, `view.viewport().repaint()`, read counters. The header is a
    separate widget and is not repainted by this call; `headerData` is still
    counted, so a header repaint triggered by the viewport would show.
  - Module docstring states today's baseline (issue Finding 1: ≈ 2,567 `data`
    + 255 `index` + 238 `paint` + 85 `parent` per repaint, plus one `flags`
    per painted cell and the `rowCount` / `columnCount` of `hasIndex`).
  - Assert each count ≤ a per-method bound = measured value + ~25 %, and the
    sum over every wrapped method (model and delegates, `flags` /
    `headerData` / `sizeHint` included when wrapped) ≤ 1,200. If the measured
    sum exceeds 1,200, write one line to `pr_info/.blocked.txt` naming the
    measured counts and stop.

## Docs

`docs/hub/architecture.md`, UI thread budget table: add

| U8 Python crossings | Every Qt → Python call takes the GIL, so a busy worker multiplies its cost. Per repaint the model answers one `multiData` per cell; `index()` checks bounds itself; `CellDelegate` (one `PAINT_ROLE` lookup) sits only on chip / link / "!" columns, every other cell paints in C++; `RowHeightDelegate` gives the row height tree-wide. `test_repaint_calls.py` bounds the count. | `hub/ui/tree_model.py`, `hub/ui/delegate.py` |
