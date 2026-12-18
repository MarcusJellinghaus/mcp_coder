"""Dependency chart payload: one work group as steps, spans, edges and notes.

Qt-free. Computed from a snapshot's ``links`` and ``issues`` only, so a chart
window can recompute it per snapshot and compare payloads by value.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from mcp_coder.jenkins_operations.console_log import status_labels
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker, ignore_reasons
from mcp_coder.workflow_utils.work_order import rank_work, unit_weight

from .assess.awaiting_blocker import AWAITING_BLOCKER_ID
from .assess.epic import progress_text
from .assess.hold import short_ref
from .groups import GROUPER
from .labels import LabelCatalogue, StatusInfo
from .links_work_order import work_graph
from .model import (
    Attention,
    GroupKey,
    GroupNode,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    RowView,
)
from .nesting import NestedMember, nest_group

ChartState = Literal["done", "error", "attention", "waiting", "progress", "other"]
"""A chart item's state class; the UI maps it to a bar colour."""
Edge = tuple[IssueKey, IssueKey]
Placed = list[tuple[IssueKey, int]]
"""``(key, depth)`` in row order."""

COUNT_ONLY = "blocked by an open issue (count only)"

DONE_TITLES: dict[IssueKey, str] = {}
"""Titles of closed sub-issues, filled by the chart action; lives for the process.

Writers merge with one ``dict.update``; readers only call ``.get``.
"""


@dataclass(frozen=True)
class ChartItem:  # pylint: disable=too-many-instance-attributes
    """One chart row: a node (bar) or a parent (summary bar over its span)."""

    key: IssueKey
    ref: str
    """Short ref relative to the group's repo, e.g. ``#112`` or ``#9 (owner/other)``."""
    title: str
    url: str
    status: str
    """The main view's Status cell text, e.g. ``04:plan-review``; see ``_status_cell``."""
    depth: int
    is_parent: bool
    step: int
    """Node: its step; parent: first step of its span; 0: no bar."""
    last_step: int
    """Node: equal to ``step``; parent: last step of its span; 0: no bar."""
    path: int
    """Nodes only, else 0."""
    slack: int
    """Nodes only, else 0."""
    on_critical_path: bool
    in_cycle: bool
    blocks_count: int
    outside: tuple[str, ...]
    """Blockers outside the group, e.g. ``blocked by #9 (owner/other)``."""
    status_chip: str | None = None
    """``#rrggbb`` of the Status cell's chip; ``None`` without one."""
    state: ChartState = "other"
    reason: str = ""
    """Short text drawn in the bar; ``""`` for none."""
    progress: str = ""
    """``(done/total)`` for a parent with epic progress, else ``""``."""
    done: bool = False
    """A closed sub-issue shown as a done row."""


@dataclass(frozen=True)
class ChartEdge:
    """A drawable blocker link between two members."""

    blocker: IssueKey
    blocked: IssueKey
    dashed: bool
    """An end is a parent: drawn dashed, no effect on steps."""


@dataclass(frozen=True)
class ChartPayload:
    """The chart of one work group; compares by value."""

    anchor: IssueKey
    """The anchor the chart was built for."""
    group: GroupKey
    members: tuple[IssueKey, ...]
    items: tuple[ChartItem, ...]
    """In main view order (see ``_main_view_order``)."""
    edges: tuple[ChartEdge, ...]
    """Drawable edges; cycle edges are left out."""
    cycles: tuple[str, ...]
    """``cycle: #1 ↔ #2`` / ``cycle: #1 → #2``."""
    unplaced: tuple[str, ...]
    """``#a blocks #b`` for each edge with an end at step 0."""
    steps: int
    """Number of step columns."""


def _status_cell(
    row: RowView | None, issue: IssueData, catalogue: LabelCatalogue
) -> tuple[str, str | None]:
    """Return the Status text and chip: the row's rendered Status cell, else from the catalogue.

    The fallback matches the main view's Status column: the ignore_status
    label, else the single known status label without ``status-``, ``?``
    for unknown or 2+ status labels, else ``""``.
    """
    if row is not None and (cell := row.render.get("status")) is not None:
        return cell.text, cell.chip
    if (ignored := catalogue.ignore_status_label(issue["labels"])) is not None:
        return ignored.name, f"#{ignored.color}"
    names = status_labels(issue["labels"])
    if len(names) == 1 and (info := catalogue.status(names[0])) is not None:
        return names[0].removeprefix("status-"), f"#{info.color}"
    return ("?" if names else ""), None


