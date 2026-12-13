# #1818 — Hub tree by sub-issues: nest epics, sub-epics and tasks to any depth

## Goal

Inside a work group, every issue sits under its sub-issue parent, to any depth.
Group membership stays as is (sub-issue **and** blocked-by edges). Blocked-by never
nests. Siblings are ordered "startable first" (work-order position). The `↳`
relation prefix and all relations plumbing go away.

## Architectural / design changes

| Area | Before | After |
|------|--------|-------|
| `GroupNode` (`hub/core/model.py`) | `children: list[RowView]`, one level | `children: list[GroupNode]`, recursive. A leaf is a node with a row and no children (`groups.leaf(row)`). |
| Grouping walks (`hub/core/groups.py`) | `_remove_rows`, `with_header_attention`, `header_text` look at one level | One recursive walk each. A lifted parent row leaves a label-only node with its subtree; a node without rows left is dropped. Attention and the header count cover all descendant rows (`groups.iter_rows`). |
| `WorkGroupGrouper` | Header row + every member flat under it | Parents from `nesting.nest_group` (structure only). Non-row parents with rows below become label-only nodes `#N <title>` with `(d/t)`. If the header is at the top of the nested tree, it heads the group and the other top-level members join its children; else a label-only group node. Siblings sort by `(best work-order position, best priority index)` over the subtree's shown rows. |
| Node labels | Header-row group label = row title | Every node with children (or without a row) is labelled `#N <title>` (`_label`), so a lift needs no special case. |
| `reuse_previous` (`hub/core/publish.py`) | Rebuilds top-level `row` / `children` | Recursive rebuild. |
| `HubTreeModel` (`hub/ui/tree_model.py`) | `_Group` per top-level node, internal id 0 = top level, three sync functions, `resorts` tracking | One `_Node` class with a root node. An index's internal id = id of its parent `_Node`. One recursive `_sync` does remove / recurse / insert per level and stores values. Persistent-index location = path of keys from the top + column. Reorder = compute the target order of every level, emit `layoutChanged` only if structure changed or an order differs. Sort = one read-only recursive pass that fills each level's target order and returns each node's extreme value; persistent-index locations are captured before any order is applied. `index_of`: row at any depth, else a top-level key. |
| Styling | `_is_header` top-level only | bold = node has children or is label-only; band = label-only (any depth) or top-level node with children. "!" marker gets the node at every depth. |
| Relations | `RelationsContributor`, `Relation`, `SUB_ISSUE_OF`, `RELATIONS`, `relation_parts`, `RowView.relation_prefix` / `relation_lines`, `_shows_relations` | Deleted. |

Unchanged: group membership (`links.py`), order between groups (best member's
priority), top-level order rules in `_sorted` (pinned groups first, label-only groups
without children next to last, `PR_GROUP_KEY` last), `nest_group` itself, the
dependency chart, expand state held by `QTreeView` (new inner nodes start collapsed,
only pinned groups auto-expand via `hub/ui/favourites.py`).

## Files

Deleted:
- `src/mcp_coder/hub/core/assess/relations.py`
- `tests/hub/core/assess/test_relations.py`

Created:
- `tests/hub/ui/test_tree_model_depth.py`
- `tests/hub/core/test_groups_nesting.py` (nested-tree grouping tests, steps 2 and 4)

Modified (source):
- `src/mcp_coder/hub/core/assess/__init__.py`
- `src/mcp_coder/hub/core/render.py`
- `src/mcp_coder/hub/core/model.py`
- `src/mcp_coder/hub/core/groups.py`
- `src/mcp_coder/hub/core/publish.py`
- `src/mcp_coder/hub/ui/tree_model.py`
- `src/mcp_coder/hub/ui/legend.py` (`TASKS_TEXT`, minimal)
- `src/mcp_coder/hub/core/assess/epic.py` (docstring only, if it mentions the flat summary)

Modified (tests): `tests/hub/builders.py`, `tests/hub/core/test_render.py`,
`tests/hub/core/assess/test_contributors.py`, `tests/hub/core/test_groups.py`,
`tests/hub/core/test_publish_reuse.py`, `tests/hub/core/test_diagnostics.py`,
`tests/hub/core/test_publish*.py`, `tests/hub/core/test_engine_extra_labels.py`,
`tests/hub/core/test_engine_local_favourites.py`, `tests/hub/ui/test_tree_model.py`,
`tests/hub/ui/test_tree_model_apply.py`, `tests/hub/ui/test_tree_model_roles.py`,
`tests/hub/ui/test_attention_marker.py`, `tests/hub/ui/test_favourites.py`,
`tests/hub/ui/test_main_window.py`, `tests/hub/ui/test_pr_rows_ui.py`,
`tests/hub/ui/test_window_actions.py`, `tests/hub/ui/test_scale.py` (only if a helper
reads `children` as rows).

Modified (docs): `docs/hub/requirements.md`, `docs/hub/open-decisions.md`,
`docs/hub/data-model.md`, `docs/hub/data-inventory/work-groups.md`,
`docs/hub/architecture.md`.

## Steps

1. Remove the relations plumbing (`↳`).
2. Recursive `GroupNode`; recursive lifts, header attention and `reuse_previous`; grouping still flat.
3. `HubTreeModel` for any depth.
4. `WorkGroupGrouper` nests by sub-issue and orders siblings startable first.
5. Docs.

Step 2 leaves a small stopgap in `tree_model.py` (reads `child.row` of the one-level
tree) that step 3 replaces.
