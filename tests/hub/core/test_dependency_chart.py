"""Tests for hub.core.dependency_chart: the chart payload of one work group."""

from __future__ import annotations

from collections.abc import Sequence

from mcp_coder.hub.core.dependency_chart import (
    ChartEdge,
    ChartItem,
    ChartPayload,
    chart_payload,
)
from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import (
    make_catalogue,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

R = "owner/repo"
OTHER = "owner/other"


def snapshot(
    *items: tuple[IssueKey, IssueData], shown: Sequence[int] = ()
) -> HubSnapshot:
    """Return a snapshot of the issues with work groups and work order built.

    ``shown`` are the numbers (repo ``R``) of the issue rows, in row order.
    """
    issues = dict(items)
    links = build_links(
        [build_work_groups, build_work_order],
        issues,
        make_catalogue(),
        make_registry("repo"),
    )
    rows = [
        make_row(key=(R, n), title=f"Issue {n}", priority=(0, "", 0, i))
        for i, n in enumerate(shown)
    ]
    return make_snapshot(issues=issues, links=links, rows=rows)


def chart(
    *items: tuple[IssueKey, IssueData],
    anchors: Sequence[IssueKey] | None = None,
    shown: Sequence[int] = (),
) -> ChartPayload:
    """Return the chart of the group holding the first item (or ``anchors``)."""
    payload = chart_payload(
        snapshot(*items, shown=shown),
        anchors if anchors is not None else [items[0][0]],
        make_catalogue(),
    )
    assert payload is not None
    return payload


def placed(payload: ChartPayload) -> list[tuple[int, int]]:
    """Return ``(number, depth)`` of the items in row order."""
    return [(item.key[1], item.depth) for item in payload.items]


def by_number(payload: ChartPayload) -> dict[int, ChartItem]:
    """Return the chart items by issue number."""
    return {item.key[1]: item for item in payload.items}


def chain_epic(*extra: tuple[IssueKey, IssueData]) -> ChartPayload:
    """Chart epic 10 over the chain 1 -> 2 -> 3 plus ``extra`` children."""
    kids = [ref(R, 1), ref(R, 2), ref(R, 3)] + [ref(key[0], key[1]) for key, _ in extra]
    return chart(
        issue(R, 10, sub_issues=kids),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
        *extra,
    )


def test_chain_in_an_epic_gives_consecutive_steps_on_the_critical_path() -> None:
    payload = chain_epic()
    items = by_number(payload)
    assert [items[n].step for n in (1, 2, 3)] == [1, 2, 3]
    assert [items[n].last_step for n in (1, 2, 3)] == [1, 2, 3]
    assert [items[n].path for n in (1, 2, 3)] == [3, 2, 1]
    assert all(items[n].on_critical_path for n in (1, 2, 3))
    assert all(items[n].slack == 0 for n in (1, 2, 3))
    assert payload.steps == 3
    assert payload.anchor == (R, 10)
    assert payload.group == (R, 10)
    assert payload.members == ((R, 1), (R, 2), (R, 3), (R, 10))
    assert items[1].blocks_count == 2
    assert payload.cycles == ()
    assert payload.unplaced == ()


def test_independent_sibling_starts_at_step_one_with_slack() -> None:
    items = by_number(chain_epic(issue(R, 4)))
    assert items[4].step == 1
    assert items[4].slack == 2
    assert not items[4].on_critical_path


def test_item_fields_follow_the_issue_and_its_status() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1, labels=["status-04:plan-review", "bug"]),
        issue(R, 2, labels=["status-zz:unknown"]),
    )
    items = by_number(payload)
    assert items[1].ref == "#1"
    assert items[1].title == "Issue 1"
    assert items[1].url == f"https://github.com/{R}/issues/1"
    assert items[1].status == "04: plan-review"
    assert items[2].status == ""
    assert items[10].is_parent
    assert items[10].depth == 0
    assert items[1].depth == 1
    assert not items[1].is_parent
    assert [item.key[1] for item in payload.items][0] == 10


def test_blocker_outside_the_group_gives_an_outside_line() -> None:
    items = by_number(
        chart(
            issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
            issue(R, 1, blocked_by=[ref(OTHER, 9)]),
            issue(R, 2),
        )
    )
    assert items[1].step == 1
    assert items[1].outside == ("blocked by #9 (owner/other)",)
    assert items[2].outside == ()


