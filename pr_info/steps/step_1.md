# Step 1 — Main-view row order and depth (core payload)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 1** from `pr_info/steps/step_1.md`: chart rows take order and depth from the main view's tree. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/core/dependency_chart.py`
- `tests/hub/core/test_dependency_chart.py`

## WHAT

New private helpers in `dependency_chart.py`:

```python
Placed = list[tuple[IssueKey, int]]   # (key, depth) in row order

def _insert_after_subtree(order: Placed, parent: IssueKey | None, key: IssueKey) -> None:
    """Insert ``key`` after ``parent``'s subtree at parent depth + 1; at the end, depth 0, without a parent."""

def _main_view_order(
    snapshot: HubSnapshot, group: GroupKey, members: Sequence[IssueKey],
    nested: Sequence[NestedMember],
) -> Placed:
    """Return every member once, in the main view's default order and nesting."""
```

`chart_payload` builds `items` from `_main_view_order(...)` (key + depth) instead of iterating `nested`. `_spans(nested, step)` and the `in_group` edge list keep using `nest_group`.

## HOW

- `from .groups import GROUPER`. If that import creates an import cycle, import it inside `_main_view_order`.
- The rows passed in are `[r for r in snapshot.rows if r.kind == "issue" and snapshot.links.components.get(r.key) == group]`, in `snapshot.rows` order (keeps the priority tie-break).
- `GROUPER.group(rows, links, snapshot.issues)` returns at most one node, keyed `group`. These rows come from before `lift_favourites` / `lift_label_groups`, so lifted rows keep their place.

## ALGORITHM

```
order = []
nodes = GROUPER.group(group_rows, links, issues)        # [] when no row is shown
for top in nodes: walk(top, 0, stands_for=top.row.key if top.row else links.headers.get(group))
  walk(node, depth, k): if k in member_set and k not placed: order.append((k, depth)); depth += 1
                        for child in node.children: walk(child, depth, child.row.key if child.row else child.key)
for m in nested (nest_group order): if m.key not placed: _insert_after_subtree(order, m.parent, m.key)
```

`_insert_after_subtree`: find the parent's index `i` and depth `d`. Advance past the following entries with depth > `d`. Insert `(key, d + 1)` there. If `parent` is `None` or isn't placed, append `(key, 0)`.

## DATA

- `ChartPayload.items` is in main-view order and each `ChartItem.depth` is its main-view depth. Fields are otherwise unchanged.
- Update the `items` docstring on `ChartPayload` to "main view order (see `_main_view_order`)".

## Tests (write first)

In `tests/hub/core/test_dependency_chart.py`, build rows with `make_row(key=..., title=..., priority=...)` and pass them as `rows=` / `scope_rows=` to `make_snapshot`:

1. With no rows shown, the order equals `nest_group` order (the existing tests keep passing unchanged).
2. Siblings with equal work-order rank follow `snapshot.rows` order (priority), not key order.
3. With the epic shown, other top-level members (not children of the epic) appear under the epic at depth 1, like `WorkGroupGrouper`.
4. A member missing from `snapshot.rows` (filtered out) is inserted after its `nest_group` parent's subtree at parent depth + 1.
5. A label-only parent (epic not in `rows`, children shown) still gets its row at depth 0 with the children at depth 1.
6. Spans of parents are unchanged (still from `nest_group`).
