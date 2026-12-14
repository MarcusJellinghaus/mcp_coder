# Step 1 — Model: fewer crossings per cell

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`
> (this file) only. Write the tests first, then the code, then make the
> project's checks pass. One commit for this step.

## WHERE

- `src/mcp_coder/hub/ui/tree_model.py`
- Tests: `tests/hub/ui/test_tree_model_roles.py` (multiData, PAINT_ROLE),
  `tests/hub/ui/test_tree_model.py` (`index()` bounds, `flags()`)

## WHAT

```python
PAINT_ROLE: int = Qt.ItemDataRole.UserRole + 6
"""Role returning the cell's ``CellPaint``: everything ``CellDelegate.paint`` reads, in one call."""

class CellPaint(NamedTuple):
    chip: QColor | None              # as CHIP_ROLE
    link: str | None                 # as LINK_ROLE, but None unless it occurs in the cell text
    marker: tuple[Attention, str] | None  # as MARKER_ROLE
    plain: bool                      # ForegroundRole is GREY (dimmed / stale cell)

class HubTreeModel:
    def index(self, row: int, column: int, parent: _AnyIndex = _ROOT) -> QModelIndex
    def data(self, index: _AnyIndex, role: int = DisplayRole) -> Any
    def multiData(self, index: _AnyIndex, roleDataSpan: QModelRoleDataSpan | QModelRoleData) -> None
    def _value(self, mnode: _Node, column: int, role: int) -> Any   # the one role resolver
```

Add `PAINT_ROLE` and `CellPaint` to `__all__`; add `PAINT_ROLE` to `_SERVED_ROLES`.

Remove `HubTreeModel.flags()` (today at `tree_model.py:647`): it returns what
Qt's built-in `QAbstractItemModel::flags` returns (`ItemIsEnabled |
ItemIsSelectable` for a valid index, `NoItemFlags` otherwise), and
`QTreeView::drawRow` asks it once per painted cell, so the Python override costs
one crossing per cell per repaint for nothing.

## HOW

- `flags()` is deleted; the C++ default answers without entering Python.
- `index()` no longer calls `hasIndex` (which crosses into Python twice, for
  `rowCount` and `columnCount`).
- The body of today's `data()` after the validity check moves to `_value`
  unchanged; `data()` becomes the validity check + `_value`.
- `multiData` is called by Qt's `QStyledItemDelegate::initStyleOption` once per
  cell (verified by a probe on PySide6 6.12.1: a Python override is
  dispatched, `list(span)` yields `QModelRoleData` items, `setData` works). The
  span is not typed as iterable in the stubs: iterate
  `cast(Iterable[QModelRoleData], roleDataSpan)`.
- `PAINT_ROLE` is answered in `_value`: for a row from `cell(row, spec)` and
  `_row_marker`; for a label-only node `CellPaint(None, None, _label_marker(node)
  if spec.id == _NEXT_ACTION else None, False)`.

## ALGORITHM

```text
index(row, column, parent):
    if parent valid and parent.column() != 0: return invalid
    mnode = _node_of(parent) if parent valid else _root
    if not (0 <= row < len(mnode.children) and 0 <= column < len(_columns)): return invalid
    return createIndex(row, column, mnode.id)

multiData(index, span):
    if not index valid: return
    mnode, column = _node_of(index), index.column()
    for rd in span:
        value = _value(mnode, column, rd.role())
        rd.clearData() if value is None else rd.setData(value)
```

`PAINT_ROLE` for a row: `values = cell(row, spec)`;
`link = values.link if values.link and values.link in values.text else None`;
`CellPaint(_qcolor(values.chip) if values.chip else None, link,
_row_marker(row, node) if spec.id == _NEXT_ACTION else None, values.grey)`.

## DATA

- `multiData` returns `None`; it fills the span in place.
- `data(index, PAINT_ROLE)` → `CellPaint`; every other role as before.

## Tests (write first)

- For a row with a status chip, a link column, an attention marker and a grey
  (stale) cell, and for a label-only group header: for every column and every
  role in `_SERVED_ROLES` plus `KEY_ROLE`, the value `multiData` writes into a
  `QModelRoleData` equals `data(index, role)` (build the span from a list of
  `QModelRoleData(role)` objects, one `multiData` call per role is enough if a
  multi-item span cannot be built from Python).
- `PAINT_ROLE`: chip on the status cell only; link on the issue cell; `link`
  `None` when the link text is not in the cell text; marker on `next_action`
  only; `plain` true exactly where `ForegroundRole` is `GREY`.
- `index()`: invalid for a negative row, `row == rowCount(parent)`, a column
  out of range and a parent with column ≠ 0; valid at depth 2. The existing
  `qtmodeltester` checks keep passing.
- `flags()` (in `tests/hub/ui/test_tree_model.py`): `ItemIsEnabled |
  ItemIsSelectable` for a valid index (a row cell and a label-only header
  cell), `NoItemFlags` for `QModelIndex()`; and `"flags" not in
  vars(HubTreeModel)` (no Python override).
