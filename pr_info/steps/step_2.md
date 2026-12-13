# Step 2 — Recursive `GroupNode`, recursive grouping walks (grouping still flat)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`)
of issue #1818. Make `GroupNode.children` a `list[GroupNode]` and make the walks over
the tree recursive. The work-group grouper still produces one level (members as
leaves); nesting comes in step 4, the any-depth tree model in step 3. One commit.

## WHERE

- `src/mcp_coder/hub/core/model.py` — `GroupNode`
- `src/mcp_coder/hub/core/groups.py`
- `src/mcp_coder/hub/core/publish.py` — `reuse_previous`
- `src/mcp_coder/hub/ui/tree_model.py` — stopgap only
- Tests: `tests/hub/builders.py` and every `GroupNode(...)` construction site and
  `node.children` read under `tests/hub` (≈50 sites, 12+ files; see summary)

## WHAT

`model.py`
```python
@dataclass(frozen=True)
class GroupNode:
    """One node of the row tree; ``key`` is stable across snapshots."""
    key: GroupKey
    label: str
    row: RowView | None
    children: list[GroupNode]
    summary: str | None
    attention: Attention = Attention.NONE   # worst level of the non-context descendant rows
    attention_lines: tuple[str, ...] = ()   # one line per descendant row needing attention, tree order
```

`groups.py`
```python
def leaf(row: RowView) -> GroupNode:          # GroupNode(row.key, row.title, row, [], None)
def iter_rows(node: GroupNode) -> Iterator[RowView]:  # descendant rows, pre-order, node.row excluded
```
- `FlatGrouper`, `WorkGroupGrouper` (children = `[leaf(r) ...]`), `append_pr_group`,
  `lift_favourites`, `lift_label_groups` build leaves; `lift_label_groups` collects the
  moved keys from `child.row.key`.
- `_remove_rows(nodes, keys)` recursive (Decision 11).
- `with_header_attention(nodes)` recursive over every node with children (Decision 9).
- `header_text(node)`: `— n` counts `iter_rows(node)` (context rows included, Decision 18).
- Module docstring: "turns the filtered rows into a tree of ``GroupNode``s".

`publish.py`
```python
def reuse_previous(prev: HubSnapshot, new: HubSnapshot) -> HubSnapshot:
    # inner helper: _reuse(node) = replace(node, row=pick(row), children=[_reuse(c) ...])
```

`tree_model.py` stopgap: wherever the model reads `node.children` as rows, read
`[c.row for c in node.children if c.row is not None]` (one private helper `_child_rows`).

## ALGORITHM

```
_remove_rows(nodes, keys):
  for node in nodes:
    children = _remove_rows(node.children, keys)
    row = None if node.row and node.row.key in keys else node.row
    if row is node.row and children unchanged (same objects): keep node as is
    elif row or children: append replace(node, row=row, children=children)   # else dropped

with_header_attention(nodes):
  for node: children = with_header_attention(node.children)
    if no children: keep node
    rows = iter_rows over the new children
    level = max(r.attention for r in rows if not r.context, default NONE)
    lines = tuple(_attention_line(r) for r in rows if needs_attention(r))
```

## Tests (first)

New `tests/hub/core/test_groups_nesting.py` (hand-built nested trees; keeps
`tests/hub/core/test_groups.py` under the 750-line limit — only adapt the existing
tests there):
- `iter_rows` yields descendant rows pre-order, not the node's own row.
- `_remove_rows` / `lift_favourites`: removing an inner parent row leaves a label-only
  node with its subtree; removing the only row of a subtree drops the emptied nodes
  up the chain; untouched nodes are the same objects; the lifted row sits flat in
  Pinned & starred.
- `with_header_attention`: inner nodes get attention / lines from all descendant rows,
  context rows count for neither.
- `header_text` counts descendant rows.

`tests/hub/core/test_publish_reuse.py`: equal nested trees → `prev.groups` reused;
an equal row at depth 2 is swapped for `prev`'s object.

Adapt the existing tests to leaves (`leaf(row)` in `tests/hub/builders.py` usage or
import from `groups`). All existing behaviour stays.

Verification: the unit filter excludes `hub_ui_integration`, so also run every
`tests/hub/ui/*` file this step changes (e.g. `test_tree_model*.py`,
`test_attention_marker.py`, `test_favourites.py`, `test_main_window.py`,
`test_pr_rows_ui.py`, `test_window_actions.py`, `test_scale.py` if touched) with
`markers=["hub_ui_integration"]` and the file paths in `extra_args`.

## DATA

`GroupNode.children: list[GroupNode]`; `iter_rows` → `Iterator[RowView]`;
`leaf` → `GroupNode`.
