"""Tests for hub.core.legend: the Symbols table behind Help → Legend."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    Category,
    StatusInfo,
    catalogue_from_config,
    load_label_catalogue,
)
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.epic import PROGRESS
from mcp_coder.hub.core.assess.hold import BlockerHold
from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.assess.work_order import WORK_ORDER, WorkOrderCell
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.columns.basic import (
    NEXT_ACTION_COLUMN,
    STATUS_COLUMN,
    TITLE_COLUMN,
)
from mcp_coder.hub.core.columns.jenkins import JENKINS_COLUMN
from mcp_coder.hub.core.columns.session import SESSION_COLUMN
from mcp_coder.hub.core.columns.turn import TURN_COLUMN
from mcp_coder.hub.core.columns.work_order import WORK_ORDER_COLUMN
from mcp_coder.hub.core.legend import SYMBOLS, actor_text, statuses_in_flow_order
from mcp_coder.hub.core.model import (
    AssessContext,
    CellMap,
    Fact,
    LinkIndex,
    RowFacts,
    RowView,
    WorkOrder,
)
from mcp_coder.hub.core.notify import ATTENTION_MARKER
from mcp_coder.hub.core.rows.favourites import FAVOURITES, LOCAL_FAVOURITES
from mcp_coder.hub.core.sources.sessions import SESSIONS, SessionPart
from tests.hub.builders import (
    NOW,
    make_context,
    make_issue,
    make_row,
    make_row_facts,
)
from tests.hub.core.assess.next_action_rows import (
    CATALOGUE,
    KEY,
    S02,
    S03,
    S04,
    S99,
    SUMMARY_OK,
)
from tests.hub.session_fixtures import make_assessment, make_session


def _jenkins_row(status: str) -> RowView:
    cell = JenkinsCell(
        number=411,
        status=status,
        url="https://jenkins/job/x/411/",
        waiting=False,
        running_minutes=None,
        step="implement",
        start=NOW,
        duration_ms=300_000,
        label="repo - #5 - implement",
    )
    return make_row(cells=CellMap({JENKINS_CELL.name: cell}))


def _work_order_row(position: int) -> RowView:
    cell = WorkOrderCell(WorkOrder(position, 0, False, False), (), ())
    return make_row(cells=CellMap({WORK_ORDER.name: cell}))


def _assessed(facts: RowFacts, ctx: AssessContext) -> RowView:
    """Return the row the hub's contributors assess from ``facts``."""
    return assess_row(
        facts, ctx, list(CONTRIBUTORS), selected_by=("active",), stale=frozenset()
    )


def _epic_parent_row() -> RowView:
    links = LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (2, 5)})
    ctx = make_context(labels=CATALOGUE, global_facts=SUMMARY_OK, links=links)
    issue = make_issue(1, labels=("Epic", S04), assignees=("me",))
    return _assessed(make_row_facts(issue), ctx)


OPEN_SESSION = SessionPart(make_session(1), make_assessment("C:/w/repo_1"), False)


def _turn_row(*labels: str, assignees: tuple[str, ...] = ("me",)) -> RowView:
    """Return a row without sessions assessed from an issue with ``labels``."""
    ctx = make_context(labels=CATALOGUE, global_facts=SUMMARY_OK)
    return _assessed(
        make_row_facts(make_issue(1, labels=labels, assignees=assignees)), ctx
    )


def _session_row(*, known: bool) -> RowView:
    """Return a row with one active session; unknown without the sessions summary."""
    facts = make_row_facts(
        make_issue(1, labels=(S04,), assignees=("me",)),
        parts={SESSIONS.name: Fact((OPEN_SESSION,), NOW)},
    )
    ctx = make_context(labels=CATALOGUE, global_facts=SUMMARY_OK if known else {})
    return _assessed(facts, ctx)