def test_count_only_blocker_gives_an_outside_line() -> None:
    items = by_number(
        chart(
            issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
            issue(R, 1, blocked_by_open=1),
            issue(R, 2),
        )
    )
    assert items[1].step == 1
    assert items[1].outside == ("blocked by an open issue (count only)",)


def test_parent_as_blocker_gives_a_dashed_edge_and_keeps_the_step() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1),
        issue(R, 2),
        issue(R, 5, blocked_by=[ref(R, 10)]),
    )
    items = by_number(payload)
    assert items[5].step == 1
    assert items[5].outside == ()
    assert payload.edges == (ChartEdge((R, 10), (R, 5), dashed=True),)
    assert payload.unplaced == ()


def test_parent_member_blocked_from_outside_gets_its_own_outside_line() -> None:
    items = by_number(
        chart(
            issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)], blocked_by=[ref(OTHER, 9)]),
            issue(R, 1),
            issue(R, 2),
        )
    )
    assert items[10].outside == ("blocked by #9 (owner/other)",)


def test_issue_with_blockers_at_steps_one_and_three_sits_at_step_four() -> None:
    items = by_number(chain_epic(issue(R, 4, blocked_by=[ref(R, 1), ref(R, 3)])))
    assert items[4].step == 4
    assert items[4].on_critical_path


def test_summary_spans_cover_their_own_descendants() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 20), ref(R, 30)]),
        issue(R, 20, sub_issues=[ref(R, 2), ref(R, 3)]),
        issue(R, 30, sub_issues=[ref(R, 7, state="closed")]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
    )
    items = by_number(payload)
    assert (items[10].step, items[10].last_step) == (1, 3)
    assert (items[20].step, items[20].last_step) == (2, 3)
    assert (items[30].step, items[30].last_step) == (0, 0)
    assert items[10].path == 0
    assert items[10].slack == 0


def test_two_issue_cycle_is_listed_not_drawn() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3)]),
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3),
    )
    items = by_number(payload)
    assert items[1].in_cycle and items[2].in_cycle
    assert not items[3].in_cycle
    assert (items[1].step, items[2].step) == (1, 1)
    assert payload.edges == ()
    assert payload.cycles == ("cycle: #1 ↔ #2",)


def test_loop_through_a_parent_is_listed_not_drawn() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)], blocked_by=[ref(R, 1)]),
        issue(R, 1, blocked_by=[ref(R, 10)]),
        issue(R, 2),
    )
    items = by_number(payload)
    assert payload.cycles == ("cycle: #1 ↔ #10",)
    assert payload.edges == ()
    assert items[1].in_cycle and items[10].in_cycle
    assert items[1].step == 1


def test_one_way_cycle_edge_uses_an_arrow() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3)]),
        issue(R, 1, blocked_by=[ref(R, 3)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
    )
    assert sorted(payload.cycles) == [
        "cycle: #1 → #2",
        "cycle: #2 → #3",
        "cycle: #3 → #1",
    ]
    assert payload.edges == ()


def test_edge_from_a_parent_without_a_bar_is_unplaced() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 7, state="closed")]),
        issue(R, 1, blocked_by=[ref(R, 10)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    items = by_number(payload)
    assert items[10].step == 0
    assert ChartEdge((R, 10), (R, 1), dashed=True) in payload.edges
    assert payload.unplaced == ("#10 blocks #1",)


def test_every_solid_in_group_blocker_link_is_one_edge() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3), ref(R, 4)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 1)]),
        issue(R, 4, blocked_by=[ref(R, 1)]),
    )
    assert sorted(payload.edges, key=lambda edge: edge.blocked) == [
        ChartEdge((R, 1), (R, n), dashed=False) for n in (2, 3, 4)
    ]
    assert by_number(payload)[1].blocks_count == 3


def test_member_of_another_repo_shows_its_repo_in_the_ref() -> None:
    items = by_number(
        chart(
            issue(R, 10, sub_issues=[ref(R, 1), ref(OTHER, 9)]),
            issue(R, 1),
            issue(OTHER, 9, blocked_by=[ref(R, 1)]),
        )
    )
    assert items[9].ref == "#9 (owner/other)"
    assert items[1].ref == "#1"


def two_groups() -> HubSnapshot:
    """Return a snapshot with a chartable group (1, 2) and a single issue 5."""
    return snapshot(
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 5),
        issue(R, 6, state="closed"),
    )


