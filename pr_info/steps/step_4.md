# Step 4 — Favourites lift in the publish pipeline

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`).
Implement step 4 only: write the tests first, then the code, then run the checks
listed in the summary (incl. `run_lint_imports_check`) until all pass. This step
is exactly one commit.

## WHERE
- `src/mcp_coder/hub/core/groups.py`
- `src/mcp_coder/hub/core/publish.py`
- Tests: `tests/hub/core/test_groups.py`, `tests/hub/core/test_publish.py`

## WHAT
`groups.py`:
```python
FAVOURITES_KEY: GroupKey = ("", 0)
"""Sentinel key of the label-only Favourites group; no issue has number 0."""
FAVOURITES_LABEL = "Favourites"

def lift_favourites(
    nodes: Sequence[GroupNode], rows: Sequence[RowView]
) -> list[GroupNode]: ...
```
`publish.build_snapshot`: replace
`groups=tuple(registries.grouper.group(rows, links, issues))` with
`groups=tuple(lift_favourites(registries.grouper.group(rows, links, issues), rows))`.
Update the module docstring stage list ("→ grouper → favourites lift → footer").

## HOW
Works after any grouper (FlatGrouper on `main`, F5's later). Move, not copy.
Children of the Favourites group keep `rows` order (priority).

## ALGORITHM
```
fav = [row for row in rows if is_favourite(row)]
if not fav: return list(nodes)
keys = {row.key for row in fav}; out = []
for node in nodes:
    if not ((node.row and node.row.key in keys) or any(c.key in keys for c in node.children)):
        out.append(node); continue                      # untouched
    row = None if node.row and node.row.key in keys else node.row
    children = [c for c in node.children if c.key not in keys]
    if row is not None or children:                     # label-only header keeps node.label
        out.append(dataclasses.replace(node, row=row, children=children))
return [GroupNode(FAVOURITES_KEY, FAVOURITES_LABEL, None, fav, None), *out]
```

## DATA
`snapshot.groups[0].key == FAVOURITES_KEY` when at least one favourite passed the
filters; otherwise no node with that key.

## Tests (write first)
`test_groups.py` (hand-built nodes; use `make_row(selected_by=("favourites",))`):
- no favourite → nodes returned unchanged (same objects, same order).
- FlatGrouper output with one favourite → its node is dropped, Favourites group
  first with that row as its only child.
- group whose header row is a favourite and that has a non-favourite child →
  label-only header (`row is None`, same `key` and `label`), child kept.
- group whose header and all children are favourites → node dropped.
- favourite child moved out of a group; the group keeps header + other children.
- Favourites children follow `rows` order.
- a pre-existing node without row and children (not touched) is kept.

`test_publish.py`: `build_snapshot` loads the bundled `labels.json` through
`load_label_catalogue()`, so pass no catalogue: rely on the bundled `favourite`
entry added in step 1. A publish with an open issue labelled `favourite`
(`ROW_SELECTORS` incl. the favourites selector) →
`snapshot.groups[0].key == FAVOURITES_KEY`; with Show unassigned off the
favourite still appears; without favourites no such group.
