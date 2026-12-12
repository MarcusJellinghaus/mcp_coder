# Summary — #1796 Hub: work order, Order column, status sort, transitive priority, merge-first hint, executor capacity

## Goal

The hub ranks the open issues of each work group (connected component) by work
order, using the shared `rank_work` algorithm from mcp-workspace
(`mcp_workspace.workflows.work_order`). The ranking feeds:

- a new **Order** column (`#1`, `#2` … within the component), visible by default, right after Status;
- the **Status** sort (rows of one status come out in work order);
- the **priority** tie-break of rank 3 ("blocks others"): transitive `blocks_count` instead of the direct count;
- why-lines: "M transitively · in a dependency cycle · on critical path" and "merge first: unblocks N";
- separately, the Jenkins footer shows the configured **executor capacity**.

No extra GitHub requests: all input is data the hub already holds.

## Architectural / design changes

| Change | Where | Notes |
|---|---|---|
| New shim for the work-order algorithm | `workflow_utils/work_order.py` | Re-exports only `rank_work`, `unit_weight` (precedent `workflow_utils/task_tracker.py`). One `.importlinter` `ignore_imports` line in `mcp_workspace_isolation`. tach unchanged. |
| New hub value type `WorkOrder(position, blocks_count, on_critical_path, in_cycle)` | `hub/core/model.py` (in `__all__`) | Hub-own frozen type; no upstream type in `model.py`. `position` (1-based within the component) — not `rank`, which is the priority rank 1–6. |
| New `LinkIndex.work_order: Mapping[IssueKey, WorkOrder]` | `hub/core/model.py` | Only nodes of ranked components have an entry. "Has a `WorkOrder`" = "is in a ranked node set" — the contributor uses this as its node-set test. |
| Second **LinkIndex builder** `build_work_order` | `hub/core/links_work_order.py`, registered in `LINK_INDEX_BUILDERS` after `build_work_groups` | First real use of the builder chain as an extension point. One `rank_work` call per component with ≥ 2 nodes after dropping parents. Edges from `links.open_blockers`; `extra_blocked` from the `blocked_by_open` count. |
| New contributor `WorkOrderContributor` (order 165) and cell `WORK_ORDER` | `hub/core/assess/work_order.py` | Copies the `WorkOrder`, the direct dependents (filtered to the node set) and the blockers (as `short_ref` text) into a `WorkOrderCell`, because columns see only `RowView`. Adds the transitive / cycle / critical-path why-line and the merge-first why-line. |
| Priority tie-break | `hub/core/assess/priority.py` | Rank-3 condition unchanged; tie-break `-blocks_count`, fallback `-len(blocking)`. |
| New column `WORK_ORDER_COLUMN` (order 41) | `hub/core/columns/work_order.py`, registered after `STATUS_COLUMN` | Text `#<position>`, sort `(0, position)` / `(1, 0)`, tooltip from the cell. No filter. |
| Status sort key gets a 4th element | `hub/core/columns/basic.py` `_status_sort` | `-position`, or `float("-inf")` for every row without a position (PR rows included). No multi-column sort. |
| `JenkinsExecutors.capacity: int \| None = None` | `hub/core/sources/jenkins.py` | `JenkinsSource` reads it through an injected `capacity_reader` (default `user_config.get_executor_capacity`), in the same config-mtime check as the client; `ValueError` → `None`. |
| Footer text | `hub/core/footer/jenkins.py` | `Jenkins 3/8 busy · capacity 2 · queue 1` plus one tooltip line; renderer stays pure. |

Data flow (unchanged pipeline, one new builder):

```
issues ──> build_work_groups ──> build_work_order ──> LinkIndex.work_order
                                                         │
          WorkOrderContributor (165) ──> WORK_ORDER cell ─┼─> Order column, Status sort
          PriorityContributor (250) ──────────────────────┘   (reads links.work_order)
```

## Files

### Created

| File | Step |
|---|---|
| `src/mcp_coder/workflow_utils/work_order.py` | 1 |
| `src/mcp_coder/hub/core/links_work_order.py` | 1 |
| `tests/workflow_utils/test_work_order.py` | 1 |
| `tests/hub/core/test_links_work_order.py` | 1 |
| `src/mcp_coder/hub/core/assess/work_order.py` | 2 |
| `tests/hub/core/assess/test_work_order.py` | 2 |
| `src/mcp_coder/hub/core/columns/work_order.py` | 4 |
| `tests/hub/core/columns/test_work_order.py` | 4 |
| `tests/hub/ui/test_work_order_column.py` | 4 |

### Modified

| File | Step |
|---|---|
| `.importlinter` | 1 |
| `src/mcp_coder/hub/core/model.py` | 1 |
| `src/mcp_coder/hub/core/links.py` | 1 |
| `tests/hub/builders.py` (gains `make_ref`, `make_linked_issue`) | 1 |
| `tests/hub/core/test_links.py` | 1 |
| `tests/hub/core/test_model.py` | 1 |
| `docs/hub/data-model.md` | 1, 3, 4, 5, 6 |
| `docs/hub/architecture.md` | 1 |
| `src/mcp_coder/hub/core/assess/__init__.py` | 2 |
| `tests/hub/core/assess/test_contributors.py` | 2 |
| `src/mcp_coder/hub/core/assess/priority.py` | 3 |
| `tests/hub/core/assess/test_priority.py` | 3 |
| `src/mcp_coder/hub/core/columns/__init__.py` | 4 |
| `tests/hub/core/columns/test_basic.py` | 4, 5 |
| `src/mcp_coder/hub/core/columns/basic.py` | 5 |
| `src/mcp_coder/hub/core/sources/jenkins.py` | 6 |
| `src/mcp_coder/hub/core/footer/jenkins.py` | 6 |
| `tests/hub/core/sources/test_jenkins.py` | 6 |
| `tests/hub/core/sources/jenkins_fakes.py` | 6 |
| `tests/hub/core/test_engine_jenkins.py` | 6 |
| `tests/hub/core/footer/test_jenkins.py` | 6 |
| `docs/hub/data-inventory/snapshot-footer.md` | 6 |

## Steps

1. Shim, `WorkOrder`, `LinkIndex.work_order` and the `build_work_order` builder.
2. `WorkOrderContributor`: `WORK_ORDER` cell and why-lines (transitive / cycle / critical path, merge first).
3. Priority tie-break by `blocks_count`.
4. Order column.
5. Status sort includes the work-order position.
6. Executor capacity in `JenkinsExecutors` and the footer.

## Out of scope

- T-shirt sizes (`size-*` labels → `weight`): later; `weight` stays a parameter of `rank_work`.
- Multi-column sorting.