def test_closed_first_anchor_falls_through_to_the_next() -> None:
    payload = chart_payload(two_groups(), [(R, 6), (R, 2)], make_catalogue())
    assert payload is not None
    assert payload.anchor == (R, 2)
    assert payload.group == (R, 1)


def test_open_anchor_of_an_unchartable_group_gives_none() -> None:
    assert chart_payload(two_groups(), [(R, 5), (R, 2)], make_catalogue()) is None


def test_all_anchors_closed_or_none_give_none() -> None:
    assert chart_payload(two_groups(), [(R, 6), (R, 99)], make_catalogue()) is None
    assert chart_payload(two_groups(), [], make_catalogue()) is None


def test_equal_snapshots_give_equal_payloads() -> None:
    first = chart_payload(two_groups(), [(R, 1)], make_catalogue())
    second = chart_payload(two_groups(), [(R, 1)], make_catalogue())
    assert first is not None
    assert first == second


def epic_with_side_issue() -> list[tuple[IssueKey, IssueData]]:
    """Epic 10 over the chain 1 -> 2 -> 3; issue 5 joins only by a blocker link on 3."""
    return [
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
        issue(R, 5, blocked_by=[ref(R, 3)]),
    ]


def test_without_rows_the_header_subtree_comes_first_and_top_members_sit_under_it() -> (
    None
):
    payload = chart(*epic_with_side_issue())
    assert placed(payload) == [(10, 0), (1, 1), (2, 1), (3, 1), (5, 1)]


def test_chain_without_epic_puts_the_other_member_under_the_head() -> None:
    payload = chart_payload(two_groups(), [(R, 1)], make_catalogue())
    assert payload is not None
    assert placed(payload) == [(1, 0), (2, 1)]


def test_siblings_with_equal_rank_follow_the_row_order() -> None:
    items = [
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 30), ref(R, 40)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 30, sub_issues=[ref(R, 7, state="closed")]),
        issue(R, 40, sub_issues=[ref(R, 8, state="closed")]),
    ]
    assert [n for n, _ in placed(chart(*items))] == [10, 1, 2, 30, 40]
    payload = chart(*items, shown=[10, 1, 2, 40, 30])
    assert placed(payload) == [(10, 0), (1, 1), (2, 1), (40, 1), (30, 1)]


def test_shown_epic_takes_the_other_top_level_members_as_children() -> None:
    payload = chart(*epic_with_side_issue(), shown=[10, 1, 2, 3, 5])
    assert placed(payload)[0] == (10, 0)
    assert by_number(payload)[5].depth == 1
    assert by_number(payload)[1].depth == 1


def test_member_not_shown_follows_its_parent_subtree() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 20)]),
        issue(R, 20, sub_issues=[ref(R, 2), ref(R, 3)]),
        issue(R, 1),
        issue(R, 2),
        issue(R, 3),
        shown=[10, 1, 20, 3],
    )
    assert placed(payload) == [(10, 0), (1, 1), (20, 1), (3, 2), (2, 2)]


def test_label_only_parent_still_gets_its_row() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        shown=[1, 2],
    )
    assert placed(payload) == [(10, 0), (1, 1), (2, 1)]


def test_spans_come_from_the_sub_issue_nesting_whatever_is_shown() -> None:
    items = [
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 20)]),
        issue(R, 20, sub_issues=[ref(R, 2), ref(R, 3)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
    ]
    hidden = by_number(chart(*items))
    shown = by_number(chart(*items, shown=[3, 1]))
    for number in (10, 20):
        assert (shown[number].step, shown[number].last_step) == (
            hidden[number].step,
            hidden[number].last_step,
        )
    assert (shown[10].step, shown[10].last_step) == (1, 3)
    assert (shown[20].step, shown[20].last_step) == (2, 3)


def test_member_depth_is_the_same_shown_or_not() -> None:
    items = epic_with_side_issue()
    both = chart(*items, shown=[10, 1, 2, 3, 5])
    epic_only = chart(*items, shown=[10, 1, 2, 3])
    none = chart(*items)
    assert by_number(both)[5].depth == 1
    assert placed(epic_only) == [(10, 0), (1, 1), (2, 1), (3, 1), (5, 1)]
    assert by_number(none)[5].depth == 1
