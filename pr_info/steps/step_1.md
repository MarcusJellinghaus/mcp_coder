# Step 1 — Model: persistence key of every parent node

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`:
add `HubTreeModel.expansion_key` and `HubTreeModel.parent_nodes`, tests first.
One commit; nothing else changes in this step.

## WHERE
- `src/mcp_coder/hub/ui/tree_model.py` (class `HubTreeModel`, "lookup" section)
- `tests/hub/ui/test_tree_model_expansion.py` (new; marker `hub_ui_integration`,
  `pytest.importorskip("pytestqt")` / `("PySide6.QtWidgets")` like
  `test_tree_model_depth.py`, whose `_row` / `_leaf` / `_parent` / `_label` /
  `_snap` helper style it copies)

## WHAT
```python
def expansion_key(self, index: QModelIndex | QPersistentModelIndex) -> GroupKey | None:
    """Return the key under which the node's collapse is remembered; ``None`` without children."""

def parent_nodes(self) -> Iterator[tuple[GroupKey, QModelIndex]]:
    """Yield ``(expansion key, column-0 index)`` of every node with children, any depth."""

def _expansion_key(self, mnode: _Node) -> GroupKey | None: ...  # shared by both
```

## ALGORITHM
```
_expansion_key(mnode):
    if not mnode.children: return None
    if mnode.parent is self._root and self._snapshot is not None:
        header = self._snapshot.links.headers.get(mnode.key)
        if header is not None: return header
    return mnode.key
parent_nodes: stack = root.children; pop; key = _expansion_key; if key: yield key, _index_of_node(mnode); push children
expansion_key(index): None if not index.isValid() else _expansion_key(self._node_of(index))
```

## DATA
- `GroupKey` = `tuple[str, int]`; sentinels (`FAVOURITES_KEY`, `PR_GROUP_KEY`,
  `("label:<name>", 0)`) are not in `headers` and fall back to themselves.
- Docstring of `expansion_key` states Decision 1 briefly: the top-level header
  is stable while the group key (sole epic, else smallest member) shifts.

## Tests (write first)
- Leaf → `expansion_key` is `None`; invalid index → `None`.
- Top-level row-headed group whose group key differs from its header
  (`links=LinkIndex(headers={group_key: header_key})`) → header key.
- Top-level group with `headers[key] is None` or absent → node key.
- Inner row node with children → its node key; inner label-only node with
  children → its node key (not visible via `index_of`).
- Sentinel groups (Pinned & starred, `("label:bug", 0)`, PR group) → own key.
- `parent_nodes()` yields exactly the nodes with children (any depth), each
  index valid, column 0, and `expansion_key(index) == key`.
