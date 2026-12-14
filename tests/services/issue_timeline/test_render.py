"""Tests for services.issue_timeline.render: cells, notes, table rows and text."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.services.issue_timeline.render import (
    NO_VALUE,
    console_url,
    format_duration,
    notes,
    row_cells,
    table_rows,
    timeline_text,
)
from mcp_coder.services.issue_timeline.timeline import (
    BuildEntry,
    IssueTimeline,
    Period,
    StateChange,
    TimelineRow,
)

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
NOW = T0 + timedelta(hours=3)

P04 = "status-04:plan-review"  # human_action
P05 = "status-05:plan-ready"  # bot_pickup
P06 = "status-06:implementing"  # bot_busy
P07 = "status-07:code-review"  # human_action


def _build(
    number: int,
    ts: datetime,
    status: str = "success",
    duration_ms: int | None = 60000,
    url: str | None = None,
) -> BuildInfo:
    return BuildInfo(
        job_path="Windows-Agents/Executor",
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status=status,
        timestamp=ts,
        duration_ms=duration_ms,
        url=url if url is not None else f"https://jenkins/job/Executor/{number}/",
    )


def _entry(
    number: int,
    ts: datetime = T0,
    step: str = "implement",
    status: str = "success",
    duration_ms: int | None = 60000,
) -> BuildEntry:
    return BuildEntry(_build(number, ts, status, duration_ms), step)


def _local(at: datetime) -> str:
    return at.astimezone().strftime("%Y-%m-%d %H:%M")


def _period(**overrides: object) -> Period:
    values: dict[str, object] = {
        "start": T0,
        "label": P07,
        "from_label": P04,
        "role": "human",
        "actor": "alice",
        "duration": timedelta(minutes=5),
    }
    values.update(overrides)
    return Period(**values)  # type: ignore[arg-type]


def _timeline(
    rows: tuple[TimelineRow, ...] = (),
    github_error: str | None = None,
    jenkins_error: str | None = None,
    jenkins_note: str | None = None,
) -> IssueTimeline:
    return IssueTimeline(rows, NOW, github_error, jenkins_error, jenkins_note)


# --- format_duration --------------------------------------------------------


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(0), "0 s"),
        (timedelta(seconds=59), "59 s"),
        (timedelta(seconds=59, milliseconds=999), "59 s"),
        (timedelta(minutes=1), "1 min"),
        (timedelta(minutes=59, seconds=59), "59 min"),
        (timedelta(minutes=62), "1 h 2 min"),
        (timedelta(hours=2, minutes=5), "2 h 5 min"),
        (timedelta(hours=25), "1 d 1 h"),
        (timedelta(days=3, hours=4, minutes=59), "3 d 4 h"),
    ],
)
def test_format_duration(delta: timedelta, expected: str) -> None:
    assert format_duration(delta) == expected


# --- console_url ------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://jenkins/job/Executor/5/", "https://jenkins/job/Executor/5/console"),
        ("https://jenkins/job/Executor/5", "https://jenkins/job/Executor/5/console"),
    ],
)
def test_console_url(url: str, expected: str) -> None:
    assert console_url(_build(5, T0, url=url)) == expected


# --- row_cells: periods -----------------------------------------------------


def test_human_status_change() -> None:
    assert row_cells(_period(), NOW) == (
        _local(T0),
        "5 min",
        "waiting for human",
        "human · alice",
        f"{P04} → {P07}",
    )


def test_human_without_actor() -> None:
    assert row_cells(_period(actor=None), NOW)[3] == "human"


def test_coordinator_transition() -> None:
    cells = row_cells(
        _period(label=P06, from_label=P05, role="coordinator", actor="bot"), NOW
    )
    assert cells[2:] == ("bot working", "coordinator", f"{P05} → {P06}")


def test_bot_transition_names_build() -> None:
    period = _period(
        from_label=P06,
        role="bot",
        actor="bot",
        bot_build=_entry(2935, step="implement"),
    )
    assert row_cells(period, NOW)[3] == "bot · implement #2935"


def test_bot_transition_without_build() -> None:
    assert row_cells(_period(from_label=P06, role="bot"), NOW)[3] == "bot"


def test_first_label_has_no_from() -> None:
    cells = row_cells(_period(from_label=None, label=P04), NOW)
    assert cells[4] == f"{NO_VALUE} → {P04}"


def test_current_period_is_as_of_now() -> None:
    period = _period(duration=timedelta(minutes=42), current=True)
    expected = f"42 min (as of {NOW.astimezone():%H:%M})"
    assert row_cells(period, NOW)[1] == expected


def test_unknown_label_has_no_phase() -> None:
    assert row_cells(_period(label="status-xx:unknown"), NOW)[2] == NO_VALUE


def test_removal() -> None:
    cells = row_cells(_period(label=None, from_label=P07, duration=None), NOW)
    assert cells[1:] == ("", NO_VALUE, "human · alice", f"{P07} removed")


def test_reopen() -> None:
    period = _period(label=P07, from_label=P07, reopened=True)
    assert row_cells(period, NOW)[4] == f"issue reopened ({P07})"


def test_reopen_without_label() -> None:
    period = _period(label=None, from_label=None, reopened=True)
    assert row_cells(period, NOW)[4] == f"issue reopened ({NO_VALUE})"


def test_change_while_closed() -> None:
    cells = row_cells(_period(duration=None), NOW)
    assert cells[1] == ""
    assert cells[4] == f"{P04} → {P07} (issue closed)"


# --- row_cells: close and builds -------------------------------------------


def test_close_row() -> None:
    assert row_cells(StateChange(T0, "closed", "alice"), NOW) == (
        _local(T0),
        "",
        "",
        "human · alice",
        "issue closed",
    )


def test_close_row_without_actor() -> None:
    assert row_cells(StateChange(T0, "closed", None), NOW)[3] == "human"


def test_finished_build() -> None:
    cells = row_cells(_entry(7, duration_ms=125_000, status="failure"), NOW)
    assert cells == (_local(T0), "2 min", "", "", "implement #7  failure")


def test_running_build() -> None:
    cells = row_cells(_entry(7, status="running", duration_ms=None), NOW)
    assert cells[1] == "running"


def test_build_without_duration() -> None:
    assert row_cells(_entry(7, status="aborted", duration_ms=None), NOW)[1] == ""


# --- notes ------------------------------------------------------------------

ROW = _period()


@pytest.mark.parametrize(
    ("timeline", "expected"),
    [
        pytest.param(
            _timeline((ROW,), github_error="boom", jenkins_note="searched"),
            ["GitHub: boom", "searched"],
            id="github-reason",
        ),
        pytest.param(
            _timeline((ROW,), jenkins_error="down", jenkins_note="searched"),
            ["Jenkins: down"],
            id="jenkins-reason-hides-note",
        ),
        pytest.param(
            _timeline((ROW,), jenkins_note="searched"),
            ["searched"],
            id="jenkins-note-only",
        ),
        pytest.param(
            _timeline(github_error="boom", jenkins_error="down"),
            ["GitHub: boom", "Jenkins: down"],
            id="both-reasons",
        ),
        pytest.param(_timeline(), ["no history"], id="no-rows-no-errors"),
        pytest.param(_timeline((ROW,)), [], id="rows-no-errors-no-note"),
    ],
)
def test_notes(timeline: IssueTimeline, expected: list[str]) -> None:
    assert notes(timeline) == expected


# --- table_rows / timeline_text --------------------------------------------

CHILD_A = _entry(10, T0 + timedelta(minutes=1))
CHILD_B = _entry(11, T0 + timedelta(minutes=3), status="failure")
TOP = _entry(20, T0 + timedelta(hours=2), step="create-plan")
BUSY = _period(label=P06, from_label=P05, role="coordinator", builds=(CHILD_A, CHILD_B))
CLOSE = StateChange(T0 + timedelta(hours=1), "closed", "alice")
TIMELINE = _timeline((BUSY, CLOSE, TOP), jenkins_note="searched the newest builds")


def test_table_rows_busy_period_has_build_children() -> None:
    rows = table_rows(TIMELINE)
    assert len(rows) == 3
    busy, close, top = rows[0], rows[1], rows[2]

    assert busy.cells == row_cells(BUSY, NOW)
    assert busy.url is None
    assert P05 in busy.tooltip and P06 in busy.tooltip
    assert [child.url for child in busy.children] == [
        console_url(CHILD_A.build),
        console_url(CHILD_B.build),
    ]
    assert [child.cells for child in busy.children] == [
        row_cells(CHILD_A, NOW),
        row_cells(CHILD_B, NOW),
    ]
    assert all(
        console_url(c.build) in r.tooltip
        for c, r in zip((CHILD_A, CHILD_B), busy.children, strict=True)
    )

    assert close.children == ()
    assert close.url is None
    assert close.tooltip == "issue closed"

    assert top.children == ()
    assert top.url == console_url(TOP.build)
    assert console_url(TOP.build) in top.tooltip


def test_table_rows_are_plain_text() -> None:
    period = _period(label="status-<b>&", from_label=None)
    rows = table_rows(_timeline((period,)))
    assert len(rows) == 1
    row = rows[0]
    assert "status-<b>&" in row.cells[4]
    assert "status-<b>&" in row.tooltip
    assert "&amp;" not in row.tooltip


def test_timeline_text() -> None:
    text = timeline_text(TIMELINE)
    lines = text.splitlines()

    assert lines[0] == f"Issue timeline as of {_local(NOW)}"
    for note in notes(TIMELINE):
        assert note in lines
    for row in (BUSY, CLOSE, TOP):
        assert row_cells(row, NOW)[4] in text
    for entry in (CHILD_A, CHILD_B, TOP):
        assert console_url(entry.build) in text
    assert "  |  ".join(row_cells(BUSY, NOW)) in lines
    assert any(
        line.startswith("    build: ") and console_url(CHILD_A.build) in line
        for line in lines
    )


def test_timeline_text_without_rows() -> None:
    lines = timeline_text(_timeline(github_error="boom")).splitlines()
    assert lines == [f"Issue timeline as of {_local(NOW)}", "GitHub: boom"]
