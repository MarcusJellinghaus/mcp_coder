# Step 3 — Chart payload `chart_payload`

## LLM prompt

Read `pr_info/steps/summary.md` (see "Definitions used throughout"), then implement this step
(`pr_info/steps/step_3.md`) only. It uses `work_graph` (step 1) and `nest_group` (step 2). Write the
tests first. Qt-free. One commit.

## WHERE

- New `src/mcp_coder/hub/core/dependency_chart.py`
- New `tests/hub/core/test_dependency_chart.py`

## WHAT

```python
@dataclass(frozen=True)
class ChartItem:
    key: IssueKey
    ref: str            # short_ref relative to the group's repo, e.g. "#112" or "#9 (owner/other)"
    title: str
    url: str
    status: str         # "04: implementing"; "" without a known status label; several joined by ", "
    depth: int
    is_parent: bool
    step: int           # node: its step; parent: first step of its span; 0 = no bar
    last_step: int      # node: == step; parent: last step of its span; 0 = no bar
    path: int           # nodes only, else 0
    slack: int          # nodes only, else 0
    on_critical_path: bool
    in_cycle: bool
    blocks_count: int
    outside: tuple[str, ...]   # e.g. "blocked by #9 (owner/other)", "blocked by an open issue (count only)"


@dataclass(frozen=True)
class ChartEdge:
    blocker: IssueKey
    blocked: IssueKey
    dashed: bool        # an end is a parent: drawn dashed, no effect on steps


@dataclass(frozen=True)
class ChartPayload:
    anchor: IssueKey            # the anchor the chart was built for
    group: GroupKey
    members: tuple[IssueKey, ...]
    items: tuple[ChartItem, ...]   # nest_group order
    edges: tuple[ChartEdge, ...]   # drawable edges: cycle edges left out
    cycles: tuple[str, ...]        # "cycle: #1 ↔ #2" / "cycle: #1 → #2"
    unplaced: tuple[str, ...]      # "#a blocks #b" for each entry of edges with an end at step 0
    steps: int                     # top: number of step columns


def chart_payload(
    snapshot: HubSnapshot,
    anchors: Sequence[IssueKey],
    catalogue: LabelCatalogue,
) -> ChartPayload | None:
    """Return the chart of the first open anchor's work group; ``None`` when no anchor is open
    or that group has fewer than 2 ranked nodes."""
```

## HOW

- Imports: `rank_work`, `unit_weight` from `mcp_coder.workflow_utils.work_order`; `work_graph` from
  `.links_work_order`; `nest_group` from `.nesting`; `short_ref` from `.assess.hold`;
  `status_labels` from `mcp_coder.jenkins_operations.console_log` (as `links.py` does).
- Refs: `short_ref((group[0], 0), key)` — relative to the group key's repo.
- Status: for each name in `status_labels(issue["labels"])` with `catalogue.status(name)` not `None`:
  `f"{info.short}: {name.split(':', 1)[1]}"`.
- Members, nodes and edges come only from `snapshot.links` and `snapshot.issues`.

## ALGORITHM

```
anchor = first of anchors with components.get(anchor) is not None (closed anchors skipped); none → None
  group = components[anchor]
  members = sorted(k for k, g in components.items() if g == group); graph = work_graph(...)
  len(graph.nodes) < 2 → None (no fall-through to another anchor's group: Decision 13)
  fwd = rank_work(nodes, edges, open, unit_weight, extra); back = rank_work(nodes, reversed edges, open)
  step/path/slack per node; top = max(step + path - 1); spans: walk nest_group reversed, widen parent
  edges = open_blockers among members (dashed if an end is a parent); split cycle edges into text
  in_cycle = fwd in_cycle (nodes) or an end of a cycle edge (adds loops through parents)
  unplaced = "#a blocks #b" for each remaining edge whose blocker or blocked item has step 0
```

Cycle edge test: `(a, b)` among **all** in-group edges, solid and dashed, with `a == b` or `a` reachable
from `b` over those edges (small BFS helper). So a loop through a parent is listed, not drawn; steps
are unaffected (they keep `rank_work`'s rule). A pair present in both directions becomes one line
`cycle: #a ↔ #b`; any other cycle edge `cycle: #a → #b`.

Outside lines per member (nodes and parents, Decision 9): one per `links.open_blockers[k]` entry not
in `members` (`f"blocked by {short_ref(...)}"`), plus `"blocked by an open issue (count only)"` when
`has_open_blocker(issues[k]) and not links.open_blockers.get(k)` (the same rule as `graph.extra`,
applied to every member; `has_open_blocker` from `mcp_coder.workflow_utils.issue_helpers`).

## DATA

`ChartPayload | None`; all fields tuples / ints / strings, so `==` compares two payloads by value.

## Tests (write first)

Build snapshots with `make_snapshot(issues=..., links=build_links([build_work_groups, build_work_order], ...))`:

- chain 1 → 2 → 3 in an epic: steps 1, 2, 3; all on the critical path; slack 0; `steps == 3`.
- an independent sibling 4 in the same epic: step 1, slack 2, not critical.
- blocker outside the group, count-only blocker, and a parent as blocker: the node stays at step 1 and
  gets the matching `outside` line (outside / count-only) or a dashed edge (parent).
- a parent member (epic) blocked by an issue outside the group gets the `outside` line
  `blocked by #N (owner/other)` on its own item.
- issue with two blockers at steps 1 and 3 → step 4.
- summary spans: an epic over children at steps 1..3 has `step == 1`, `last_step == 3`; a nested
  sub-epic spans only its own children; a parent with no node below it has `step == last_step == 0`.
- cycle 1 ↔ 2 with a third member: both `in_cycle`, both step 1, no edge between them in `edges`,
  `cycles == ("cycle: #1 ↔ #2",)`.
- loop through a parent: parent P (epic over nodes N and M) blocks N and N blocks P → one `cycles`
  line naming `#N` and `#P` with `↔`, neither edge in `edges`, both items `in_cycle`; N's step is
  unchanged (1).
- unplaced: an open epic whose children are all closed (no node below it, `step == 0`) blocks a node
  → the edge stays in `edges` (dashed) and `unplaced == ("#epic blocks #node",)`; a group whose
  edges all have bars → `unplaced == ()`.
- every solid in-group blocker link appears once in `edges` (an issue blocking three gets three edges).
- refs: a member in `owner/other` shows `#N (owner/other)`.
- anchors: first anchor closed (not in `components`) → second anchor's chart, `anchor` set to it;
  first anchor open but its group has fewer than two nodes → `None`, even when a later anchor's
  group is chartable; all anchors closed → `None`; empty anchors → `None`.