CASES: list[tuple[str, ColumnSpec, str]] = [
    (
        "🛑",
        TITLE_COLUMN,
        TITLE_COLUMN.text(
            make_row(held=True, hold_reasons=(BlockerHold("blocked by 2", more=2),))
        ),
    ),
    ("📌", TITLE_COLUMN, TITLE_COLUMN.text(make_row(selected_by=(FAVOURITES,)))),
    ("★", TITLE_COLUMN, TITLE_COLUMN.text(make_row(selected_by=(LOCAL_FAVOURITES,)))),
    (
        "(2/5)",
        TITLE_COLUMN,
        TITLE_COLUMN.text(make_row(cells=CellMap({PROGRESS.name: (2, 5)}))),
    ),
    (
        "?",
        STATUS_COLUMN,
        STATUS_COLUMN.text(
            make_row(
                attention_reasons=(
                    "2+ status labels: status-01:created, status-03:planning",
                )
            )
        ),
    ),
    ("#1", WORK_ORDER_COLUMN, WORK_ORDER_COLUMN.text(_work_order_row(1))),
    ("✓", JENKINS_COLUMN, JENKINS_COLUMN.text(_jenkins_row("success"))),
    ("✗", JENKINS_COLUMN, JENKINS_COLUMN.text(_jenkins_row("failure"))),
    ("▶ open", SESSION_COLUMN, SESSION_COLUMN.text(_session_row(known=True))),
    ("?", SESSION_COLUMN, SESSION_COLUMN.text(_session_row(known=False))),
    ("👤", TURN_COLUMN, TURN_COLUMN.text(_turn_row(S04))),
    ("👥", TURN_COLUMN, TURN_COLUMN.text(_turn_row(S04, assignees=("other",)))),
    ("⏳", TURN_COLUMN, TURN_COLUMN.text(_turn_row(S02))),
    ("🤖", TURN_COLUMN, TURN_COLUMN.text(_turn_row(S03))),
    ("⏸", TURN_COLUMN, TURN_COLUMN.text(_turn_row(S04, "wait"))),
    ("✓", TURN_COLUMN, TURN_COLUMN.text(_turn_row(S99))),
    # No hub.core code emits the attention marker; only the Qt delegate draws
    # it, so this case pins the constant itself.
    ("!", NEXT_ACTION_COLUMN, ATTENTION_MARKER),
    ("—", NEXT_ACTION_COLUMN, NEXT_ACTION_COLUMN.text(_epic_parent_row())),
]


def test_symbols_are_in_row_reading_order() -> None:
    assert [(e.glyph, e.column) for e in SYMBOLS] == [(g, c) for g, c, _ in CASES]
    orders = [e.column.order for e in SYMBOLS]
    assert orders == sorted(orders)


@pytest.mark.parametrize(
    ("glyph", "produced"),
    [(glyph, produced) for glyph, _, produced in CASES],
    ids=[f"{i + 1}-{column.id}" for i, (_, column, _) in enumerate(CASES)],
)
def test_each_glyph_is_what_the_cell_shows(glyph: str, produced: str) -> None:
    assert glyph in produced


def test_statuses_in_flow_order_covers_the_real_catalogue() -> None:
    catalogue = load_label_catalogue()
    ordered = statuses_in_flow_order(catalogue)
    assert sorted(info.name for info in ordered) == sorted(catalogue.statuses)
    flows = [info.flow for info in ordered if info.flow is not None]
    assert flows == sorted(flows)
    assert all(info.flow is None for info in ordered[len(flows) :])


def _entry(name: str, **extra: Any) -> dict[str, Any]:
    return {
        "internal_id": name,
        "name": name,
        "color": "ffffff",
        "description": name,
        "category": "human_action",
        **extra,
    }


def test_statuses_in_flow_order_keeps_file_order_on_ties_and_puts_no_flow_last() -> (
    None
):
    catalogue = catalogue_from_config(
        {
            "workflow_labels": [
                _entry("status-a", flow=20, default=True),
                _entry("status-d"),
                # Only failure labels may share a flow value.
                _entry("status-b", flow=10, failure=True),
                _entry("status-c", flow=10, failure=True),
            ]
        }
    )
    names = [info.name for info in statuses_in_flow_order(catalogue)]
    assert names == ["status-b", "status-c", "status-a", "status-d"]


def _status(category: Category, *, bots_follow_up: bool = False) -> StatusInfo:
    return StatusInfo(
        name="status-01:x",
        internal_id="x",
        short="01",
        color="ffffff",
        description="",
        category=category,
        default=False,
        bots_follow_up=bots_follow_up,
    )


@pytest.mark.parametrize(
    ("info", "expected"),
    [
        (_status("human_action"), "human"),
        (_status("bot_pickup"), "bot (queued)"),
        (_status("bot_busy"), "bot (running)"),
        (_status("human_action", bots_follow_up=True), "human, bots follow up"),
    ],
    ids=["human", "queued", "running", "follow-up"],
)
def test_actor_text(info: StatusInfo, expected: str) -> None:
    assert actor_text(info) == expected