def _state(
    attention: Attention, status: StatusInfo | None, held: bool, assigned: bool
) -> ChartState:
    """Return the state class; precedence red > yellow > waiting > in progress > other."""
    if attention >= Attention.RED or (status is not None and status.failure):
        return "error"
    if attention == Attention.YELLOW:
        return "attention"
    if held or (
        status is not None
        and (
            status.default
            or status.internal_id == AWAITING_BLOCKER_ID
            or status.category == "bot_pickup"
        )
    ):
        return "waiting"
    if status is not None and (
        status.category == "bot_busy"
        or (status.category == "human_action" and assigned)
    ):
        return "progress"
    return "other"


def _label_state(
    issue: IssueData, catalogue: LabelCatalogue
) -> tuple[Attention, StatusInfo | None]:
    """Return the attention and status read from the labels of an issue without a row.

    An ignore_status label hides the ``status-*`` labels, as in the main view.
    """
    labels = issue["labels"]
    if catalogue.ignore_status_label(labels) is not None:
        return Attention.NONE, None
    names = status_labels(labels)
    info = catalogue.status(names[0]) if len(names) == 1 else None
    if info is None:
        return (Attention.RED if names else Attention.NONE), None
    if info.attention in ("red", "dark_red"):
        return Attention.RED, info
    if info.attention == "yellow":
        return Attention.YELLOW, info
    return Attention.NONE, info


def _row_state(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    row: RowView | None,
    issue: IssueData,
    key: IssueKey,
    links: LinkIndex,
    catalogue: LabelCatalogue,
    origin: IssueKey,
) -> tuple[ChartState, str]:
    """Return (state, reason) from the row, or from the issue and the catalogue without a row."""
    blockers = links.open_blockers.get(key, ())
    if row is not None:
        state = _state(row.attention, row.status, row.held, row.assignment != "none")
    else:
        attention, status = _label_state(issue, catalogue)
        held = (
            bool(blockers)
            or has_open_blocker(issue)
            or bool(ignore_reasons(issue["labels"], False, catalogue.ignore_labels))
        )
        state = _state(attention, status, held, bool(issue["assignees"]))
    reason = ""
    if state in ("error", "attention") and row is not None and row.attention_reasons:
        reason = row.attention_reasons[0]
    elif state == "waiting" and blockers:
        reason = f"waiting for {short_ref(origin, blockers[0])}"
    elif (
        state == "progress"
        and row is not None
        and row.assignment == "me"
        and row.status is not None
        and row.status.category == "human_action"
    ):
        reason = "your turn"
    return state, reason


def _spans(
    nested: Sequence[NestedMember], steps: Mapping[IssueKey, int]
) -> dict[IssueKey, tuple[int, int]]:
    """Return ``(first, last)`` step of every node and of every parent with a node below it."""
    spans = {key: (step, step) for key, step in steps.items()}
    for member in reversed(nested):
        if member.parent is None or member.key not in spans:
            continue
        first, last = spans[member.key]
        if member.parent in spans:
            old_first, old_last = spans[member.parent]
            first, last = min(first, old_first), max(last, old_last)
        spans[member.parent] = (first, last)
    return spans


def _insert_after_subtree(
    order: Placed, parent: IssueKey | None, key: IssueKey
) -> None:
    """Insert ``key`` after ``parent``'s subtree at parent depth + 1; at the end, depth 0, without a parent.

    ``parent`` counts as missing when it is ``None`` or not in ``order``.
    """
    index = next((i for i, (k, _) in enumerate(order) if k == parent), None)
    if parent is None or index is None:
        order.append((key, 0))
        return
    depth = order[index][1]
    index += 1
    while index < len(order) and order[index][1] > depth:
        index += 1
    order.insert(index, (key, depth + 1))


def _main_view_order(
    snapshot: HubSnapshot,
    group: GroupKey,
    members: Sequence[IssueKey],
    nested: Sequence[NestedMember],
) -> Placed:
    """Return every member once, in the main view's default order and nesting.

    The group's shown issue rows (``snapshot.rows`` order) go through
    ``GROUPER``, as the main view groups them before any lift; a label-only
    node stands for its issue, the top node for the group's header. Members
    not shown follow their ``nest_group`` parent's subtree; one without a
    parent follows the header's subtree at depth 1 (the main view puts
    top-level members under the header), or goes last at depth 0 without a
    header. So a member's depth does not depend on whether it is shown.
    """
    links = snapshot.links
    member_set = frozenset(members)
    rows = [
        row
        for row in snapshot.rows
        if row.kind == "issue" and links.components.get(row.key) == group
    ]
    order: Placed = []
    placed: set[IssueKey] = set()

    def walk(node: GroupNode, depth: int, stands_for: IssueKey | None) -> None:
        if (
            stands_for is not None
            and stands_for in member_set
            and stands_for not in placed
        ):
            order.append((stands_for, depth))
            placed.add(stands_for)
            depth += 1
        for child in node.children:
            walk(child, depth, child.row.key if child.row else child.key)

    for top in GROUPER.group(rows, links, snapshot.issues):
        walk(top, 0, top.row.key if top.row else links.headers.get(group))

    header = links.headers.get(group)
    if header is not None and header in member_set and header not in placed:
        order.append((header, 0))
        placed.add(header)
    for member in nested:
        if member.key in placed:
            continue
        parent = member.parent
        if parent is None and member.key != header:
            parent = header
        _insert_after_subtree(order, parent, member.key)
        placed.add(member.key)
    return order


