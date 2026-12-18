"""Tests for hub.core.chart_layout: chart geometry, hit-testing and colour roles."""

from __future__ import annotations

from dataclasses import replace
from itertools import pairwise

import pytest

from mcp_coder.hub.core.chart_layout import (
    BAR_FRACTION,
    ChartLayout,
    ChartMetrics,
    ItemBox,
    Rect,
    colour_role,
    item_at,
    layout_chart,
)
from mcp_coder.hub.core.dependency_chart import (
    ChartEdge,
    ChartItem,
    ChartPayload,
    chart_payload,
)
from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import IssueKey
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_catalogue, make_registry, make_snapshot
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

R = "owner/repo"

METRICS = ChartMetrics(
    row_height=20.0,
    step_width=100.0,
    label_width=200.0,
    header_height=30.0,
    indent=10.0,
)


def chart(*items: tuple[IssueKey, IssueData]) -> ChartPayload:
    """Return the chart payload of the group holding the first item."""
    issues = dict(items)
    links = build_links(
        [build_work_groups, build_work_order],
        issues,
        make_catalogue(),
        make_registry("repo"),
    )
    payload = chart_payload(
        make_snapshot(issues=issues, links=links), [items[0][0]], make_catalogue()
    )
    assert payload is not None
    return payload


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


def boxes_by_number(layout: ChartLayout) -> dict[int, ItemBox]:
    """Return the layout's boxes by issue number."""
    return {box.key[1]: box for box in layout.boxes}


def bar(box: ItemBox) -> Rect:
    """Return the box's bar, asserting it has one."""
    assert box.bar is not None
    return box.bar


def test_bar_x_follows_the_step_and_row_y_follows_the_order() -> None:
    payload = chain_epic()
    layout = layout_chart(payload, METRICS)
    boxes = boxes_by_number(layout)
    assert bar(boxes[1]).x == 200.0
    assert bar(boxes[2]).x == 300.0
    assert bar(boxes[3]).x == 400.0
    assert bar(boxes[1]).w == pytest.approx(100.0 * BAR_FRACTION)
    assert [box.key for box in layout.boxes] == [item.key for item in payload.items]
    for index, box in enumerate(layout.boxes):
        row_top = 30.0 + index * 20.0
        assert box.label.y == row_top
        assert row_top <= bar(box).y < bar(box).y + bar(box).h <= row_top + 20.0


def test_summary_bar_spans_its_steps_and_is_thinner() -> None:
    boxes = boxes_by_number(layout_chart(chain_epic(), METRICS))
    summary = bar(boxes[10])
    assert boxes[10].summary
    assert not boxes[1].summary
    assert summary.x == 200.0
    assert summary.w == pytest.approx(2 * 100.0 + 100.0 * BAR_FRACTION)
    assert summary.h < bar(boxes[1]).h


def test_parent_without_a_span_has_no_bar() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 7, state="closed")]),
        issue(R, 1, blocked_by=[ref(R, 10)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    boxes = boxes_by_number(layout_chart(payload, METRICS))
    assert boxes[10].bar is None
    assert boxes[10].summary


def test_label_x_grows_by_indent_per_depth() -> None:
    payload = chain_epic()
    boxes = boxes_by_number(layout_chart(payload, METRICS))
    assert boxes[10].label.x == 0.0
    assert boxes[1].label.x == 10.0
    assert boxes[1].label.x + boxes[1].label.w <= 200.0


def test_issue_blocking_three_gets_three_arrows_from_right_to_left_edges() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3), ref(R, 4)]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 1)]),
        issue(R, 4, blocked_by=[ref(R, 1)]),
    )
    layout = layout_chart(payload, METRICS)
    boxes = boxes_by_number(layout)
    assert len(layout.arrows) == 3
    source = bar(boxes[1])
    targets = {
        (bar(boxes[n]).x, bar(boxes[n]).y + bar(boxes[n]).h / 2) for n in (2, 3, 4)
    }
    for arrow in layout.arrows:
        assert not arrow.dashed
        assert arrow.points[0] == (source.x + source.w, source.y + source.h / 2)
        assert arrow.points[-1] in targets
        assert len(arrow.points) == 4
    assert {arrow.points[-1] for arrow in layout.arrows} == targets


def test_arrow_elbow_sits_in_the_gap_after_the_blocker_bar() -> None:
    payload = chain_epic()
    layout = layout_chart(payload, METRICS)
    boxes = boxes_by_number(layout)
    first = next(a for a in layout.arrows if a.points[-1][0] == bar(boxes[2]).x)
    (x1, y1), (xm, ym1), (xm2, ym2), (x2, y2) = first.points
    assert xm == xm2 == pytest.approx(x1 + 100.0 * (1 - BAR_FRACTION) / 2)
    assert ym1 == y1
    assert ym2 == y2
    assert x1 < xm < x2


