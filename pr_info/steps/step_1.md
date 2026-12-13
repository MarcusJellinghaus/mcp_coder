# Step 1 — Extract `work_graph` from `build_work_order`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only. Write the
test first, then the refactor. Behaviour of `build_work_order` must not change: its existing tests stay
green unchanged. One commit.

## WHERE

- `src/mcp_coder/hub/core/links_work_order.py`
- `tests/hub/core/test_links_work_order.py`

## WHAT

```python
@dataclass(frozen=True)
class WorkGraph:
    """The ranked nodes of one work group and the inputs ``rank_work`` takes."""

    nodes: tuple[IssueKey, ...]
    """Non-parent members in epic order (``_node_order``)."""
    edges: tuple[tuple[IssueKey, IssueKey], ...]
    """``(blocker, blocked)`` for every open blocker of a node; the blocker may be
    outside the group or a parent."""
    extra: tuple[IssueKey, ...]
    """Nodes blocked only by the ``blocked_by_open`` count (no open blocker ref)."""


def work_graph(
    members: Sequence[IssueKey],
    links: LinkIndex,
    issues: Mapping[IssueKey, IssueData],
) -> WorkGraph: ...
```

`build_work_order` keeps its signature and calls `work_graph` per group.

## HOW

- Move the three expressions (`_node_order`, `edges` list comprehension, `extra` list comprehension)
  from `build_work_order` into `work_graph` unchanged.
- `build_work_order`: `graph = work_graph(members, links, issues)`; `if len(graph.nodes) < 2: continue`;
  `rank_work(graph.nodes, graph.edges, lambda _: True, unit_weight, graph.extra)`.

## ALGORITHM

```
nodes = _node_order(members, links)
edges = [(b, k) for k in nodes for b in links.open_blockers.get(k, ())]
extra = [k for k in nodes if has_open_blocker(issues[k]) and not links.open_blockers.get(k)]
return WorkGraph(tuple(nodes), tuple(edges), tuple(extra))
```

## DATA

`WorkGraph` as above (tuples, frozen, so it compares by value).

## Tests (write first)

In `tests/hub/core/test_links_work_order.py`, using the existing `build(...)` helper to get a
`LinkIndex`, then calling `work_graph` on the group's members:

- epic 10 with children 1, 2 (2 blocked by 1) and child 3 blocked by an issue in `owner/other` that is
  not cached → `nodes == ((R,1),(R,2),(R,3))`, `edges` contains `((R,1),(R,2))` and
  `((OTH,9),(R,3))`; the parent 10 is not a node.
- an issue with `blocked_by_open=1` and no `blocked_by` refs → listed in `extra`.