def _done_children(
    epic: IssueKey,
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
    member_set: frozenset[IssueKey],
) -> list[IssueKey]:
    """Return the epic's closed children by number; none when its ``sub_issues`` is None.

    A cached child's own state wins over the state on the epic's ref.
    """
    refs = issues[epic].get("sub_issues")
    if refs is None:
        return []
    ref_state = {
        (r["repo_full_name"].casefold(), r["number"]): r["state"] for r in refs
    }
    kept = []
    for child in links.epics.get(epic, ()):
        if child in member_set:
            continue
        state: str | None
        if child in issues:
            state = issues[child]["state"]
        else:
            state = ref_state.get((child[0].casefold(), child[1]))
        if state == "closed":
            kept.append(child)
    return sorted(kept, key=lambda key: key[1])


def _place_done(
    order: Placed,
    issues: Mapping[IssueKey, IssueData],
    links: LinkIndex,
    member_set: frozenset[IssueKey],
) -> set[IssueKey]:
    """Insert the closed children of the open epics in ``order``.

    A child of several epics goes under the first epic in row order only.

    Returns:
        The keys of the inserted done rows.
    """
    done: set[IssueKey] = set()
    for epic in [key for key, _ in order if key in links.is_parent]:
        for child in _done_children(epic, issues, links, member_set):
            if child not in done:
                _insert_after_subtree(order, epic, child)
                done.add(child)
    return done


def _done_item(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    key: IssueKey,
    depth: int,
    issues: Mapping[IssueKey, IssueData],
    catalogue: LabelCatalogue,
    titles: Mapping[IssueKey, str],
    origin: IssueKey,
) -> ChartItem:
    """Return the done row of a closed sub-issue: cached fields, else the title map."""
    issue = issues.get(key)
    if issue is not None:
        title, url = issue["title"], issue["url"]
        status, chip = _status_cell(None, issue, catalogue)
    else:
        title = titles.get(key, "")
        url = f"https://github.com/{key[0]}/issues/{key[1]}"
        status, chip = "", None
    return ChartItem(
        key=key,
        ref=short_ref(origin, key),
        title=title,
        url=url,
        status=status,
        depth=depth,
        is_parent=False,
        step=0,
        last_step=0,
        path=0,
        slack=0,
        on_critical_path=False,
        in_cycle=False,
        blocks_count=0,
        outside=(),
        status_chip=chip,
        state="done",
        done=True,
    )


def _reaches(
    adjacency: Mapping[IssueKey, list[IssueKey]], start: IssueKey
) -> set[IssueKey]:
    """Return the members reachable from ``start`` over at least one edge."""
    seen: set[IssueKey] = set()
    queue = deque(adjacency.get(start, ()))
    while queue:
        key = queue.popleft()
        if key not in seen:
            seen.add(key)
            queue.extend(adjacency.get(key, ()))
    return seen


def _cycle_edges(edges: Sequence[Edge]) -> list[Edge]:
    """Return the edges ``(a, b)`` with ``a == b`` or ``a`` reachable from ``b``."""
    adjacency: dict[IssueKey, list[IssueKey]] = {}
    for blocker, blocked in edges:
        adjacency.setdefault(blocker, []).append(blocked)
    reach = {key: _reaches(adjacency, key) for key in {b for _, b in edges}}
    return [(a, b) for a, b in edges if a == b or a in reach[b]]


def _cycle_lines(cycle: Sequence[Edge], ref: Mapping[IssueKey, str]) -> list[str]:
    """Return one line per cycle edge; a pair in both directions gives one ``↔`` line."""
    edges = set(cycle)
    lines: list[str] = []
    done: set[Edge] = set()
    for a, b in cycle:
        if (a, b) in done:
            continue
        if a != b and (b, a) in edges:
            first, second = sorted((a, b))
            done.update({(a, b), (b, a)})
            lines.append(f"cycle: {ref[first]} ↔ {ref[second]}")
        else:
            done.add((a, b))
            lines.append(f"cycle: {ref[a]} → {ref[b]}")
    return lines


