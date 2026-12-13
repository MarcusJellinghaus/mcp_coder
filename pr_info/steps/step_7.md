# Step 7 — Pinned label groups in the tree (sort, relations, auto-expand)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`) only.
Steps 1–6 are done (`is_pinned_group` exists in `hub/core/groups.py`). Write the
tests first, then the code. One commit: tests + implementation, checks passing.

## WHERE
- Modify `src/mcp_coder/hub/ui/tree_model.py` (`_sorted`, `_shows_relations`)
- Modify `src/mcp_coder/hub/ui/favourites.py` (expand every pinned group)
- Modify `tests/hub/ui/test_tree_model.py`
- Modify `tests/hub/ui/test_favourites.py`

## WHAT
`tree_model.py`:
```python
def _shows_relations(group: _Group | None, spec: ColumnSpec) -> bool:
    return group is not None and not is_pinned_group(group.key) and spec.id == _TITLE

# in HubTreeModel._sorted
pinned = [g for g in groups if is_pinned_group(g.key)]
last = [g for g in groups if g.key == PR_GROUP_KEY]
rest = [g for g in groups if not is_pinned_group(g.key) and g.key != PR_GROUP_KEY]
```
`_is_header` stays as is (label groups are label-only nodes, already headers).
`groups` reaches `_sorted` in snapshot order, so `pinned` keeps Favourites first,
then the label groups in `view.extra_labels` order.

`favourites.py` — `install` tracks a set instead of one flag:
```python
expanded: set[GroupKey] = set()

def on_layout(*_args: Any) -> None:
    snapshot = window.model.snapshot
    keys = {n.key for n in snapshot.groups if is_pinned_group(n.key)} if snapshot else set()
    expanded.intersection_update(keys)     # in place (no rebinding → no nonlocal); a group that disappeared expands again next time
    for key in keys - expanded:
        index = window.model.index_of(key)
        if index.isValid():
            window.tree.expand(index); expanded.add(key)
```
Update the module docstring: it expands the Favourites group and each "Label: X" group.

## HOW
Import `is_pinned_group` (and `GroupKey` for the type) from `..core.groups` / `..core.model`;
drop the now-unused `FAVOURITES_KEY` imports where no longer used.

## DATA
No new data; only display order and expansion.

## Tests (both files carry the `hub_ui_integration` marker already)
- `test_tree_model.py`: with groups Favourites, "Label: bug", a work group and the PR group, sorting any column ascending and descending keeps Favourites, then the label group, first and the PR group last; Title cells of label-group children show no relations.
- `test_favourites.py`: a label group (key `("label:bug", 0)`) is expanded when it first appears, a user collapse is respected on later snapshots, and it expands again after disappearing and reappearing; Favourites behaviour unchanged.
