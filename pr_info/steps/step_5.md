# Step 5 — Tree model: structure, incremental updates, sort, display text

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Create `src/mcp_coder/hub/ui/tree_model.py`
- Create `tests/hub/ui/test_tree_model.py`
- Modify `vulture_whitelist.py` (Qt overrides: `index`, `parent`, `rowCount`,
  `columnCount`, `data`, `headerData`, `flags`, `sort`)

## WHAT

```python
KEY_ROLE: int = Qt.ItemDataRole.UserRole + 1          # IssueKey | GroupKey of the node

class _Group:                                         # stable per GroupKey across snapshots
    key: GroupKey; node: GroupNode; children: list[RowView]

class HubTreeModel(QAbstractItemModel):
    def __init__(self, columns: Sequence[ColumnSpec], parent: QObject | None = None) -> None
    @property
    def snapshot(self) -> HubSnapshot | None
    def apply_snapshot(self, snapshot: HubSnapshot) -> None
    def row_view(self, index: QModelIndex) -> RowView | None
    def index_of(self, key: IssueKey) -> QModelIndex           # used by select_issue
    # Qt overrides
    def index(self, row, column, parent=QModelIndex()) -> QModelIndex
    def parent(self, index) -> QModelIndex
    def rowCount(self, parent=QModelIndex()) -> int
    def columnCount(self, parent=QModelIndex()) -> int
    def data(self, index, role=Qt.ItemDataRole.DisplayRole) -> Any
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole) -> Any
    def flags(self, index) -> Qt.ItemFlag
    def sort(self, column: int, order=Qt.SortOrder.AscendingOrder) -> None
```

## HOW

- `columns` = the window passes `sorted(engine.columns, key=lambda c: c.order)`.
- Top-level index: `createIndex(row, col)` (no pointer). Child index:
  `createIndex(row, col, group)` with the parent's `_Group` object as internal pointer;
  `parent()` maps that pointer to its current position via `self._pos[group.key]`.
  The model keeps every `_Group` referenced in `self._groups` (list, display order) and
  `self._by_key` (dict), so pointers stay valid.
- `KEY_ROLE` returns the node's key (row key, or the group key of a label-only header).
- Display text (`DisplayRole`):
  - row node / child: `spec.text(row)`; on the `title` column a group's `summary` is
    appended (`f"{text} {summary}"`) when set.
  - label-only group (`row is None`): `title` column = `label` (+ ` summary`), other
    columns empty.
- Default order = snapshot order (`self._sort is None`). `sort(column, order)`: column
  `-1` clears the sort; otherwise children sort by `spec.sort_key(row)` within each
  group; top-level nodes sort by their row, a label-only node by its first child's key
  (after sorting children); stable `sorted(..., reverse=desc)`.
- One helper `_reorder()` re-establishes the order (snapshot order or the active sort)
  for both `sort()` and `apply_snapshot()`:
  `layoutAboutToBeChanged` → remember `persistentIndexList()` as `(group key, child key
  | None, column)` → rebuild order and `_pos` → `changePersistentIndexList(old, new)` →
  `layoutChanged`.
- Never call `beginResetModel` / `endResetModel` in `apply_snapshot`.

## ALGORITHM

```
apply_snapshot(snap):
    new = {g.key: g for g in snap.groups}
    for gone in reversed(positions of groups not in new): beginRemoveRows(root, p, p); drop; endRemoveRows
    for each kept group: remove gone children (beginRemoveRows(parent_index, ...)), append new children (beginInsertRows)
    append new groups at the end (beginInsertRows(root, n, n + k - 1))
    store nodes / rows of this snapshot; self._snapshot_order = [g.key for g in snap.groups]; _reorder()
    for every kept group / child whose GroupNode fields or RowView changed (!=): dataChanged(first col, last col)
```

## DATA

- `self._groups: list[_Group]`, `self._by_key: dict[GroupKey, _Group]`,
  `self._pos: dict[GroupKey, int]`, `self._sort: tuple[int, Qt.SortOrder] | None`,
  `self._snapshot: HubSnapshot | None`.
- Children are found by `row.key` within a group (`list.index` over a key list is fine;
  a dict per group if the scale test in step 8 needs it).

## Tests (write first, `hub_ui_integration`)

Use `make_row` / `make_snapshot` from `tests.hub.conftest`, `GroupNode` from
`hub.core.model`, and pytest-qt's `qtmodeltester` fixture (`qtmodeltester.check(model)`)
after each applied snapshot of a scripted sequence:
- rows added, rows removed, a row regrouped (moves from group A's children to group B),
  rows dimmed (field change only → no structural signal), a sort, a sort cleared.
- No model reset: connect `modelAboutToBeReset` to a counter → stays 0 over the sequence.
- A persistent index on a kept row still points to that row after an unrelated row is
  removed and after a sort.
- Label-only group (`row=None`, `label="Epic"`, `summary="(3/10)"`, two children): the
  title cell of the header reads `"Epic (3/10)"`, other cells empty, `rowCount(header)==2`.
- Default order = snapshot order; `sort(title_col, Descending)` reverses titles within
  each level; `sort(-1)` restores snapshot order.
