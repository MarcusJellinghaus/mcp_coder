# Step 2 — `WorkOrderContributor`: `WORK_ORDER` cell and why-lines

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 (`LinkIndex.work_order`) is done. Write the tests first, then the
> implementation. Keep it minimal (KISS). Produce exactly one commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/assess/work_order.py`
- Modify: `src/mcp_coder/hub/core/assess/__init__.py` (register between
  `RelationsContributor()` and `UnownedContributor()`)
- Tests new: `tests/hub/core/assess/test_work_order.py`
- Tests modify: `tests/hub/core/assess/test_contributors.py`
- Docs: `docs/hub/data-model.md` §4.10

## WHAT

```python
@dataclass(frozen=True)
class WorkOrderCell:
    """The row's work order plus the refs the Order tooltip lists."""
    order: WorkOrder
    dependents: tuple[str, ...]   # direct dependents in the node set, short_ref text
    blockers: tuple[str, ...]     # links.open_blockers[key], short_ref text

WORK_ORDER: CellKey[WorkOrderCell] = CellKey("work_order")

PR_CREATED_ID = "pr_created"

class WorkOrderContributor:
    name = "work_order"
    order = 165
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```

Imports: `short_ref` from `.hold` (same repo `#N`, else `issue_ref_text`'s
`#N (owner/repo)`), `WorkOrder`, `CellKey`, `AssessContext`, `RowFacts` from
`..model`, `RowDraft` from `.base`.

Module docstring: runs on context rows too; `HoldContributor` keeps
"blocks #X, #Y"; this one adds only what is new; must run after `status` (100).

## ALGORITHM

```
order = ctx.links.work_order.get(key); return if None
deps = [k for k in ctx.links.blocking.get(key, ()) if k in ctx.links.work_order]   # same node set
draft.set_cell(WORK_ORDER, WorkOrderCell(order, refs(deps), refs(ctx.links.open_blockers.get(key, ()))))
parts = ([f"{order.blocks_count} transitively"] if order.blocks_count > len(deps) else [])
        + (["in a dependency cycle"] if order.in_cycle else []) + (["on critical path"] if order.on_critical_path else [])
if parts: draft.why.append(" · ".join(parts))
if draft.status and draft.status.internal_id == PR_CREATED_ID and order.blocks_count > 0:
    draft.why.append(f"merge first: unblocks {order.blocks_count}")
```

`refs(keys) = tuple(short_ref(key, k) for k in keys)`.

## DATA

- Cell only for keys in `links.work_order`; other rows get no cell and no new why-line.
- A 2-cycle row (direct 1, transitive 0) gets "in a dependency cycle", never "0 transitively".
- `merge_failed` rows get no merge-first line; no attention level or tint.

## Tests (write first)

`tests/hub/core/assess/test_work_order.py` — build `LinkIndex` values directly
(`LinkIndex(work_order=…, blocking=…, open_blockers=…)`), `make_context(links=…)`,
`make_row_facts(make_issue(n))`, a fresh `RowDraft()`; for the status cases set
`RowDraft(status=load_label_catalogue().status("status-10:pr-created"))` (the
fixture catalogue has no `pr_created`).

- spec: `(name, order) == ("work_order", 165)`;
- no `WorkOrder` → no cell, no why-line;
- cell holds the order, dependents filtered to keys with a `WorkOrder` (a parent
  dependent is dropped), blockers as short refs (cross-repo → `#N (owner/other)`);
- why: `blocks_count` 3 with 1 direct dependent → `"3 transitively"`;
  equal counts and not critical → no line; critical only → `"on critical path"`;
  both → `"3 transitively · on critical path"`;
- cycle: `in_cycle`, `blocks_count` 0, 1 direct → `"in a dependency cycle"`;
- merge first: `pr_created` + `blocks_count` 2 → `"merge first: unblocks 2"`;
  `blocks_count` 0 → none; `status-99f:merge-failed` → none.

`test_contributors.py::test_contributor_spec`: insert `("work_order", 165)` and
the `isinstance(..., WorkOrderContributor)` check after `relations`; shift the
later indices by one.

## Docs

- `docs/hub/data-model.md` §4.10 `next_action`, `why`, `inline_action` row (~line 373):
  extend "`why` adds hold, PR, mismatch, launch-outcome lines" with the
  `work_order` contributor's (order 165) lines: "M transitively · in a dependency
  cycle · on critical path" (each part only when it applies; transitive only when
  M exceeds the direct dependents in the node set) and "merge first: unblocks N"
  (`pr_created` rows with `blocks_count` N > 0).
