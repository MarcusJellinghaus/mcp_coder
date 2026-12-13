# Step 4 — `WorkGroupGrouper` nests by sub-issue, siblings startable first

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`)
of issue #1818. Make `WorkGroupGrouper` build a nested tree per work group from
`nesting.nest_group` parents, with label-only nodes for parents that are not rows,
and order every level startable first. One commit.

## WHERE

- `src/mcp_coder/hub/core/groups.py` (`WorkGroupGrouper`, class docstring)
- `tests/hub/core/test_groups_nesting.py` (created in step 2; new grouper tests go
  here so `tests/hub/core/test_groups.py` stays under the 750-line limit)
- `tests/hub/core/test_groups.py`: adapt only existing tests that pin the flat shape
- `tests/hub/core/test_publish.py` (or the closest existing publish test file): one
  end-to-end nesting test
- `tests/hub/ui/test_work_groups.py`: adapt if it asserts the flat shape

## WHAT

```python
class WorkGroupGrouper:
    def group(self, rows, links, issues) -> list[GroupNode]

def _rank(node: GroupNode, links: LinkIndex, prio: Mapping[IssueKey, int]) -> tuple[float, int]
    # (best work_order position, best priority index) over node.row and iter_rows(node)
```
Imports: `from .nesting import nest_group`.

## ALGORITHM

```
members_of = invert links.components; prio = {row.key: i for i, row in enumerate(rows)}
bucket rows by components.get(key, key)                    # insertion order = best row first
per group: members = members_of.get(gk, [gk]); parent = {m.key: m.parent for m in nest_group(members, links, issues)}
  build(key): kids = [built children with rows below]; row = rows_by_key.get(key)
              None if no row and no kids; leaf(row) if no kids
              else GroupNode(key, _label(key, issues), row, sorted(kids, key=_rank), _summary(links, key))
  roots = built members with parent None; header = links.headers.get(gk, gk)
  head = root with key == header → replace(head, key=gk, label=_label(header), summary=_summary(links, header),
                                         children=sorted(head.children + other roots, key=_rank))
  else → GroupNode(gk, _label(header, issues), None, sorted(roots, key=_rank), _summary(links, header))
```
`_rank`: positions from `links.work_order` of shown rows only (Decision 14);
`math.inf` without any; ties and position-less nodes by the best `prio` index
(Decision 13). A lone row (alone in its group or outside the graph) stays a leaf.

## Tests (first) — `tests/hub/core/test_groups_nesting.py`

- epic → sub-epic → tasks gives three levels; the sub-epic's tasks sit under it.
- a member linked only by blocked-by sits at the group's top level, under the header row.
- order: unblocked (lower position) first; a blocker before what it blocks; a parent
  ranks by its best shown descendant; nodes without a position follow by priority.
- a parent that is not a row (filtered out) with child rows → label-only node
  `#N <title>` with `summary` `(d/t)` at its place; a non-row member without rows
  below → no node.
- parent in an unshown repo (absent from `LinkIndex.epics`) → its children at the
  group's top level.
- header not a row → label-only group node with the roots as children.
- a child under two parents follows `nest_group` (parent field wins).
- Pinned & starred lift and label lift of an inner parent row: label-only node keeps
  its subtree; the lifted row is flat in its pinned group.
- `with_header_attention` after the grouper: inner label-only node gets attention.

Publish test: `build_snapshot` with an epic / sub-epic / task set yields the nested
`snapshot.groups`. `tests/hub/ui/test_scale.py` bounds must still hold (marker
`hub_ui_integration`, local Qt only).

## DATA

`list[GroupNode]`, one top-level node per work group with rows, keyed by `GroupKey`;
inner nodes keyed by issue key; leaves from `leaf(row)`.
