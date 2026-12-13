"""Tests for hub.core.links_work_order: the work-order builder."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import (
    _node_order,
    build_work_order,
    work_graph,
)
from mcp_coder.hub.core.model import IssueKey, LinkIndex, WorkOrder
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_catalogue, make_registry
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

R = "owner/repo"
OTH = "owner/other"


def build(*items: tuple[IssueKey, IssueData]) -> LinkIndex:
    """Run the work-group and work-order builders over the issues."""
    return build_links(
        [build_work_groups, build_work_order],
        dict(items),
        make_catalogue(),
        make_registry("repo", "other"),
    )


def positions(links: LinkIndex) -> list[int]:
    """Return the issue numbers in work-order position order."""
    return [
        key[1]
        for key, _ in sorted(links.work_order.items(), key=lambda kv: kv[1].position)
    ]


def test_epic_chain() -> None:
    links = build(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
    )
    assert links.work_order == {
        (R, 1): WorkOrder(1, 2, True, False),
        (R, 2): WorkOrder(2, 1, True, False),
        (R, 3): WorkOrder(3, 0, True, False),
    }


def test_two_epics_joined_by_cross_epic_blocker_rank_together() -> None:
    links = build(
        issue(R, 5, sub_issues=[ref(R, 1), ref(R, 4)]),
        issue(R, 3, sub_issues=[ref(R, 2), ref(R, 6)]),
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 4),
        issue(R, 2),
        issue(R, 6),
    )
    assert positions(links) == [2, 6, 4, 1]
    assert links.work_order[(R, 2)].blocks_count == 1


def test_blocker_outside_the_epic_ranks_child_after_siblings() -> None:
    links = build(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1, blocked_by=[ref(OTH, 9)]),
        issue(R, 2),
    )
    assert positions(links) == [2, 1]
    assert links.work_order[(R, 1)].blocks_count == 0


@pytest.mark.parametrize(
    "items",
    [
        pytest.param(
            (issue(R, 1, blocked_by=[ref(R, 7, "closed")]),), id="ref-state-closed"
        ),
        pytest.param(
            (
                issue(R, 1, blocked_by=[ref(R, 8, "open")], blocked_by_open=0),
                issue(R, 8, state="closed"),
            ),
            id="cached-closed",
        ),
    ],
)
def test_closed_blocker_holds_nothing(
    items: tuple[tuple[IssueKey, IssueData], ...],
) -> None:
    links = build(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        *items,
        issue(R, 2),
    )
    assert positions(links) == [1, 2]


def test_two_cycle() -> None:
    links = build(
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    assert links.work_order == {
        (R, 1): WorkOrder(1, 0, False, True),
        (R, 2): WorkOrder(2, 0, False, True),
    }


@pytest.mark.parametrize(
    "items",
    [
        pytest.param(
            (issue(R, 10, sub_issues=[ref(R, 1)]), issue(R, 1)), id="lone-child"
        ),
        pytest.param((issue(R, 1),), id="single-issue"),
    ],
)
def test_groups_below_two_nodes_are_not_ranked(
    items: tuple[tuple[IssueKey, IssueData], ...],
) -> None:
    assert not build(*items).work_order


def test_open_blocker_count_without_refs_ranks_as_blocked() -> None:
    links = build(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1, blocked_by_open=1),
        issue(R, 2),
    )
    assert positions(links) == [2, 1]


def test_node_order_expands_sub_epics_in_place_then_appends_by_key() -> None:
    links = build(
        issue(R, 1, sub_issues=[ref(R, 4), ref(R, 2), ref(R, 3)]),
        issue(R, 2, sub_issues=[ref(R, 6), ref(R, 5)]),
        issue(R, 3),
        issue(R, 4),
        issue(R, 5),
        issue(R, 6),
        issue(R, 8, blocked_by=[ref(R, 3)]),
        issue(R, 7, blocked_by=[ref(R, 3)]),
    )
    members = [key for key, group in links.components.items() if group == (R, 1)]
    assert len(members) == 8
    assert _node_order(members, links) == [
        (R, 4),
        (R, 6),
        (R, 5),
        (R, 3),
        (R, 7),
        (R, 8),
    ]
    assert (R, 1) not in links.work_order
    assert (R, 2) not in links.work_order


def group_members(links: LinkIndex, key: IssueKey) -> list[IssueKey]:
    """Return every member of the work group holding ``key``."""
    group = links.components[key]
    return [member for member, other in links.components.items() if other == group]


def test_work_graph_nodes_edges_and_outside_blocker() -> None:
    items = (
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(OTH, 9)]),
    )
    links = build(*items)
    graph = work_graph(group_members(links, (R, 1)), links, dict(items))
    assert graph.nodes == ((R, 1), (R, 2), (R, 3))
    assert ((R, 1), (R, 2)) in graph.edges
    assert ((OTH, 9), (R, 3)) in graph.edges
    assert (R, 10) not in graph.nodes
    assert not graph.extra


def test_work_graph_lists_count_only_blocked_issue_in_extra() -> None:
    items = (
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1, blocked_by_open=1),
        issue(R, 2),
    )
    links = build(*items)
    graph = work_graph(group_members(links, (R, 1)), links, dict(items))
    assert graph.extra == ((R, 1),)
    assert not graph.edges
