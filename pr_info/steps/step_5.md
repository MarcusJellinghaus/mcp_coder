# Step 5 — Tree sort keeps the Favourites group first

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`).
Implement step 5 only: write the tests first, then the code, then run the checks
listed in the summary (incl. the `hub_ui_integration` tests) until all pass. This
step is exactly one commit.

## WHERE
- `src/mcp_coder/hub/ui/tree_model.py`
- Tests: `tests/hub/ui/test_tree_model.py`

## WHAT
`HubTreeModel._sorted(groups, column, order)` — the group with key
`FAVOURITES_KEY` (import from `..core.groups`) is placed first, before the
sorted keyed groups and the keyless groups. Its children are sorted like any
other group's. Without a sort the snapshot order applies, where the lift already
put it first.

## ALGORITHM
```
(children sorted per group as today)
pinned = [g for g in groups if g.key == FAVOURITES_KEY]
rest = [g for g in groups if g.key != FAVOURITES_KEY]
keyed / keyless split over rest as today
return pinned + sorted(keyed, key=group_key, reverse=desc) + keyless
```

## DATA
Top-level row 0 is the Favourites group under any column and either order.

## Tests (write first)
`test_tree_model.py` (`hub_ui_integration`): snapshot with
`groups = (GroupNode(FAVOURITES_KEY, "Favourites", None, [fav_a, fav_b], None), node_x, node_y)`:
- `model.sort(col, Ascending)` and `Descending` for the title column → row 0 is
  the Favourites group (`KEY_ROLE == FAVOURITES_KEY`); its children are sorted.
- `model.sort(-1)` → snapshot order, Favourites first.
- `index_of(fav_a.key)` is a child of the Favourites group.
