"""Tests for hub.core.groups: the flat and the work-group grouper."""

from __future__ import annotations

from mcp_coder.hub.core.groups import GROUPER, FlatGrouper, WorkGroupGrouper
from mcp_coder.hub.core.model import GroupKey, IssueKey, LinkIndex, RowView
from tests.hub.conftest import DEFAULT_REPO, make_issue, make_row

EPIC: IssueKey = (DEFAULT_REPO, 10)
CHILD_A: IssueKey = (DEFAULT_REPO, 11)
CHILD_B: IssueKey = (DEFAULT_REPO, 12)


def _row(key: IssueKey) -> RowView:
    return make_row(key=key, title=f"Issue {key[1]}")


def _epic_links() -> LinkIndex:
    """Epic 10 with children 11 and 12, one of three children done."""
    return LinkIndex(
        components={EPIC: EPIC, CHILD_A: EPIC, CHILD_B: EPIC},
        headers={EPIC: EPIC},
        epics={EPIC: (CHILD_A, CHILD_B)},
        is_parent=frozenset({EPIC}),
        progress={EPIC: (1, 3)},
    )


def test_flat_grouper_one_node_per_row_in_order() -> None:
    rows = [
        make_row(key=("owner/repo", 7), title="Seven"),
        make_row(key=("owner/other", 2), title="Two"),
    ]
    nodes = FlatGrouper().group(rows, LinkIndex(), {})
    assert [node.key for node in nodes] == [("owner/repo", 7), ("owner/other", 2)]
    assert [node.label for node in nodes] == ["Seven", "Two"]
    assert [node.row for node in nodes] == rows
    assert all(node.children == [] for node in nodes)
    assert all(node.summary is None for node in nodes)


def test_flat_grouper_empty() -> None:
    assert not FlatGrouper().group([], LinkIndex(), {})


def test_registered_grouper_is_work_group() -> None:
    assert isinstance(GROUPER, WorkGroupGrouper)


def test_work_group_epic_row_heads_its_children() -> None:
    rows = [_row(CHILD_B), _row(EPIC), _row(CHILD_A)]
    nodes = WorkGroupGrouper().group(rows, _epic_links(), {})
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == EPIC
    assert node.row is rows[1]
    assert node.label == "Issue 10"
    assert node.children == [rows[0], rows[2]]
    assert node.summary == "(1/3)"


def test_work_group_header_not_a_row_gives_label_only_node() -> None:
    rows = [_row(CHILD_A), _row(CHILD_B)]
    issues = {EPIC: make_issue(10, title="The epic")}
    nodes = WorkGroupGrouper().group(rows, _epic_links(), issues)
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == EPIC
    assert node.row is None
    assert node.label == "#10 The epic"
    assert node.children == rows
    assert node.summary == "(1/3)"


def test_work_group_header_not_cached_labels_by_number() -> None:
    rows = [_row(CHILD_A), _row(CHILD_B)]
    nodes = WorkGroupGrouper().group(rows, _epic_links(), {})
    assert nodes[0].label == "#10"
    assert nodes[0].row is None


def test_work_group_no_header_gives_linked_issues_label() -> None:
    first: IssueKey = (DEFAULT_REPO, 3)
    second: IssueKey = (DEFAULT_REPO, 4)
    links = LinkIndex(
        components={first: first, second: first},
        headers={first: None},
    )
    rows = [_row(second), _row(first)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == first
    assert node.row is None
    assert node.label == "linked issues"
    assert node.children == rows
    assert node.summary is None


def test_work_group_header_child_keeps_group_key() -> None:
    blocker: IssueKey = (DEFAULT_REPO, 5)
    header: IssueKey = (DEFAULT_REPO, 9)
    group_key: GroupKey = blocker
    links = LinkIndex(
        components={blocker: group_key, header: group_key},
        headers={group_key: header},
    )
    rows = [_row(blocker), _row(header)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == group_key
    assert node.row is not None
    assert node.row.key == header
    assert node.children == [rows[0]]


def test_work_group_order_follows_best_member() -> None:
    other: IssueKey = (DEFAULT_REPO, 20)
    other_child: IssueKey = (DEFAULT_REPO, 21)
    links = LinkIndex(
        components={
            EPIC: EPIC,
            CHILD_A: EPIC,
            CHILD_B: EPIC,
            other: other,
            other_child: other,
        },
        headers={EPIC: EPIC, other: other},
    )
    rows = [_row(other_child), _row(CHILD_A), _row(other), _row(EPIC)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert [node.key for node in nodes] == [other, EPIC]
    assert nodes[0].row is rows[2]
    assert nodes[0].children == [rows[0]]
    assert nodes[1].row is rows[3]
    assert nodes[1].children == [rows[1]]


def test_work_group_standalone_rows_are_plain_nodes() -> None:
    first: IssueKey = (DEFAULT_REPO, 1)
    second: IssueKey = (DEFAULT_REPO, 2)
    outside: IssueKey = (DEFAULT_REPO, 99)
    links = LinkIndex(
        components={first: first, second: second},
        headers={first: first, second: second},
    )
    rows = [_row(second), _row(outside), _row(first)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert [node.key for node in nodes] == [second, outside, first]
    assert [node.row for node in nodes] == rows
    assert [node.label for node in nodes] == ["Issue 2", "Issue 99", "Issue 1"]
    assert all(node.children == [] for node in nodes)
    assert all(node.summary is None for node in nodes)


def test_work_group_filtered_member_leaves_the_rest() -> None:
    rows = [_row(EPIC), _row(CHILD_B)]
    nodes = WorkGroupGrouper().group(rows, _epic_links(), {})
    assert len(nodes) == 1
    assert nodes[0].row is rows[0]
    assert nodes[0].children == [rows[1]]


def test_work_group_all_members_filtered_gives_no_node() -> None:
    standalone: IssueKey = (DEFAULT_REPO, 1)
    links = LinkIndex(
        components={**_epic_links().components, standalone: standalone},
        headers={EPIC: EPIC, standalone: standalone},
    )
    rows = [_row(standalone)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert [node.key for node in nodes] == [standalone]


def test_work_group_lone_epic_keeps_its_summary() -> None:
    rows = [_row(EPIC)]
    nodes = WorkGroupGrouper().group(rows, _epic_links(), {})
    assert len(nodes) == 1
    assert nodes[0].row is rows[0]
    assert nodes[0].children == []
    assert nodes[0].summary == "(1/3)"


def test_work_group_empty() -> None:
    assert not WorkGroupGrouper().group([], LinkIndex(), {})
