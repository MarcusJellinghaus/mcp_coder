# Step 3 — `HubTreeModel` for any depth

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`)
of issue #1818. Rewrite the node bookkeeping of `HubTreeModel` so it serves a
`GroupNode` tree of any depth: incremental insert / remove per level, persistent
indexes at every depth, per-level sort, "!" / tint / bold / band at every depth.
Remove the step-2 stopgap. The grouper is still flat; test with hand-built trees.
One commit.

## WHERE

- `src/mcp_coder/hub/ui/tree_model.py` (module docstring: "Tree model over
  ``HubSnapshot.groups``, any depth")
- New `tests/hub/ui/test_tree_model_depth.py`
- Existing `tests/hub/ui/test_tree_model*.py`, `test_attention_marker.py`,
  `test_favourites.py` keep passing (adapt only where they touch internals)

If `tree_model.py` ends above the project's file-size limit, move `_Node` and the pure
helpers (`_runs`, `_node_changed`, location helpers) to `src/mcp_coder/hub/ui/tree_nodes.py`.

## WHAT

```python
class _Node:
    """One model node, stable per (parent, key) across snapshots; the root has node=None."""
    __slots__ = ("children", "id", "key", "node", "parent", "pos")
    # children: list[_Node] display order; pos: dict[GroupKey, int]; id: next(_ids)

_Location = tuple[tuple[GroupKey, ...], int]   # key path from the top level, column

class HubTreeModel(QAbstractItemModel):
    _root: _Node
    _by_id: dict[int, _Node]          # every node, for internalId -> parent lookup
    _row_at: dict[IssueKey, _Node]    # row key -> node, any depth (rebuilt after apply/sort)

    def apply_snapshot(self, snapshot: HubSnapshot) -> None
    def _sync(self, mnode: _Node, new: Sequence[GroupNode], changed: list[_Node]) -> bool
    def _targets(self, mnode, targets: dict[_Node, list[_Node]]) -> Any | None
        # one recursive pass: fills targets[n] (snapshot or sorted order) for every node
        # with children, returns the node's extreme sort value; never touches n.children
    def _reorder(self, force: bool) -> None
    def _node_of(self, index) -> _Node                       # _by_id[internalId].children[row]
    def _index_of_node(self, mnode: _Node, column: int = 0) -> QModelIndex
    def _location(self, index) -> _Location
    def _index_at(self, location: _Location) -> QModelIndex
    def row_view(self, index) -> RowView | None               # node.row
    def index_of(self, key: IssueKey) -> QModelIndex          # _row_at first, else top-level key
