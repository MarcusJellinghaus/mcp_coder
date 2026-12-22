"""Link index builder: work order of the issues in each work group."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker
from mcp_coder.workflow_utils.work_order import rank_work, unit_weight

from .model import GroupKey, IssueKey, LinkIndex, WorkOrder
from .repos import RepoRegistry


def _node_order(members: Sequence[IssueKey], links: LinkIndex) -> list[IssueKey]:
    """Return the non-parent members in epic order.

    Root epics (parents that are no child of another member parent) are
    walked in key order; a sub-epic's children take the sub-epic's place in
    its parent's child order. Members outside every member epic follow, by
    key. Parents never become nodes.
    """
    member_set = frozenset(members)
    parents = sorted(key for key in members if key in links.is_parent)
    kids = {
        parent: [child for child in links.epics.get(parent, ()) if child in member_set]
        for parent in parents
    }
    nested = {child for children in kids.values() for child in children}
    seen: set[IssueKey] = set()
    nodes: list[IssueKey] = []

    def visit(key: IssueKey) -> None:
        if key in seen:
            return
        seen.add(key)
        if key in links.is_parent:
            for child in kids.get(key, ()):
                visit(child)
        else:
            nodes.append(key)

    for root in parents:
        if root not in nested:
            visit(root)
    nodes.extend(
        sorted(key for key in members if key not in links.is_parent and key not in seen)
    )
    return nodes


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
) -> WorkGraph:
    """Return the nodes, edges and count-only blocked nodes of one work group.

    Reads ``epics``, ``is_parent`` and ``open_blockers`` of ``links``; the
    work-order ranking and the dependency chart both rank this graph.
    """
    nodes = _node_order(members, links)
    edges = [
        (blocker, key) for key in nodes for blocker in links.open_blockers.get(key, ())
    ]
    extra = [
        key
        for key in nodes
        if has_open_blocker(issues[key]) and not links.open_blockers.get(key)
    ]
    return WorkGraph(tuple(nodes), tuple(edges), tuple(extra))


def build_work_order(
    links: LinkIndex,
    issues: Mapping[IssueKey, IssueData],
    catalogue: LabelCatalogue,  # pylint: disable=unused-argument
    registry: RepoRegistry,  # pylint: disable=unused-argument
) -> LinkIndex:
    """Rank the non-parent issues of each work group by work order.

    Runs after ``build_work_groups``: reads its ``components``, ``epics``,
    ``is_parent`` and ``open_blockers``. Groups with fewer than two
    non-parent issues are not ranked. A blocker outside the group, or an
    open blocker known only by the ``blocked_by_open`` count, marks its
    issue blocked.

    Returns:
        ``links`` with ``work_order`` replaced.
    """
    members_of: dict[GroupKey, list[IssueKey]] = {}
    for key, group in links.components.items():
        members_of.setdefault(group, []).append(key)
    work_order: dict[IssueKey, WorkOrder] = {}
    for members in members_of.values():
        graph = work_graph(members, links, issues)
        if len(graph.nodes) < 2:
            continue
        ranks = rank_work(
            graph.nodes, graph.edges, lambda _: True, unit_weight, graph.extra
        )
        for position, rank in enumerate(ranks, 1):
            work_order[rank.key] = WorkOrder(
                position, rank.blocks_count, rank.on_critical_path, rank.in_cycle
            )
    return dataclasses.replace(links, work_order=work_order)
