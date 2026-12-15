"""Tests for hub.core.columns.jenkins: the Jenkins column render functions."""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest

from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.columns.jenkins import JENKINS_COLUMN
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.jenkins_operations.console_log import LogExcerpt, LogMatch
from tests.hub.builders import NOW, make_row

START = NOW - timedelta(minutes=23)


def _cell(  # pylint: disable=too-many-arguments
    number: int = 412,
    *,
    status: str = "success",
    waiting: bool = False,
    running_minutes: int | None = None,
    step: str | None = "implement",
    duration_ms: int | None = 300_000,
) -> JenkinsCell:
    return JenkinsCell(
        number=number,
        status=status,
        url=f"https://jenkins/job/x/{number}/",
        waiting=waiting,
        running_minutes=running_minutes,
        step=step,
        start=START,
        duration_ms=duration_ms,
        label="repo - #5 - implement",
    )


def _row(cell: JenkinsCell | None) -> RowView:
    values = {JENKINS_CELL.name: cell} if cell is not None else {}
    return make_row(cells=CellMap(values))


WAITING = _cell(status="running", waiting=True, running_minutes=0, duration_ms=None)
RUNNING = _cell(status="running", running_minutes=23, duration_ms=None)
SUCCESS = _cell(411)
FAILURE = _cell(411, status="failure")
ABORTED = _cell(411, status="aborted")


@pytest.mark.parametrize(
    ("cell", "text", "background"),
    [
        (None, "", None),
        (WAITING, "#412 · waiting", "#fff3cd"),
        (RUNNING, "#412 · 23 min", "#cfe2ff"),
        (SUCCESS, "#411 ✓", "#d1e7dd"),
        (FAILURE, "#411 ✗ failure", "#f8d7da"),
        (ABORTED, "#411 ✗ aborted", "#f8d7da"),
    ],
    ids=["none", "waiting", "running", "success", "failure", "aborted"],
)
def test_text_and_background(
    cell: JenkinsCell | None, text: str, background: str | None
) -> None:
    row = _row(cell)
    assert JENKINS_COLUMN.text(row) == text
    assert JENKINS_COLUMN.background(row) == background


def test_tooltip_of_finished_build() -> None:
    assert JENKINS_COLUMN.tooltip(_row(FAILURE)) == "\n".join(
        [
            "step: implement",
            f"started: {START.astimezone():%H:%M}",
            "duration: 5 min",
            "result: failure",
            "label: repo / #5 / implement",
        ]
    )


def test_tooltip_of_running_build_without_step() -> None:
    cell = dataclasses.replace(
        _cell(status="running", running_minutes=23, step=None, duration_ms=None),
        label="#412",
    )
    assert JENKINS_COLUMN.tooltip(_row(cell)) == "\n".join(
        [
            f"started: {START.astimezone():%H:%M}",
            "duration: running",
            "result: running",
            "label: #412",
        ]
    )


def test_tooltip_parses_display_name() -> None:
    cell = dataclasses.replace(_cell(), label="repo - #5 - create-pr - #412")
    tooltip = JENKINS_COLUMN.tooltip(_row(cell))
    assert tooltip is not None
    assert tooltip.splitlines()[-1] == "label: repo / #5 / create-pr"


def test_tooltip_without_cell() -> None:
    assert JENKINS_COLUMN.tooltip(_row(None)) is None


def _with_excerpt(matches: list[LogMatch], total: int | None = None) -> RowView:
    excerpt = LogExcerpt(
        matches=tuple(matches), total=len(matches) if total is None else total
    )
    return _row(dataclasses.replace(FAILURE, excerpt=excerpt))


def _last_line(row: RowView) -> str:
    tooltip = JENKINS_COLUMN.tooltip(row)
    assert tooltip is not None
    return tooltip.splitlines()[-1]


def test_tooltip_log_line_prefers_error_over_earlier_warning() -> None:
    row = _with_excerpt(
        [
            LogMatch("warning", 10, "WARNING: slow"),
            LogMatch("error", 20, "ERROR: boom"),
        ]
    )
    assert _last_line(row) == "log: ERROR: boom (+1 more)"


def test_tooltip_log_line_falls_back_to_first_match() -> None:
    row = _with_excerpt(
        [
            LogMatch("decision", 5, "Workflow failed"),
            LogMatch("warning", 10, "WARNING: slow"),
        ]
    )
    assert _last_line(row) == "log: Workflow failed (+1 more)"


def test_tooltip_log_line_skips_traceback_header() -> None:
    row = _with_excerpt(
        [
            LogMatch("error", 30, "[10:00:00] Traceback (most recent call last):"),
            LogMatch("error", 34, "[10:00:00] ValueError: no plan file found"),
        ],
        total=4,
    )
    assert _last_line(row) == "log: ValueError: no plan file found (+3 more)"


def test_tooltip_log_line_strips_timestamp() -> None:
    row = _with_excerpt([LogMatch("error", 7, "[10:00:00] ERROR: boom")])
    assert _last_line(row) == "log: ERROR: boom"


def test_tooltip_log_line_cuts_long_line() -> None:
    row = _with_excerpt([LogMatch("error", 7, "x" * 300)])
    assert _last_line(row) == "log: " + "x" * 150 + "…"


def test_tooltip_log_line_keeps_line_at_limit() -> None:
    row = _with_excerpt([LogMatch("error", 7, "x" * 150)])
    assert _last_line(row) == "log: " + "x" * 150


@pytest.mark.parametrize(
    "matches",
    [
        [],
        [LogMatch("error", 30, "Traceback (most recent call last):")],
    ],
    ids=["no-matches", "only-traceback-header"],
)
def test_tooltip_without_log_line(matches: list[LogMatch]) -> None:
    expected = JENKINS_COLUMN.tooltip(_row(FAILURE))
    assert JENKINS_COLUMN.tooltip(_with_excerpt(matches)) == expected


def test_sort_key() -> None:
    assert JENKINS_COLUMN.sort_key(_row(None)) == (0, 0)
    assert JENKINS_COLUMN.sort_key(_row(SUCCESS)) == (1, 411)
    rows = [_row(RUNNING), _row(None), _row(SUCCESS)]
    ordered = sorted(rows, key=JENKINS_COLUMN.sort_key)
    assert [JENKINS_COLUMN.text(row) for row in ordered] == [
        "",
        "#411 ✓",
        "#412 · 23 min",
    ]


@pytest.mark.parametrize(
    ("cell", "link"),
    [(None, None), (RUNNING, "#412"), (WAITING, "#412"), (FAILURE, "#411")],
    ids=["none", "running", "waiting", "failure"],
)
def test_link_is_the_build_number_only(
    cell: JenkinsCell | None, link: str | None
) -> None:
    assert JENKINS_COLUMN.link is not None
    assert JENKINS_COLUMN.link(_row(cell)) == link


def test_spec() -> None:
    assert JENKINS_COLUMN.id == "jenkins"
    assert JENKINS_COLUMN.header == "Jenkins"
    assert JENKINS_COLUMN.order == 45
    assert JENKINS_COLUMN.default_visible is True
    assert JENKINS_COLUMN.parts == {"jenkins", "executors"}
    assert JENKINS_COLUMN.double_click == ("open_console",)
