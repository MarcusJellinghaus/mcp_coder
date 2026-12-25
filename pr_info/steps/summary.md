# Summary: merged issues kept in the view stay in their work group (#1840)

## Problem

Closed issue rows (kept merged rows from the `kept_merged` selector, and closed
issues listed for a VS Code session) leave their epic's group and become
standalone top-level nodes. Work groups are built from open cached issues only,
so a closed issue has no entry in `LinkIndex.components` and `WorkGroupGrouper`
falls back to the row's own key.

## Behaviour (from the issue)

Every closed cached issue gets a group by the first rule that matches:

1. **Parent open and cached** → the parent's work group.
2. **Parent closed and cached** → the group the parent itself resolves to.
3. **Direct blocked-by link to an open cached issue**, either direction → that
   issue's group; on several matches the smallest `IssueKey` wins.
4. **Otherwise** → its own key (standalone).

- "Parent" = the issue's own `parent` field only.
- A closed issue that is itself the `parent` of a cached issue (closed epic)
  skips rule 3 → rule 4 (own key).
- Closed issues on a parent loop skip rules 1 and 2; each of them is a parent,
  so they end at rule 4 (own key).
- Uncached parent → rules 1 and 2 don't apply; continue with rule 3.

## Architectural / design changes

- **New `LinkIndex` field `closed_groups: Mapping[IssueKey, GroupKey]`**
  (`hub/core/model.py`): one entry per closed cached issue, its own key
  included when rule 4 applies. All existing fields keep their content:
  closed issues stay out of `components` (the dependency chart,
  `build_work_order`, the `groups` selector and the diagnostics read it as
  "open members"), and headers, progress, work order and next-to-pick are not
  touched.
- **The map is built in `hub/core/links.py`** (`build_work_groups`), because
  blocked-by and parent refs need the registry's spelling (`ref_key`) and the
  grouper has no registry. Building it takes three small pieces:
  - `_parent_key(issue, registry)`: the issue's `parent` in canonical
    spelling. `_children` uses it too, so parent spelling is read in one place.
  - `_closed_links(...)`: per closed cached issue, the smallest open cached
    issue directly linked by blocked-by, from both directions (the closed
    issue's own `blocked_by`, and the `blocked_by` of open issues naming it).
  - `_loop_members(...)`: one linear pass that finds the cached issues on a
    `parent` loop, open or closed, so a loop that closes through an open
    issue is found too.
  - `_closed_groups(...)`: a closed loop member skips rules 1 and 2 (and,
    being a parent, rule 3) and keeps its own key. Any other closed issue
    walks up its chain of closed parents. The walk stops at a closed loop
    member (its own key), at an open parent (rule 1), or at a missing or
    uncached parent (rules 3/4 for the issue reached). Each walk visits only
    the issue's ancestors (no scan over all issues per closed issue), and the
    result does not depend on issue order.
- **Grouper** (`hub/core/groups.py`, `WorkGroupGrouper.group`): a row's group
  is `components`, then `closed_groups`, then its own key. Closed **rows** are
  added to their group's members; closed issues that are not rows are not.
  Nesting needs no new logic: `LinkIndex.epics` already lists closed children
  of open epics, so `nest_group` puts a closed row under its open parent. A
  closed epic is not in `is_parent`, so its rows sit at the top level of its
  group, under a label-only `#N <title>` node (no progress summary) when the
  epic is not a row.
- **Collapsed state** (`hub/ui/expansion.py`, `prune_collapsed`): a collapse
  key is kept while a node with children in `snapshot.groups` carries it, before
  the closed-or-missing rule drops it. So a collapsed closed-epic group stays
  collapsed across sorts and structural refreshes (R-10).
- Display, attention, ranking, work order, epic progress, header choice, the
  `groups` scope selector and the chart are unchanged.

## Files

Modified:

- `src/mcp_coder/hub/core/model.py`: `LinkIndex.closed_groups` + docstring
- `src/mcp_coder/hub/core/links.py`: `_parent_key`, `_closed_links`,
  `_loop_members`, `_closed_groups`; `_children` uses `_parent_key`; `build_work_groups` fills
  `closed_groups` + docstring
- `src/mcp_coder/hub/core/groups.py`: `WorkGroupGrouper.group` + docstring
- `src/mcp_coder/hub/ui/expansion.py`: `prune_collapsed` + module/func docstring
- `tests/hub/core/test_model.py`: `LinkIndex` field count 10 → 11
- `tests/hub/core/test_links.py`: `test_builder_replaces_stale_fields` also
  covers `closed_groups`
- `tests/hub/core/test_groups_nesting.py`: grouper tests for closed rows
- `tests/hub/ui/test_expansion.py`: prune and window tests for a closed-epic
  group
- `docs/hub/data-model.md`, `docs/hub/data-inventory/work-groups.md`,
  `docs/hub/requirements.md`, `docs/hub/architecture.md`

Created:

- `tests/hub/core/test_links_closed.py`: unit tests for the closed-issue map
  (`test_links.py` is already 453 lines)

## Steps

1. `closed_groups` map in `LinkIndex` / `links.py` (tests first).
2. Grouper places closed rows by `closed_groups` (tests first).
3. `prune_collapsed` keeps keys of nodes still in the tree (tests first).
4. Docs.
