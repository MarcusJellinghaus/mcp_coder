"""Tests for hub.core.columns.basic: the H1a column render functions."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import (
    IgnoreLabel,
    StatusInfo,
    catalogue_from_config,
    load_label_catalogue,
)
from mcp_coder.hub.core.assess.epic import PROGRESS
from mcp_coder.hub.core.assess.hold import BlockerHold, LabelHold
from mcp_coder.hub.core.assess.status import IGNORED_STATUS, NO_STATUS_REASON
from mcp_coder.hub.core.assess.work_order import WORK_ORDER, WorkOrderCell
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.columns.basic import (
    BLOCKER_MARKER,
    ISSUE_COLUMN,
    LABEL_FAVOURITE_TIP,
    LOCAL_FAVOURITE_MARKER,
    LOCAL_FAVOURITE_TIP,
    NEXT_ACTION_COLUMN,
    PINNED_MARKER,
    REPO_COLUMN,
    STATUS_COLUMN,
    TITLE_COLUMN,
)
from mcp_coder.hub.core.links import IssueRef
from mcp_coder.hub.core.model import (
    ISSUE,
    Attention,
    CellMap,
    HoldReason,
    RowView,
    WorkOrder,
)
from mcp_coder.hub.core.publish import STATUS_ROWS
from mcp_coder.hub.core.rows.favourites import FAVOURITES, LOCAL_FAVOURITES
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW
from mcp_coder.hub.core.sources.sessions import SESSIONS
from tests.hub.builders import make_catalogue, make_row

_CATALOGUE = make_catalogue()
_CREATED = _CATALOGUE.status("status-01:created")
_PLANNING = _CATALOGUE.status("status-03:planning")
_TWO_LABELS = "2+ status labels: status-01:created, status-03:planning"
_NO_POSITION = float("-inf")

KNOWN = make_row(
    key=("owner/repo", 7),
    title="Fix Login",
    url="https://github.com/owner/repo/issues/7",
    status=_PLANNING,
    category="bot_busy",
    next_action="wait for bot",
    why=("bot is planning",),
)
NO_STATUS = make_row(key=("owner/repo", 8), title="bare", status=None)
TWO_LABELS = make_row(
    key=("owner/repo", 9),
    status=None,
    attention=Attention.DARK_RED,
    attention_reasons=(_TWO_LABELS,),
    next_action="fix labels",
)
BUSY = make_row(status=_CREATED, next_action="launch", busy="launching…")
CONTEXT = make_row(
    key=("owner/other", 3),
    repo_name="other",
    context=True,
    selected_by=("all_open",),
    status=_CREATED,
)


def _render(column: ColumnSpec, row: RowView) -> tuple[Any, ...]:
    return (
        column.text(row),
        column.background(row),
        column.tooltip(row),
        column.sort_key(row),
    )


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (KNOWN, ("#7", None, "https://github.com/owner/repo/issues/7", KNOWN.key)),
        (NO_STATUS, ("#8", None, NO_STATUS.url, ("owner/repo", 8))),
        (CONTEXT, ("#3", None, CONTEXT.url, ("owner/other", 3))),
    ],
)
def test_issue_column(row: RowView, expected: tuple[Any, ...]) -> None:
    assert _render(ISSUE_COLUMN, row) == expected


_BLOCKER = BlockerHold(
    "blocked by #1588 (owner/repo)", ref=IssueRef(("owner/repo", 1588), "open")
)
_COUNT_ONLY = BlockerHold("blocked by 2", more=2)
_WAIT = LabelHold("wait", "ededed", "Waiting on something")
_BARE_LABEL = LabelHold("Overview")
_HELD = "Held — the bot will not start work on this issue."
_WAIT_LINE = '  ⏸ label "wait" — Waiting on something'


def _held_row(*reasons: HoldReason) -> RowView:
    return make_row(held=bool(reasons), hold_reasons=reasons)


@pytest.mark.parametrize(
    ("reasons", "tip_lines"),
    [
        ((), []),
        ((_BLOCKER,), []),
        ((_COUNT_ONLY,), []),
        ((_WAIT,), [_HELD, _WAIT_LINE]),
        ((_BARE_LABEL,), [_HELD, '  ⏸ label "Overview"']),
        ((HoldReason("wait"),), [_HELD, '  ⏸ label "wait"']),
        ((_BLOCKER, _WAIT), [_HELD, _WAIT_LINE]),
        ((_WAIT, _COUNT_ONLY), [_HELD, _WAIT_LINE]),
    ],
    ids=[
        "not held",
        "blocker",
        "count-only blocker",
        "label with description",
        "label without description",
        "plain hold reason",
        "blocker and label",
        "label and count-only blocker",
    ],
)
def test_issue_column_text_and_hold_tooltip(
    reasons: tuple[HoldReason, ...], tip_lines: list[str]
) -> None:
    row = _held_row(*reasons)
    assert ISSUE_COLUMN.text(row) == "#1"
    assert ISSUE_COLUMN.sort_key(row) == row.key
    assert ISSUE_COLUMN.tooltip(row) == "\n".join([*tip_lines, row.url])


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (KNOWN, ("Fix Login", None, "Fix Login", "fix login")),
        (NO_STATUS, ("bare", None, "bare", "bare")),
    ],
)
def test_title_column(row: RowView, expected: tuple[Any, ...]) -> None:
    assert _render(TITLE_COLUMN, row) == expected


@pytest.mark.parametrize(
    ("selected_by", "text", "tip_lines"),
    [
        (("active",), "Fix Login", []),
        ((LOCAL_FAVOURITES,), "★ Fix Login", [LOCAL_FAVOURITE_TIP]),
        ((FAVOURITES,), "📌 Fix Login", [LABEL_FAVOURITE_TIP]),
        (
            ("active", FAVOURITES, LOCAL_FAVOURITES),
            "📌 ★ Fix Login",
            [LOCAL_FAVOURITE_TIP, LABEL_FAVOURITE_TIP],
        ),
    ],
    ids=["plain", "local", "label", "both"],
)
def test_title_column_favourite_marker_and_tooltip(
    selected_by: tuple[str, ...], text: str, tip_lines: list[str]
) -> None:
    row = make_row(title="Fix Login", selected_by=selected_by)
    assert TITLE_COLUMN.text(row) == text
    assert TITLE_COLUMN.sort_key(row) == "fix login"
    assert TITLE_COLUMN.tooltip(row) == "\n".join(["Fix Login", *tip_lines])


@pytest.mark.parametrize(
    ("reasons", "selected_by", "text"),
    [
        ((), ("active",), "Fix Login"),
        ((_BLOCKER,), ("active",), "🛑 Fix Login"),
        ((_COUNT_ONLY,), ("active",), "🛑 Fix Login"),
        ((_WAIT,), ("active",), "Fix Login"),
        ((_BLOCKER, _WAIT), ("active",), "🛑 Fix Login"),
        (
            (_BLOCKER,),
            ("active", FAVOURITES, LOCAL_FAVOURITES),
            "🛑 📌 ★ Fix Login",
        ),
    ],
    ids=[
        "none",
        "blocker",
        "count-only blocker",
        "label",
        "blocker and label",
        "blocker, pinned, starred",
    ],
)
def test_title_column_blocker_marker(
    reasons: tuple[HoldReason, ...], selected_by: tuple[str, ...], text: str
) -> None:
    row = make_row(
        title="Fix Login",
        selected_by=selected_by,
        held=bool(reasons),
        hold_reasons=reasons,
    )
    unheld = make_row(title="Fix Login", selected_by=selected_by)
    assert TITLE_COLUMN.text(row) == text
    assert TITLE_COLUMN.sort_key(row) == "fix login"
    assert TITLE_COLUMN.tooltip(row) == TITLE_COLUMN.tooltip(unheld)
    if selected_by == ("active",):
        assert TITLE_COLUMN.tooltip(row) == "Fix Login"


@pytest.mark.parametrize(
    ("selected_by", "text"),
    [(("active",), "Issue 1 (2/5)"), ((LOCAL_FAVOURITES,), "★ Issue 1 (2/5)")],
    ids=["plain", "local favourite"],
)
def test_title_column_progress_counter(selected_by: tuple[str, ...], text: str) -> None:
    row = make_row(selected_by=selected_by, cells=CellMap({PROGRESS.name: (2, 5)}))
    assert TITLE_COLUMN.text(row) == text
    assert TITLE_COLUMN.sort_key(row) == "issue 1"
    plain = make_row(selected_by=selected_by)
    assert TITLE_COLUMN.tooltip(row) == TITLE_COLUMN.tooltip(plain)


def test_title_column_blocker_marker_with_progress_counter() -> None:
    row = make_row(
        held=True,
        hold_reasons=(_BLOCKER,),
        cells=CellMap({PROGRESS.name: (2, 5)}),
    )
    assert TITLE_COLUMN.text(row) == "🛑 Issue 1 (2/5)"


def test_title_favourite_constants() -> None:
    assert BLOCKER_MARKER == "🛑 "
    assert PINNED_MARKER == "📌 "
    assert LOCAL_FAVOURITE_MARKER == "★ "
    assert LOCAL_FAVOURITE_TIP == "starred on this machine"
    assert LABEL_FAVOURITE_TIP == "pinned by GitHub label"


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (KNOWN, ("repo", None, "owner/repo", "repo")),
        (CONTEXT, ("other", None, "owner/other", "other")),
    ],
)
def test_repo_column(row: RowView, expected: tuple[Any, ...]) -> None:
    assert _render(REPO_COLUMN, row) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (KNOWN, ("03:planning", None, "Bot plans", (2, 0, "03", _NO_POSITION))),
        (NO_STATUS, ("", None, None, (0, 0, "", _NO_POSITION))),
        (TWO_LABELS, ("?", None, _TWO_LABELS, (0, 0, "", _NO_POSITION))),
        (BUSY, ("01:created", None, "Fresh issue", (2, 0, "01", _NO_POSITION))),
        (CONTEXT, ("01:created", None, "Fresh issue", (2, 0, "01", _NO_POSITION))),
    ],
)
def test_status_column(row: RowView, expected: tuple[Any, ...]) -> None:
    assert _render(STATUS_COLUMN, row) == expected


@pytest.mark.parametrize(
    ("row", "chip"),
    [
        (KNOWN, "#a7f3d0"),
        (BUSY, "#10b981"),
        (NO_STATUS, None),
        (TWO_LABELS, None),
    ],
)
def test_status_chip_is_the_label_colour(row: RowView, chip: str | None) -> None:
    assert STATUS_COLUMN.chip is not None
    assert STATUS_COLUMN.chip(row) == chip


_EPIC_SPEC = IgnoreLabel(
    name="Epic",
    color="d4c5f9",
    description="Parent of sub-issues",
    epic=True,
    ignore_status=True,
)
IGNORED = make_row(
    key=("owner/repo", 10),
    status=None,
    cells=CellMap({IGNORED_STATUS.name: _EPIC_SPEC}),
)


def test_status_column_shows_the_ignore_status_label() -> None:
    assert _render(STATUS_COLUMN, IGNORED) == (
        "Epic",
        None,
        "Parent of sub-issues",
        (0, 0, "", _NO_POSITION),
    )
    assert STATUS_COLUMN.chip is not None
    assert STATUS_COLUMN.chip(IGNORED) == "#d4c5f9"
    assert STATUS_COLUMN.filter_values is not None
    assert tuple(STATUS_COLUMN.filter_values(IGNORED)) == ("Epic",)


def test_only_the_status_column_has_a_chip() -> None:
    assert [column.id for column in COLUMNS if column.chip is not None] == ["status"]


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (
            KNOWN,
            (
                "wait for bot",
                None,
                "bot is planning\nlisted because: active",
                "wait for bot",
            ),
        ),
        (
            TWO_LABELS,
            (
                "fix labels",
                None,
                f"{_TWO_LABELS}\nlisted because: active",
                "fix labels",
            ),
        ),
        (BUSY, ("launching…", None, "listed because: active", "launch")),
        (CONTEXT, ("", None, "listed because: all_open", "")),
    ],
)
def test_next_action_column(row: RowView, expected: tuple[Any, ...]) -> None:
    assert _render(NEXT_ACTION_COLUMN, row) == expected


@pytest.mark.parametrize(
    ("reasons", "expected"),
    [
        (("2+ sessions for this issue",), ""),
        (("unknown status label status-99:bogus",), "?"),
        (("2+ sessions for this issue", _TWO_LABELS), "?"),
    ],
)
def test_status_text_question_mark_only_for_status_label_reasons(
    reasons: tuple[str, ...], expected: str
) -> None:
    row = make_row(status=None, attention=Attention.DARK_RED, attention_reasons=reasons)
    assert STATUS_COLUMN.text(row) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (
            make_row(
                status=None,
                attention=Attention.YELLOW,
                attention_reasons=(NO_STATUS_REASON,),
            ),
            "—",
        ),
        (
            make_row(
                status=None,
                attention=Attention.DARK_RED,
                attention_reasons=(_TWO_LABELS,),
            ),
            "?",
        ),
        (make_row(status=None, kind="pr"), ""),
    ],
    ids=["no status label", "two labels", "PR row"],
)
def test_status_text_without_a_status(row: RowView, expected: str) -> None:
    assert STATUS_COLUMN.text(row) == expected


def test_status_sort_keeps_label_order() -> None:
    rows = [KNOWN, NO_STATUS, BUSY]
    ordered = sorted(rows, key=STATUS_COLUMN.sort_key)
    assert [STATUS_COLUMN.text(row) for row in ordered] == [
        "",
        "01:created",
        "03:planning",
    ]


def test_status_sort_follows_the_workflow_descending() -> None:
    rows = [make_row(status=info) for info in load_label_catalogue().statuses.values()]
    ordered = sorted(rows, key=STATUS_COLUMN.sort_key, reverse=True)
    assert [row.status.short for row in ordered if row.status is not None] == [
        "99f", "99", "91", "84", "83", "82", "81", "74", "73", "72", "71", "10",
        "09f-timeout", "09f-mcp", "09f", "09", "08",
        "17f-timeout", "17f-tasks", "17f-mcp", "17f-ci-unknown", "17f-ci", "17f", "17i", "17", "07",
        "06f-timeout", "06f-prep", "06f-nochange", "06f-mcp", "06f-ci", "06f-blocked", "06f", "06", "05",
        "14f-timeout", "14f-mcp", "14f", "14i", "14", "04",
        "03f-timeout", "03f-prereq", "03f-mcp", "03f", "03", "02",
        "11f-timeout", "11f-mcp", "11f", "11q", "11ai", "11i", "11a", "11", "01b", "01",
    ]  # fmt: skip
    assert len(ordered) == len(rows)


def _ordered_row(
    number: int, status: StatusInfo | None, position: int | None
) -> RowView:
    cells: dict[str, object] = {}
    if position is not None:
        order = WorkOrder(position, 0, False, False)
        cells[WORK_ORDER.name] = WorkOrderCell(order, (), ())
    return make_row(key=("owner/repo", number), status=status, cells=CellMap(cells))


def test_status_sort_descending_follows_work_order_within_a_status() -> None:
    rows = [
        _ordered_row(1, _CREATED, 2),
        _ordered_row(2, _CREATED, None),
        _ordered_row(3, _PLANNING, 1),
        _ordered_row(4, _CREATED, 1),
        _ordered_row(5, _CREATED, None),
        _ordered_row(6, _CREATED, 3),
    ]
    ordered = sorted(rows, key=STATUS_COLUMN.sort_key, reverse=True)
    assert [row.key[1] for row in ordered] == [3, 4, 1, 6, 2, 5]


def test_status_sort_key_negates_the_position() -> None:
    assert STATUS_COLUMN.sort_key(_ordered_row(1, _CREATED, 2)) == (2, 0, "01", -2)
    assert STATUS_COLUMN.sort_key(_ordered_row(1, _CREATED, None)) == (
        2,
        0,
        "01",
        _NO_POSITION,
    )


def test_status_without_flow_sorts_after_flow() -> None:
    catalogue = catalogue_from_config(
        {
            "workflow_labels": [
                {
                    "internal_id": "a",
                    "name": "status-99:a",
                    "color": "000000",
                    "description": "a",
                    "category": "human_action",
                    "flow": 5,
                },
                {
                    "internal_id": "b",
                    "name": "status-01:b",
                    "color": "000000",
                    "description": "b",
                    "category": "human_action",
                    "default": True,
                },
            ]
        }
    )
    rows = [
        make_row(key=("owner/repo", 1), status=catalogue.status("status-01:b")),
        make_row(key=("owner/repo", 2), status=catalogue.status("status-99:a")),
        make_row(key=("owner/repo", 3), status=None),
    ]
    ordered = sorted(rows, key=STATUS_COLUMN.sort_key)
    assert [STATUS_COLUMN.text(row) for row in ordered] == ["", "99:a", "01:b"]


def test_first_order() -> None:
    assert STATUS_COLUMN.first_order == "desc"
    others = {column.id: column.first_order for column in COLUMNS}
    del others["status"]
    assert set(others.values()) == {"asc"}


def test_column_parts() -> None:
    assert ISSUE_COLUMN.parts == {ISSUE}
    assert TITLE_COLUMN.parts == {ISSUE}
    assert STATUS_COLUMN.parts == {ISSUE}
    assert REPO_COLUMN.parts == frozenset()
    assert {
        ISSUE,
        SESSIONS.name,
        LAUNCH_PREVIEW.name,
        STATUS_ROWS.name,
    } <= NEXT_ACTION_COLUMN.parts
    assert "launch_preview" in NEXT_ACTION_COLUMN.parts
    assert "status_rows" in NEXT_ACTION_COLUMN.parts


def test_double_click_ids() -> None:
    assert ISSUE_COLUMN.double_click == ("open_issue", "open_pr")
    assert STATUS_COLUMN.double_click == ("refresh_issue",)
    assert TITLE_COLUMN.double_click == ()
    assert REPO_COLUMN.double_click == ()
    assert NEXT_ACTION_COLUMN.double_click == ()


def test_issue_link_is_the_cell_text() -> None:
    held = make_row(key=("owner/repo", 12), hold_reasons=(HoldReason("hold"),))
    assert ISSUE_COLUMN.link is not None
    assert ISSUE_COLUMN.link(KNOWN) == "#7"
    assert ISSUE_COLUMN.text(held) == "#12"
    assert ISSUE_COLUMN.link(held) == "#12"


def test_only_issue_pr_and_jenkins_have_links() -> None:
    linked = {column.id for column in COLUMNS if column.link is not None}
    assert linked == {"issue", "pr", "jenkins"}


def test_basic_column_orders() -> None:
    assert (REPO_COLUMN.order, ISSUE_COLUMN.order, TITLE_COLUMN.order) == (10, 20, 30)
    assert (STATUS_COLUMN.order, NEXT_ACTION_COLUMN.order) == (40, 50)


def test_default_visible_columns_by_order() -> None:
    ordered = [
        c.id for c in sorted(COLUMNS, key=lambda c: c.order) if c.default_visible
    ]
    assert ordered == [
        "repo",
        "issue",
        "title",
        "status",
        "work_order",
        "blocked_by",
        "pr",
        "jenkins",
        "session",
        "turn",
        "next_action",
    ]


def test_column_orders_are_unique() -> None:
    orders = [column.order for column in COLUMNS]
    assert len(orders) == len(set(orders))


def test_registry_lists_columns_by_order() -> None:
    assert [column.id for column in COLUMNS] == [
        "repo",
        "issue",
        "title",
        "status",
        "work_order",
        "blocked_by",
        "pr",
        "jenkins",
        "session",
        "turn",
        "next_action",
        "assigned_to",
        "author",
        "labels",
        "tasks",
    ]
    assert [column.order for column in COLUMNS] == sorted(
        column.order for column in COLUMNS
    )
    assert [c.id for c in COLUMNS if not c.default_visible] == [
        "assigned_to",
        "author",
        "labels",
        "tasks",
    ]
