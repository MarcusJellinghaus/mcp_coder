"""Tests for hub.core.nesting: work-group members in sub-issue display order."""

from __future__ import annotations

from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import IssueKey
from mcp_coder.hub.core.nesting import NestedMember, nest_group
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_catalogue, make_registry
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

R = "owner/repo"


def nest(*items: tuple[IssueKey, IssueData]) -> list[NestedMember]:
    """Build the links and nest the work group holding the first item."""
    issues = dict(items)
    links = build_links(
        [build_work_groups, build_work_order],
        issues,
        make_catalogue(),
        make_registry("repo"),
    )
    group = links.components[items[0][0]]
    members = [key for key, other in links.components.items() if other == group]
    return nest_group(members, links, issues)


def numbers(nested: list[NestedMember]) -> list[int]:
    """Return the issue numbers in display order."""
    return [member.key[1] for member in nested]


def by_number(nested: list[NestedMember]) -> dict[int, NestedMember]:
    """Return the nested members by issue number."""
    return {member.key[1]: member for member in nested}


def test_epic_sub_epic_tasks_give_depths_parent_first() -> None:
    nested = nest(
        issue(R, 1, sub_issues=[ref(R, 2)]),
        issue(R, 2, sub_issues=[ref(R, 3), ref(R, 4)]),
        issue(R, 3),
        issue(R, 4),
    )
    assert nested == [
        NestedMember((R, 1), 0, None),
        NestedMember((R, 2), 1, (R, 1)),
        NestedMember((R, 3), 2, (R, 2)),
        NestedMember((R, 4), 2, (R, 2)),
    ]


def test_blocked_sibling_comes_after_its_blocker() -> None:
    nested = nest(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 2),
    )
    assert numbers(nested) == [10, 2, 1]


def test_parent_ranks_by_its_best_descendant() -> None:
    nested = nest(
        issue(R, 10, sub_issues=[ref(R, 3), ref(R, 5)]),
        issue(R, 5, sub_issues=[ref(R, 6), ref(R, 4)]),
        issue(R, 3),
        issue(R, 6, blocked_by=[ref(R, 4)]),
        issue(R, 4),
    )
    assert numbers(nested) == [10, 5, 4, 6, 3]
    assert by_number(nested)[3].depth == 1


def test_member_linked_only_by_blocked_by_sits_at_depth_zero() -> None:
    nested = nest(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1),
        issue(R, 2),
        issue(R, 7, blocked_by=[ref(R, 1)]),
    )
    assert sorted(numbers(nested)) == [1, 2, 7, 10]
    assert by_number(nested)[7] == NestedMember((R, 7), 0, None)


def two_parents(parent: IssueKey | None) -> list[NestedMember]:
    """Nest a group where issue 1 is listed under epics 10 and 20."""
    return nest(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 20, sub_issues=[ref(R, 1), ref(R, 3)]),
        issue(R, 1, parent=parent),
        issue(R, 2),
        issue(R, 3),
    )


def test_child_under_two_parents_follows_its_parent_field() -> None:
    nested = two_parents((R, 20))
    assert by_number(nested)[1].parent == (R, 20)
    assert sorted(numbers(nested)) == [1, 2, 3, 10, 20]


def test_child_under_two_parents_matches_parent_field_case_insensitively() -> None:
    nested = two_parents(("Owner/REPO", 20))
    assert by_number(nested)[1].parent == (R, 20)


def test_child_under_two_parents_without_parent_field_takes_smallest_key() -> None:
    nested = two_parents(None)
    assert by_number(nested)[1].parent == (R, 10)
    assert by_number(nested)[1].depth == 1


def test_parent_loop_returns_each_member_once() -> None:
    nested = nest(
        issue(R, 1, sub_issues=[ref(R, 2), ref(R, 3)]),
        issue(R, 2, sub_issues=[ref(R, 1)], parent=(R, 1)),
        issue(R, 3, parent=(R, 1)),
        issue(R, 4, blocked_by=[ref(R, 3)]),
    )
    assert sorted(numbers(nested)) == [1, 2, 3, 4]
    assert len(nested) == 4