```
Removed: `_Group`, `_remove_groups`, `_insert_groups`, `_sync_children`,
`_store_values` (+ `resorts`), `_snapshot_order`, `_parent_of`, `_header_of`,
`_group_of`, `_is_header`, the step-2 `_child_rows`.

Qt overrides: `index(row, col, parent)` → `createIndex(row, col, parent_node.id)`
(parent_node = root when `parent` is invalid); `parent(child)` → invalid when the
child's parent node is the root, else `_index_of_node(parent_node)`; `rowCount` →
`len(node.children)` for column 0.

`data()`: `mnode = _node_of(index)`, `node = mnode.node`, `row = node.row`,
`top = mnode.parent is self._root`.
- bold: `bool(node.children) or row is None` (Decisions 16 / 19)
- band: label-only (any depth, `_label_data`) or `top and bool(node.children)` for rows
- `MARKER_ROLE`: `_row_marker(row, node)` at every depth; label-only → `_label_marker`
- header rows take their tint from `row.attention`, label-only nodes from `node.attention`

## ALGORITHM

```
_sync(mnode, new, changed):              # new = snapshot children of mnode
  drop children whose key is not in new (runs, beginRemoveRows on mnode's index; unregister subtree ids)
    -> refresh mnode.pos right after each removal run (as _rebuild_pos() does today)
  append new keys as fresh _Node subtrees (beginInsertRows at the end), register ids
    -> refresh mnode.pos right after the append
  for kept child: if child.node is not new_child and fields differ (_node_changed or row identity): changed.append
                  child.node = new_child; structural |= _sync(child, new_child.children, changed)
  return structural

apply_snapshot: same groups object → return; structural = _sync(root, snapshot.groups, changed)
  _reorder(force=structural); rebuild _row_at; emit dataChanged per changed node (column 0..last)

_reorder(force): targets = {}; _targets(root, targets)       # read-only, children unchanged
  if not force and every targets[n] == n.children: return
  layoutAboutToBeChanged
  old = persistentIndexList(); locs = [_location(i) for i in old]   # captured BEFORE any assignment
  assign children / pos from targets; changePersistentIndexList(old, [_index_at(l) ...]); layoutChanged

_targets(mnode, targets):
  extremes = {c: _targets(c, targets) for c in mnode.children}      # recurse first
  no sort → order = mnode.node.children order (root: snapshot.groups order)
  sort    → keyed = sorted(c with extreme, by extreme, desc); keyless after
            top level only: pinned (snapshot order) + keyed + keyless + PR group
  if mnode has children: targets[mnode] = order                     # new list, mnode.children untouched
  return extreme over own row's sort key and extremes (None without a sort)
```
`pos` is refreshed at a level before `_sync` recurses into that level's kept
children: `_index_of_node` resolves a node's row through its parent's `pos`, so
`beginRemoveRows` / `beginInsertRows` at depth ≥ 2 get the correct parent index even
when a higher level changed in the same snapshot.
`sort()` stores the sort and calls `_reorder(force=True)`. `_location` resolves
`index.row()` through the current `children`, so `children` / `pos` must not change
between `persistentIndexList()` and the location capture.

## Tests (first) — `tests/hub/ui/test_tree_model_depth.py`

Like the other hub/ui test files, the new file declares
`pytestmark = pytest.mark.hub_ui_integration` and guards with
`pytest.importorskip("pytestqt")` and `pytest.importorskip("PySide6.QtWidgets")`.

Hand-built snapshots (`make_snapshot(..., groups=...)` with nested `GroupNode`s):
- three levels: `rowCount` / `index` / `parent` round-trip at depth 2 and 3; `row_view`.
- apply: insert and remove a row at depth 2 (rowsInserted / rowsRemoved with the
  right parent); unchanged snapshot emits no signals; a changed row at depth 3 emits
  only `dataChanged` for that row.
- mixed levels: one snapshot removes a higher-level sibling (before the parent in
  display order) and also removes or inserts rows at a deeper level under a later
  sibling; persistent indexes at depth ≥ 2 still point at the same keys and
  `QTreeView.isExpanded` of the deeper parent stays True.
- reorder at depth: a persistent index at depth 3 still points at the same key after
  a snapshot reorders its level and after `sort()`.
- row ↔ label-only switch of an inner parent keeps the node: `QTreeView.isExpanded`
  of its index stays True across the snapshot.
- sort: children sort inside their parent; a parent sorts by the extreme over its
  subtree; top-level rules unchanged (pinned first, PR group last).
- key repeats: group key equals a depth-2 member's key → `index_of` returns the row.
- styling: inner parent row bold without band; inner label-only node bold with band,
  `header_text` display and tint; "!" (`MARKER_ROLE`) on an inner parent row includes
  its node's attention lines.

`tests/hub/ui/test_scale.py` (marker `hub_ui_integration`, local Qt only): its bounds
must hold; the issue requires it.

Verification: the unit filter excludes `hub_ui_integration`, so run every hub/ui test
file this step changes or adds (`test_tree_model_depth.py`, `test_tree_model*.py`,
`test_attention_marker.py`, `test_favourites.py`, `test_scale.py`) with
`markers=["hub_ui_integration"]` and the file paths in `extra_args`.

## DATA

Indexes: `internalId()` = id of the parent `_Node`. `_Location` = `(key path, column)`.
`index_of` → column-0 `QModelIndex`, invalid for an unknown key.