def test_dashed_flag_is_carried_over() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1),
        issue(R, 2),
        issue(R, 5, blocked_by=[ref(R, 10)]),
    )
    layout = layout_chart(payload, METRICS)
    assert len(layout.arrows) == 1
    assert layout.arrows[0].dashed


def crosses(start: tuple[float, float], end: tuple[float, float], rect: Rect) -> bool:
    """Return whether the axis-aligned segment passes through ``rect``'s interior."""
    (xa, ya), (xb, yb) = start, end
    x_low, x_high = min(xa, xb), max(xa, xb)
    y_low, y_high = min(ya, yb), max(ya, yb)
    return (
        x_low < rect.x + rect.w
        and x_high > rect.x
        and y_low < rect.y + rect.h
        and y_high > rect.y
    )


def assert_enters_from_the_left(
    points: tuple[tuple[float, float], ...], target: Rect
) -> None:
    """Assert the arrow ends at the target's left-middle, coming from outside it."""
    assert points[-1] == (target.x, target.y + target.h / 2)
    before = points[-2]
    assert before[0] < target.x
    assert before[1] == points[-1][1]
    for start, end in pairwise(points):
        assert not crosses(start, end, target)


def test_arrow_from_a_parent_span_past_the_target_enters_from_the_left() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2)]),
        issue(R, 1),
        issue(R, 2),
        issue(R, 5, blocked_by=[ref(R, 10)]),
    )
    layout = layout_chart(payload, METRICS)
    boxes = boxes_by_number(layout)
    source, target = bar(boxes[10]), bar(boxes[5])
    assert source.x + source.w > target.x
    (arrow,) = layout.arrows
    assert arrow.dashed
    assert arrow.points[0] == (source.x + source.w, source.y + source.h / 2)
    assert_enters_from_the_left(arrow.points, target)
    for start, end in pairwise(arrow.points):
        assert not crosses(start, end, source)


@pytest.mark.parametrize("target_first", [False, True], ids=["below", "above"])
def test_arrow_from_a_bar_ending_after_the_target_start_avoids_both_bars(
    target_first: bool,
) -> None:
    parent = node(key=(R, 10), ref="#10", is_parent=True, step=1, last_step=2)
    target = node(key=(R, 5), ref="#5", step=2, last_step=2)
    items = (target, parent) if target_first else (parent, target)
    payload = ChartPayload(
        anchor=(R, 5),
        group=(R, 10),
        members=((R, 5), (R, 10)),
        items=items,
        edges=(ChartEdge((R, 10), (R, 5), dashed=True),),
        cycles=(),
        unplaced=(),
        steps=2,
    )
    layout = layout_chart(payload, METRICS)
    boxes = boxes_by_number(layout)
    source_bar, target_bar = bar(boxes[10]), bar(boxes[5])
    (arrow,) = layout.arrows
    assert_enters_from_the_left(arrow.points, target_bar)
    for start, end in pairwise(arrow.points):
        assert not crosses(start, end, source_bar)


def test_cycle_members_get_no_arrow() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3)]),
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3),
    )
    assert layout_chart(payload, METRICS).arrows == ()


