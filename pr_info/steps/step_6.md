# Step 6 — Conditional model apply (rule U3)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`). Steps 2–5 are done (rows carry `render`; the engine reuses unchanged rows and groups). Implement only this step with TDD: tests first, then code. Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/ui/tree_model.py`, `src/mcp_coder/hub/ui/favourites.py` (docstring)
- New tests: `tests/hub/ui/test_tree_model_apply.py`

## WHAT

```python
def apply_snapshot(self, snapshot: HubSnapshot) -> None
def _remove_groups(self, nodes) -> bool        # True when something was removed
def _sync_children(self, group, node) -> bool  # True when children were removed or added
def _insert_groups(self, nodes) -> bool
def _store_values(self, nodes) -> tuple[list[tuple[GroupKey, IssueKey | None]], bool]
    # (changed cells, needs_reorder)
```

`favourites.py` docstring: `layoutChanged` is emitted when an applied snapshot changes the tree's structure or order (a new Favourites group is an insertion) and on every sort — no longer "every applied snapshot".

## HOW

- **Skip path:** `prev is not None and snapshot.groups is prev.groups` → set `self._snapshot = snapshot` and return (no signals). `_row_actions` and `assign` keep reading the newest snapshot.
- **Identity only:** a row counts as changed when `new is not old`; no value comparison. A node counts as changed when `group.node is not node and _node_changed(...)` (already compares `summary`).
- **needs_reorder** when any of: rows/groups removed or inserted; group order (`[n.key for n in snapshot.groups]`) differs from `self._snapshot_order`; a node's child key order differs from its previous node's; a node's header row key differs (`(old.row.key if old.row else None) != (new.row.key if new.row else None)`); with a sort active, `cell(old, spec).sort_key != cell(new, spec).sort_key` for a changed row (header rows included).
- `_reorder()` is the only place rebuilding `_parent_of`, `_header_of`, `child_pos`; it must run for every header change (else `index_of` / `select_issue` break).

## ALGORITHM

```text
prev = self._snapshot; self._snapshot = snapshot
if prev is not None and snapshot.groups is prev.groups: return
self._band = None; nodes = {n.key: n for n in snapshot.groups}
removed = self._remove_groups(nodes)
synced = [self._sync_children(g, nodes[g.key]) for g in self._groups]   # every group, always
inserted = self._insert_groups([n for n in snapshot.groups if n.key not in self._by_key])
structural = removed or any(synced) or inserted
    # no short-circuiting any() over a generator here: every group must be synced,
    # else _store_values hits a removed child (KeyError) and added children are lost
changed, values_reorder = self._store_values(nodes)
order = [n.key for n in snapshot.groups]; structural |= order != self._snapshot_order; self._snapshot_order = order
if structural or values_reorder: self._reorder()
emit dataChanged per changed (group key, child key | None) over all columns
```

## DATA

Signals only: `rowsRemoved` / `rowsInserted` as today, `layoutChanged` only per the rules above, `dataChanged` per changed node/row.

## Tests (write first)

`tests/hub/ui/test_tree_model_apply.py` (count `layoutChanged` / `dataChanged` with connected counters; check structure with `QAbstractItemModelTester` via `qtmodeltester` where cheap):
- Same `groups` object → no signal; `model.snapshot is` the new snapshot.
- One row replaced by a new object with another `next_action`, no sort → one `dataChanged`, no `layoutChanged`.
- Same, with a sort active on a column whose sort key did not change → no `layoutChanged`; on the sort column with a changed key → `layoutChanged` and new order.
- Row added / removed → `layoutChanged` (and Favourites group appearing still expands, via existing `tests/hub/ui/test_favourites.py`).
- One snapshot adds a child to one group and removes a child from another (two groups changed at once) → no exception; both groups' children in the model match the snapshot (keys and `rowCount`).
- Group order change in the snapshot → `layoutChanged`.
- Header change (`GroupNode.row` to another issue, and to `None` as after `lift_favourites`) → `layoutChanged`; `index_of` / `select_issue` find the new header and the old header as child.

## Checks

Format, mypy, ruff; `markers=["hub_ui_integration"]` on `tests/hub/ui/test_tree_model_apply.py tests/hub/ui/test_tree_model.py tests/hub/ui/test_favourites.py tests/hub/ui/test_work_groups.py tests/hub/ui/test_main_window.py`; full unit suite. Commit: `perf(hub/ui): relayout only on structure, order or sort-key changes (#1662)`.
