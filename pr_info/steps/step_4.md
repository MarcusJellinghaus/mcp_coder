# Step 4 — Groups sort by their header row and children

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` exactly.
> Step 2 is done (Status sorts by `flow`). TDD: tests first, then code.
> Run the checks listed below; all must pass. Produce one commit. Before finishing,
> run the full unit suite once (CLAUDE.md).

## WHERE

- `src/mcp_coder/hub/ui/tree_model.py` — `HubTreeModel._sorted`, inner `group_key`
- `tests/hub/ui/test_tree_model.py`
- `docs/hub/requirements.md` — R-14; `docs/hub/open-decisions.md` — D-12

## Tests first (`tests/hub/ui/test_tree_model.py`, marker `hub_ui_integration`)

Update the expectations that change under the new rule:
- `test_scripted_sequence_is_incremental_and_valid`, the descending Title sort (line ~153):
  `[("Issue 1", ["Issue 8"]), ("Issue 6", ["Issue 7", "Issue 2"]), ("Issue 4", [])]`
  (group 1 sorts at "Issue 8", group 6 at "Issue 7").
- `test_default_order_sort_and_sort_cleared`, the descending Title sort (line ~235):
  `[("beta", ["z", "y", "x"]), ("gamma", []), ("alpha", [])]` (beta sorts at "z").
  Ascending expectations are unchanged.

New test `test_group_sorts_by_its_most_advanced_member`:
- `STATUS_COL = [c.id for c in ORDERED_COLUMNS].index("status")`;
  `catalogue = load_label_catalogue()`; statuses via `catalogue.status(name)`.
- Epic header `_row(1, "epic", status=<01>)` with children `_row(2, "child a", status=<10>)`,
  `_row(3, "child b", status=<04>)`; loose rows `_row(4, "at 08", status=<08>)`,
  `_row(5, "at 99", status=<99>)`.
- Descending on `STATUS_COL`: `[("at 99", []), ("epic", ["child a", "child b"]), ("at 08", [])]`.
- Ascending: `[("epic", ["child b", "child a"]), ("at 08", []), ("at 99", [])]`.

Existing `test_favourites_group_stays_first_under_any_sort` and
`test_label_only_group_sorts_by_its_first_child` must pass unchanged.

## WHAT

Only the inner `group_key` of `_sorted` changes; signature and `pinned` / `keyed` /
`keyless` handling stay.

```python
def group_key(group: _Group) -> Any:
    """Return the extreme sort key over the header row and the children."""
```

## ALGORITHM

```
rows = list(group.children)
if group.node.row is not None: rows.append(group.node.row)
keys = [row_key(row) for row in rows]
return max(keys) if desc else min(keys)
```

(`keyed` groups always have a header row or a child, so `keys` is never empty.)

## DATA

Group key: same type as the column's row sort key. Ties between groups keep snapshot
order (`sorted` is stable).

## Docs

- R-14: "A sort keeps the groups: children sort inside their group; a group sorts by the
  extreme value in the sort direction over its header row and children (descending: the
  highest). Favourites stay on top."
- D-12: replace "A clicked column header overrides within groups." with "A clicked column
  header sorts children within groups and groups by their members' extreme value in the
  sort direction (header row included)."

## Checks

- `run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_tree_model.py", "tests/hub/ui/test_tree_model_apply.py", "tests/hub/ui/test_tree_model_roles.py"])`.
- Full unit suite once: `run_pytest_check` with the unit filter, no paths.
- `run_mypy_check`, `run_ruff_check`; `run_format_code`; `git_commit(paths=[...])`.

Commit message: `feat(hub): groups sort by their header row and children`