def _outside(
    key: IssueKey,
    members: frozenset[IssueKey],
    links: LinkIndex,
    issue: IssueData,
    origin: IssueKey,
) -> tuple[str, ...]:
    """Return the member's blockers outside the group, plus the count-only line."""
    lines = [
        f"blocked by {short_ref(origin, blocker)}"
        for blocker in links.open_blockers.get(key, ())
        if blocker not in members
    ]
    if has_open_blocker(issue) and not links.open_blockers.get(key):
        lines.append(COUNT_ONLY)
    return tuple(lines)


def chart_payload(  # pylint: disable=too-many-locals
    snapshot: HubSnapshot,
    anchors: Sequence[IssueKey],
    catalogue: LabelCatalogue,
    titles: Mapping[IssueKey, str] | None = None,
) -> ChartPayload | None:
    """Return the chart of the first open anchor's work group.

    Closed anchors (not in ``components``) are skipped. Returns ``None``
    when no anchor is open or the first open anchor's group has fewer than
    two ranked nodes; a later anchor's group is never used then.

    The closed sub-issues of the group's open epics follow their epic's
    subtree as done items; an uncached one takes its title from ``titles``.
    Done items stay out of ``members``, edges, cycles and steps.
    """
    titles = titles if titles is not None else {}
    links, issues = snapshot.links, snapshot.issues
    anchor = next(
        (key for key in anchors if links.components.get(key) is not None), None
    )
    if anchor is None:
        return None
    group = links.components[anchor]
    members = tuple(sorted(k for k, g in links.components.items() if g == group))
    graph = work_graph(members, links, issues)
    if len(graph.nodes) < 2:
        return None

    node_set = frozenset(graph.nodes)
    forward = {
        rank.key: rank
        for rank in rank_work(
            graph.nodes, graph.edges, lambda _: True, unit_weight, graph.extra
        )
    }
    backward = rank_work(
        graph.nodes,
        [(blocked, blocker) for blocker, blocked in graph.edges if blocker in node_set],
        lambda _: True,
    )
    step = {rank.key: int(rank.path) for rank in backward}
    path = {key: int(rank.path) for key, rank in forward.items()}
    top = max(step[key] + path[key] - 1 for key in graph.nodes)

    nested = nest_group(members, links, issues)
    spans = _spans(nested, step)
    origin = (group[0], 0)
    ref = {key: short_ref(origin, key) for key in members}
    member_set = frozenset(members)

    in_group = list(
        dict.fromkeys(
            (blocker, member.key)
            for member in nested
            for blocker in links.open_blockers.get(member.key, ())
            if blocker in member_set
        )
    )
    cycle = _cycle_edges(in_group)
    cycle_set = set(cycle)
    cycle_ends = {key for edge in cycle for key in edge}
    drawn = [
        ChartEdge(a, b, dashed=a in links.is_parent or b in links.is_parent)
        for a, b in in_group
        if (a, b) not in cycle_set
    ]
    unplaced = [
        f"{ref[edge.blocker]} blocks {ref[edge.blocked]}"
        for edge in drawn
        if spans.get(edge.blocker, (0, 0))[0] == 0
        or spans.get(edge.blocked, (0, 0))[0] == 0
    ]

    rows = {row.key: row for row in snapshot.scope_rows if row.kind == "issue"}
    order = _main_view_order(snapshot, group, members, nested)
    done = _place_done(order, issues, links, member_set)
    items = []
    for key, depth in order:
        if key in done:
            items.append(_done_item(key, depth, issues, catalogue, titles, origin))
            continue
        rank = forward.get(key)
        first, last = spans.get(key, (0, 0))
        row = rows.get(key)
        status, chip = _status_cell(row, issues[key], catalogue)
        state, reason = _row_state(row, issues[key], key, links, catalogue, origin)
        items.append(
            ChartItem(
                key=key,
                ref=ref[key],
                title=issues[key]["title"],
                url=issues[key]["url"],
                status=status,
                depth=depth,
                is_parent=key not in node_set,
                step=first,
                last_step=last,
                path=path.get(key, 0),
                slack=top - (step[key] + path[key] - 1) if key in node_set else 0,
                on_critical_path=rank is not None and rank.on_critical_path,
                in_cycle=(rank is not None and rank.in_cycle) or key in cycle_ends,
                blocks_count=rank.blocks_count if rank is not None else 0,
                outside=_outside(key, member_set, links, issues[key], origin),
                status_chip=chip,
                state=state,
                reason=reason,
                progress=(
                    progress_text(*links.progress[key]) if key in links.progress else ""
                ),
            )
        )
    return ChartPayload(
        anchor=anchor,
        group=group,
        members=members,
        items=tuple(items),
        edges=tuple(drawn),
        cycles=tuple(_cycle_lines(cycle, ref)),
        unplaced=tuple(unplaced),
        steps=top,
    )