def test_edge_from_a_parent_without_a_bar_gets_no_arrow_but_is_unplaced() -> None:
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 7, state="closed")]),
        issue(R, 1, blocked_by=[ref(R, 10)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    layout = layout_chart(payload, METRICS)
    assert len(layout.arrows) == 1
    assert not layout.arrows[0].dashed
    assert payload.unplaced == ("#10 blocks #1",)


def node(**changes: object) -> ChartItem:
    """Return a node item off the critical path with no slack, with ``changes``."""
    base = ChartItem(
        key=(R, 1),
        ref="#1",
        title="Issue 1",
        url=f"https://github.com/{R}/issues/1",
        status="",
        depth=0,
        is_parent=False,
        step=1,
        last_step=1,
        path=1,
        slack=0,
        on_critical_path=False,
        in_cycle=False,
        blocks_count=0,
        outside=(),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


STATES = ("progress", "waiting", "error", "attention", "done", "other")


@pytest.mark.parametrize("state", STATES)
def test_colour_role_of_a_node_is_its_state(state: str) -> None:
    assert colour_role(node(state=state)) == state


@pytest.mark.parametrize("state", STATES)
def test_colour_role_of_a_parent_is_summary(state: str) -> None:
    assert colour_role(node(is_parent=True, state=state)) == "summary"


@pytest.mark.parametrize("state", STATES)
def test_critical_path_does_not_change_the_colour_role(state: str) -> None:
    item = node(state=state)
    assert colour_role(replace(item, on_critical_path=True, slack=2)) == state
    assert colour_role(replace(item, in_cycle=True)) == state


def test_colour_role_of_a_chain_epic() -> None:
    payload = chain_epic(issue(R, 4))
    roles = {item.key[1]: colour_role(item) for item in payload.items}
    assert roles == {
        10: "summary",
        1: "other",
        2: "waiting",
        3: "waiting",
        4: "other",
    }


def test_item_at_hits_the_row_band() -> None:
    payload = chain_epic()
    layout = layout_chart(payload, METRICS)
    second = payload.items[1].key
    assert item_at(layout, 5.0, 30.0 + 20.0) == second
    assert item_at(layout, 450.0, 30.0 + 39.9) == second
    assert item_at(layout, 5.0, 10.0) is None
    assert item_at(layout, 5.0, 30.0 + 4 * 20.0) is None
    assert item_at(layout, -1.0, 55.0) is None
    assert item_at(layout, layout.width, 55.0) is None


def test_width_and_height_follow_steps_and_item_count() -> None:
    payload = chain_epic(issue(R, 4))
    layout = layout_chart(payload, METRICS)
    assert layout.width == 200.0 + 3 * 100.0
    assert layout.height == 30.0 + 5 * 20.0
    assert len(layout.steps) == 3
    assert layout.steps[2] == Rect(400.0, 0.0, 100.0, 30.0)


def test_status_column_shifts_steps_and_bars_right() -> None:
    payload = chain_epic()
    metrics = replace(METRICS, status_width=50.0)
    layout = layout_chart(payload, metrics)
    boxes = boxes_by_number(layout)
    assert layout.steps[0] == Rect(250.0, 0.0, 100.0, 30.0)
    assert bar(boxes[1]).x == 250.0
    assert bar(boxes[3]).x == 450.0
    assert bar(boxes[10]).x == 250.0
    assert layout.width == 250.0 + 3 * 100.0
    assert layout.done_header is None
    for index, box in enumerate(layout.boxes):
        assert box.status == Rect(200.0, 30.0 + index * 20.0, 50.0, 20.0)


def test_status_cell_is_empty_with_the_default_width() -> None:
    layout = layout_chart(chain_epic(), METRICS)
    assert all(box.status.x == 200.0 and box.status.w == 0.0 for box in layout.boxes)


def done_epic() -> ChartPayload:
    """Chart epic 10 over the open chain 1 -> 2 plus the closed sub-issue 7."""
    payload = chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 7, state="closed")]),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    assert any(item.done for item in payload.items)
    return payload


def test_done_lane_sits_between_status_and_steps() -> None:
    metrics = replace(METRICS, status_width=50.0)
    layout = layout_chart(done_epic(), metrics)
    boxes = boxes_by_number(layout)
    assert layout.done_header == Rect(250.0, 0.0, 100.0, 30.0)
    done = bar(boxes[7])
    assert 250.0 <= done.x < done.x + done.w <= 350.0
    assert done.w == pytest.approx(100.0 * BAR_FRACTION)
    assert not boxes[7].summary
    assert layout.steps[0].x == 350.0
    assert bar(boxes[1]).x == 350.0
    assert bar(boxes[2]).x == 450.0
    assert layout.width == 350.0 + 2 * 100.0


def test_done_item_in_a_direct_payload_gets_a_lane_bar() -> None:
    first = node()
    done = node(key=(R, 2), ref="#2", step=0, last_step=0, done=True)
    payload = ChartPayload(
        anchor=(R, 1),
        group=(R, 1),
        members=((R, 1),),
        items=(first, done),
        edges=(),
        cycles=(),
        unplaced=(),
        steps=1,
    )
    layout = layout_chart(payload, METRICS)
    assert layout.done_header == Rect(200.0, 0.0, 100.0, 30.0)
    assert bar(layout.boxes[1]).x == 200.0
    assert bar(layout.boxes[0]).x == 300.0


def test_without_done_items_steps_start_after_the_status_column() -> None:
    metrics = replace(METRICS, status_width=40.0)
    layout = layout_chart(chain_epic(), metrics)
    assert layout.done_header is None
    assert layout.steps[0].x == 240.0


def test_direct_payload_without_edges_lays_out() -> None:
    first, second = node(), node(key=(R, 2), ref="#2", step=3, last_step=3)
    payload = ChartPayload(
        anchor=(R, 1),
        group=(R, 1),
        members=((R, 1), (R, 2)),
        items=(first, second),
        edges=(ChartEdge((R, 1), (R, 9), dashed=False),),
        cycles=(),
        unplaced=(),
        steps=3,
    )
    layout = layout_chart(payload, METRICS)
    assert layout.arrows == ()
    assert bar(layout.boxes[1]).x == 400.0
