# Step 3 — Priority tie-break by `blocks_count`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Step 1 (`LinkIndex.work_order`) is done. Write the tests first, then the
> implementation. Keep it minimal (KISS). Produce exactly one commit for this step.

## WHERE

- Modify: `src/mcp_coder/hub/core/assess/priority.py` (`rank_of`)
- Tests modify: `tests/hub/core/assess/test_priority.py`
- Docs: `docs/hub/data-model.md` §4.9, §4.10

## WHAT

`rank_of(facts, ctx, draft) -> tuple[int, int]` — signature unchanged. The rank-3
condition stays `issue["state"] == "open" and ctx.links.blocking.get(key)`;
only the tie-break changes. Update the docstring line for rank 3
("more transitively blocked issues first").

## ALGORITHM

```
if issue["state"] == "open" and (blocked := ctx.links.blocking.get(key)):
    order = ctx.links.work_order.get(key)
    return (3, -(order.blocks_count if order is not None else len(blocked)))
```

## DATA

- Rows whose only dependent is a parent or lies outside the node set stay rank 3
  (`blocks_count` may be 0 → tie-break 0).
- Keys without a `WorkOrder` keep today's `-len(blocking)`.

## Tests (write first)

In `test_priority.py` (existing `_rank(..., links=...)` helper):

- `blocking={KEY: (OTHER,)}`, `work_order={KEY: WorkOrder(1, 3, True, False)}` → `(3, -3)`;
- same `blocking` without a `WorkOrder` → `(3, -1)` (fallback, existing behaviour);
- `blocking={KEY: (OTHER,)}`, `WorkOrder(1, 0, False, False)` (dependent is a parent) → `(3, 0)`;
- no `blocking` but a `WorkOrder` with `blocks_count` 2 → not rank 3.

## Docs

- §4.9 `rank` row: add that `rank` is the priority rank and unaffected by
  `LinkIndex.work_order`'s `position`.
- §4.10 `priority` row: tiebreak in rank 3 is `-blocks_count` from
  `LinkIndex.work_order`, else `-len(blocking)`.
