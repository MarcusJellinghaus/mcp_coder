# Step 1 — Shim, `WorkOrder`, `LinkIndex.work_order`, `build_work_order` builder

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the implementation. Keep it minimal (KISS).
> Produce exactly one commit for this step with tests, code and docs.

## Precondition

`from mcp_workspace.workflows.work_order import rank_work, unit_weight` must
work in the project environment. If it does not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/workflow_utils/work_order.py`
- New: `src/mcp_coder/hub/core/links_work_order.py`
- Modify: `.importlinter`, `src/mcp_coder/hub/core/model.py`, `src/mcp_coder/hub/core/links.py`
- Tests new: `tests/workflow_utils/test_work_order.py`, `tests/hub/core/test_links_work_order.py`
- Tests modify: `tests/hub/builders.py`, `tests/hub/core/test_links.py`, `tests/hub/core/test_model.py`
- Docs: `docs/hub/data-model.md` §3, `docs/hub/architecture.md` §3

## WHAT

### Shim `workflow_utils/work_order.py`

```python
"""Thin shim re-exporting the work-order ranking from mcp_workspace."""
from mcp_workspace.workflows.work_order import rank_work, unit_weight

__all__ = ["rank_work", "unit_weight"]
```

`.importlinter`, contract `mcp_workspace_isolation`, `ignore_imports`: add
`mcp_coder.workflow_utils.work_order -> mcp_workspace` (after the
`task_tracker` line). Same commit as the shim: an ignore matching nothing fails.

### `model.py`

```python
@dataclass(frozen=True)
class WorkOrder:
    """Work-order metrics of one ranked issue in its work group."""
    position: int          # 1-based position in the component (list index + 1)
    blocks_count: int      # open nodes transitively waiting behind this one
    on_critical_path: bool
    in_cycle: bool
```

- Add `"WorkOrder"` to `__all__`.
- `LinkIndex` gets `work_order: Mapping[IssueKey, WorkOrder] = field(default_factory=dict)`
  (last field); extend the class docstring with one sentence.

### Builder `links_work_order.py`

```python
def build_work_order(
    links: LinkIndex,
    issues: Mapping[IssueKey, IssueData],
    catalogue: LabelCatalogue,
    registry: RepoRegistry,
) -> LinkIndex: ...

def _node_order(members: Sequence[IssueKey], links: LinkIndex) -> list[IssueKey]: ...
```

Imports: `has_open_blocker` (`workflow_utils/issue_helpers.py`), `rank_work`,
`unit_weight` (new shim), `IssueKey`, `LinkIndex`, `WorkOrder` (`.model`),
`LabelCatalogue`, `RepoRegistry`, `IssueData` for the signature. Not
`resolve_ref`, not `.links` (avoids a cycle: `links.py` imports this module).

`links.py`: `LINK_INDEX_BUILDERS: list[LinkIndexBuilder] = [build_work_groups, build_work_order]`.

## ALGORITHM

```
build_work_order: members_of = invert links.components (group key -> member keys)
  for members in members_of.values():
      nodes = _node_order(members, links); skip when len(nodes) < 2
      edges = [(b, k) for k in nodes for b in links.open_blockers.get(k, ())]
      extra = {k in nodes : has_open_blocker(issues[k]) and not links.open_blockers.get(k)}
      for i, r in enumerate(rank_work(nodes, edges, lambda _: True, unit_weight, extra), 1):
          work_order[r.key] = WorkOrder(i, r.blocks_count, r.on_critical_path, r.in_cycle)
  return dataclasses.replace(links, work_order=work_order)
```

```
_node_order: kids[p] = [c in links.epics[p] if c in members] for parents p in members
  roots = sorted(parents in members that are no kid of another member parent)
  visit(k): skip if seen; mark seen; parent -> visit each kid in order; else append k
  for root in roots: visit(root)
  then append remaining non-parent members not seen, sorted by key
```

Parents (`links.is_parent`) never become nodes. Never iterate `links.epics`
itself for epic order (frozenset-based); only index it per parent.

## DATA

- `LinkIndex.work_order`: `{key: WorkOrder}` for every node of a component with
  ≥ 2 nodes after dropping parents; lone children and parents have no entry.
- `position` = index in `rank_work`'s result + 1 (order
  `(blocked, -blocks_count, -path, position in nodes)`).

## Tests (write first)

1. `tests/workflow_utils/test_work_order.py` — like `test_task_tracker.py`:
   `__all__ == ["rank_work", "unit_weight"]`; each name `is` the upstream object.
2. `tests/hub/builders.py`: move `ref()` and `issue()` from `test_links.py` as
   `make_ref(repo, number, state="open")` and `make_linked_issue(repo, number, *, …)`
   (same bodies). In `test_links.py` replace the two definitions with
   `from tests.hub.builders import make_linked_issue as issue, make_ref as ref`
   (call sites unchanged).
3. `tests/hub/core/test_links_work_order.py` — helper
   `build(*items) = build_links([build_work_groups, build_work_order], dict(items), make_catalogue(), make_registry("repo", "other"))`;
   table tests over `links.work_order`:
   - epic chain: epic E with children 1 → 2 → 3 (blockers) → positions 1, 2, 3;
     `blocks_count` 2, 1, 0; all `on_critical_path`; E has no entry;
   - two epics in one component joined by a cross-epic blocker: one ranking over
     both epics' children; node order from the root epics in key order;
   - blocker outside the epic (other repo, uncached, open): the child is
     `blocked` → ranked after unblocked siblings;
   - closed blocker (cached closed, or ref state closed): holds nothing;
   - 2-cycle: both `in_cycle`, `blocks_count` 0;
   - lone child (epic + one child) and a single issue: no entry;
   - `extra_blocked`: `blocked_by_open=1` without `blocked_by` refs → ranked as blocked;
   - node order: sub-epic children expanded where the sub-epic sits in its
     parent's child order; members without epic appended by key.
4. `tests/hub/core/test_links.py::test_registry_holds_work_group_builder`:
   `== [build_work_groups, build_work_order]`.
5. `tests/hub/core/test_model.py`: `LinkIndex` field count 9 → 10.

## Docs

- `docs/hub/data-model.md` §3: `LinkIndex` intro line now names both builders of
  `LINK_INDEX_BUILDERS` (`build_work_groups`, then `build_work_order` in
  `hub/core/links_work_order.py`); add a `work_order` row
  (`Mapping[IssueKey, WorkOrder]` — position within the component, blocks_count,
  on_critical_path, in_cycle; ranked by `rank_work` per component with ≥ 2
  non-parent nodes; no extra GitHub requests).
- `docs/hub/architecture.md` §3 "Extension points" table: add a row
  `LinkIndex builders | hub/core/links.py LINK_INDEX_BUILDERS | One builder function per cross-row fact set, chained in order (build_work_groups, build_work_order).`
