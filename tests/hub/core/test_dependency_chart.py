"""Tests for hub.core.dependency_chart: the chart payload of one work group."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import pytest

from mcp_coder.hub.core.dependency_chart import (
    ChartEdge,
    ChartItem,
    ChartPayload,
    ChartState,
    _state,
    chart_payload,
)
from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import Attention, HubSnapshot, IssueKey, RowView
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
    *items: tuple[IssueKey, IssueData],
    shown: Sequence[int] = (),
    rows: Sequence[RowView] = (),
) -> HubSnapshot:
    """Return a snapshot of the issues with work groups and work order built.

    ``shown`` are the numbers (repo ``R``) of plain issue rows, in row order;
    ``rows`` are further rows listed after them.
    """
    issues = dict(items)
    links = build_links(
        [build_work_groups, build_work_order],
        issues,
        make_catalogue(),
        make_registry("repo"),
    )
    plain = [
        make_row(key=(R, n), title=f"Issue {n}", priority=(0, "", 0, i))
        for i, n in enumerate(shown)
    ]
    return make_snapshot(issues=issues, links=links, rows=[*plain, *rows])


def chart(
    *items: tuple[IssueKey, IssueData],
    anchors: Sequence[IssueKey] | None = None,
    shown: Sequence[int] = (),
    rows: Sequence[RowView] = (),
    titles: Mapping[IssueKey, str] | None = None,
) -> ChartPayload:
    """Return the chart of the group holding the first item (or ``anchors``)."""
    payload = chart_payload(
        snapshot(*items, shown=shown, rows=rows),
        anchors if anchors is not None else [items[0][0]],
        make_catalogue(),
        titles,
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
    assert items[1].status == "04:plan-review"
    assert items[1].status_chip == "#3b82f6"
    assert items[2].status == "?"
    assert items[2].status_chip is None
    assert items[10].status == ""
    assert items[10].status_chip is None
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
    assert [n for n, _ in placed(chart(*items))] == [10, 1, 2, 30, 7, 40, 8]
    payload = chart(*items, shown=[10, 1, 2, 40, 30])
    assert placed(payload) == [
        (10, 0),
        (1, 1),
        (2, 1),
        (40, 1),
        (8, 2),
        (30, 1),
        (7, 2),
    ]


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


def epic_of_two(*labels: str) -> list[tuple[IssueKey, IssueData]]:
    """Epic 10 over issues 1 (with ``labels``) and 2."""
    return [
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1, labels=list(labels)),
        issue(R, 2),
    ]


def test_member_with_a_row_takes_the_row_status_cell() -> None:
    catalogue = make_catalogue()
    row = make_row(key=(R, 1), status=catalogue.status("status-03:planning"))
    items = by_number(chart(*epic_of_two("status-04:plan-review"), rows=[row]))
    assert items[1].status == "03:planning"
    assert items[1].status_chip == "#a7f3d0"


def test_ignore_status_label_gives_its_name_and_colour() -> None:
    items = by_number(chart(*epic_of_two("Epic")))
    assert items[1].status == "Epic"
    assert items[1].status_chip == "#d4c5f9"


@pytest.mark.parametrize(
    ("attention", "status", "held", "assigned", "expected"),
    [
        (Attention.RED, None, False, False, "error"),
        (Attention.DARK_RED, None, False, False, "error"),
        (Attention.NONE, "status-06f:implementing-failed", False, False, "error"),
        (Attention.YELLOW, None, False, False, "attention"),
        (Attention.NONE, None, True, False, "waiting"),
        (Attention.NONE, "status-01:created", False, False, "waiting"),
        (
            Attention.NONE,
            "status-01b:analysed-awaiting-blocker",
            False,
            False,
            "waiting",
        ),
        (Attention.NONE, "status-02:awaiting-planning", False, False, "waiting"),
        (Attention.NONE, "status-03:planning", False, False, "progress"),
        (Attention.NONE, "status-04:plan-review", False, True, "progress"),
        (Attention.NONE, "status-04:plan-review", False, False, "other"),
        (Attention.NONE, None, False, False, "other"),
        # precedence pairs
        (Attention.RED, "status-02:awaiting-planning", True, False, "error"),
        (Attention.YELLOW, "status-03:planning", False, False, "attention"),
        (Attention.NONE, "status-03:planning", True, False, "waiting"),
    ],
)
def test_state_follows_the_precedence_table(
    attention: Attention,
    status: str | None,
    held: bool,
    assigned: bool,
    expected: ChartState,
) -> None:
    info = make_catalogue().status(status) if status is not None else None
    assert _state(attention, info, held, assigned) == expected


def test_open_blocker_gives_a_waiting_reason() -> None:
    items = by_number(chain_epic())
    assert (items[2].state, items[2].reason) == ("waiting", "waiting for #1")
    assert (items[1].state, items[1].reason) == ("other", "")


def test_row_with_attention_reasons_gives_the_first_reason() -> None:
    row = make_row(
        key=(R, 1), attention=Attention.RED, attention_reasons=("CI failing", "stale")
    )
    items = by_number(chart(*epic_of_two(), rows=[row]))
    assert (items[1].state, items[1].reason) == ("error", "CI failing")


def test_human_step_assigned_to_me_gives_your_turn() -> None:
    catalogue = make_catalogue()
    row = make_row(
        key=(R, 1), status=catalogue.status("status-04:plan-review"), assignment="me"
    )
    items = by_number(chart(*epic_of_two("status-04:plan-review"), rows=[row]))
    assert (items[1].state, items[1].reason) == ("progress", "your turn")


def test_parent_with_progress_gets_its_counter() -> None:
    items = by_number(
        chart(
            issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 7, state="closed")]),
            issue(R, 1),
            issue(R, 2),
        )
    )
    assert items[10].progress == "(1/3)"
    assert items[1].progress == ""


@pytest.mark.parametrize(
    "status", ["status-03:planning", "status-06f:implementing-failed", "status-zz:x"]
)
def test_ignore_status_label_hides_the_status_label_without_a_row(status: str) -> None:
    items = by_number(chart(*epic_of_two("Epic", status)))
    assert items[1].status == "Epic"
    assert items[1].status_chip == "#d4c5f9"
    assert items[1].state == "waiting"
    assert items[1].reason == ""


def epic_with_done_children(
    *extra: tuple[IssueKey, IssueData],
) -> list[tuple[IssueKey, IssueData]]:
    """Epic 10 over open issues 1, 2 and closed sub-issues 7, 5 (in that order)."""
    return [
        issue(
            R,
            10,
            sub_issues=[
                ref(R, 1),
                ref(R, 2),
                ref(R, 7, state="closed"),
                ref(R, 5, state="closed"),
            ],
        ),
        issue(R, 1),
        issue(R, 2),
        *extra,
    ]


def test_closed_sub_issues_follow_the_open_children_as_done_items() -> None:
    payload = chart(*epic_with_done_children())
    assert placed(payload) == [(10, 0), (1, 1), (2, 1), (5, 1), (7, 1)]
    items = by_number(payload)
    for number in (5, 7):
        item = items[number]
        assert item.done
        assert item.state == "done"
        assert (item.step, item.last_step, item.path, item.slack) == (0, 0, 0, 0)
        assert not item.is_parent
        assert not item.on_critical_path and not item.in_cycle
        assert item.blocks_count == 0
        assert item.outside == ()
        assert (item.reason, item.progress) == ("", "")
        assert item.ref == f"#{number}"
        assert item.url == f"https://github.com/{R}/issues/{number}"
    assert payload.members == ((R, 1), (R, 2), (R, 10))
    assert not items[1].done


def test_done_item_title_and_status_come_from_the_cache_else_the_title_map() -> None:
    cached = issue(R, 7, state="closed", labels=["status-04:plan-review"])
    items = by_number(chart(*epic_with_done_children(cached), titles={(R, 5): "Five"}))
    assert items[7].title == "Issue 7"
    assert (items[7].status, items[7].status_chip) == ("04:plan-review", "#3b82f6")
    assert items[5].title == "Five"
    assert (items[5].status, items[5].status_chip) == ("", None)
    untitled = by_number(chart(*epic_with_done_children()))
    assert untitled[5].title == ""


def test_epic_without_sub_issues_gives_no_done_items() -> None:
    payload = chart(
        issue(R, 1, parent=(R, 10)),
        issue(R, 2, parent=(R, 10), blocked_by=[ref(R, 1)]),
        issue(R, 10),
    )
    assert by_number(payload)[10].is_parent
    assert not any(item.done for item in payload.items)


def test_done_child_does_not_change_steps_slack_or_critical_path() -> None:
    base = chain_epic()
    payload = chart(
        issue(
            R,
            10,
            sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3), ref(R, 7, state="closed")],
        ),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
        issue(R, 7, state="closed", blocked_by=[ref(R, 3)]),
    )
    assert payload.steps == base.steps
    assert payload.edges == base.edges
    assert payload.members == base.members
    old, new = by_number(base), by_number(payload)
    for number in (1, 2, 3, 10):
        assert (new[number].step, new[number].last_step) == (
            old[number].step,
            old[number].last_step,
        )
        assert new[number].slack == old[number].slack
        assert new[number].on_critical_path == old[number].on_critical_path
        assert new[number].blocks_count == old[number].blocks_count
    assert new[7].done


def test_child_of_two_epics_is_done_under_the_first_epic_in_row_order() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 20), ref(R, 7, state="closed")]),
        issue(R, 20, sub_issues=[ref(R, 2), ref(R, 7, state="closed")]),
        issue(R, 1),
        issue(R, 2),
    )
    assert [number for number, _ in placed(payload)].count(7) == 1
    assert placed(payload)[-1] == (7, 1)
