"""Tests for services.issue_timeline.render: cells, notes, table rows and text."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.services.issue_timeline.render import (
    NO_COMMENTS_NOTE,
    NO_VALUE,
    TOOLTIP_LINES,
    _to_json,
    comment_body,
    console_url,
    format_duration,
    notes,
    row_cells,
    table_rows,
    timeline_json,
    timeline_text,
)
from mcp_coder.services.issue_timeline.timeline import (
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    Period,
    PrEvent,
    PrEventKind,
    Role,
    StateChange,
    TimelineRow,
)
from mcp_coder.workflow_utils.failure_handling import FailureComment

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


def _comment(
    body: str = "\n  first line  \nsecond line",
    *,
    at: datetime | None = T0,
    author: str | None = "alice",
    trusted: bool = True,
    failure: FailureComment | None = None,
    url: str = "https://github.com/o/r/issues/1#issuecomment-1",
) -> CommentEntry:
    return CommentEntry(at, author, body, url, trusted, failure)


def _failure(error: str | None = "boom", reason: str | None = None) -> FailureComment:
    return FailureComment(
        title="Implementation",
        kind="Failed",
        error=error,
        reason=reason,
        build_url=None,
    )


def _timeline(
    rows: tuple[TimelineRow, ...] = (),
    github_error: str | None = None,
    jenkins_error: str | None = None,
    jenkins_note: str | None = None,
    comments_error: str | None = None,
    pr_error: str | None = None,
) -> IssueTimeline:
    return IssueTimeline(
        rows,
        NOW,
        github_error,
        jenkins_error,
        jenkins_note,
        comments_error=comments_error,
        pr_error=pr_error,
    )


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


# --- comments ---------------------------------------------------------------


def test_comment_body_trusted() -> None:
    assert comment_body(_comment("hello")) == "hello"


def test_comment_body_untrusted() -> None:
    comment = _comment("evil", author="mallory", trusted=False)
    assert comment_body(comment) == "[untrusted @mallory] body withheld"


def test_comment_body_untrusted_without_author() -> None:
    comment = _comment("evil", author=None, trusted=False)
    assert comment_body(comment) == "[untrusted @ghost] body withheld"


def test_human_comment_cells() -> None:
    assert row_cells(_comment(), NOW) == (
        _local(T0),
        "",
        "",
        "human · alice",
        "first line",
    )


def test_failure_comment_cells() -> None:
    cells = row_cells(_comment("## ❌ ...", failure=_failure()), NOW)
    assert cells[3:] == ("bot", "❌ Implementation Failed: boom")


def test_failure_comment_falls_back_to_reason() -> None:
    cells = row_cells(_comment(failure=_failure(error=None, reason="why")), NOW)
    assert cells[4] == "❌ Implementation Failed: why"


def test_failure_comment_without_error_or_reason() -> None:
    cells = row_cells(_comment(failure=_failure(error=None)), NOW)
    assert cells[4] == "❌ Implementation Failed"


def test_comment_without_time_has_empty_start() -> None:
    assert row_cells(_comment(at=None), NOW)[0] == ""


def test_untrusted_comment_withheld_only_on_request() -> None:
    comment = _comment("secret line\nmore", author="mallory", trusted=False)
    assert row_cells(comment, NOW)[4] == "secret line"
    assert row_cells(comment, NOW, withhold=True)[4] == (
        "[untrusted @mallory] body withheld"
    )


# --- row_cells: PR rows -----------------------------------------------------

PR_URL = "https://github.com/o/r/pull/12"


@pytest.mark.parametrize(
    ("kind", "ref", "author", "role", "who", "details"),
    [
        pytest.param(
            "opened",
            "#12",
            "alice",
            "human",
            "human · alice",
            "PR #12 opened",
            id="opened-names-author",
        ),
        pytest.param(
            "opened",
            "#12",
            "",
            "human",
            "human",
            "PR #12 opened",
            id="opened-deleted-author",
        ),
        pytest.param(
            "merged",
            "#12",
            "alice",
            "human",
            "human",
            "PR #12 merged",
            id="merged-no-author",
        ),
        pytest.param(
            "closed",
            "#12",
            "alice",
            "human",
            "human",
            "PR #12 closed",
            id="closed-no-author",
        ),
        pytest.param(
            "opened",
            "#12",
            "alice",
            "bot",
            "bot",
            "PR #12 opened",
            id="opened-by-bot",
        ),
        pytest.param(
            "opened",
            "o/other#3",
            "alice",
            "human",
            "human · alice",
            "PR o/other#3 opened",
            id="cross-repo-ref",
        ),
    ],
)
def test_pr_row_cells(
    kind: PrEventKind, ref: str, author: str, role: Role, who: str, details: str
) -> None:
    row = PrEvent(T0, kind, ref, author, PR_URL, role)
    assert row_cells(row, NOW) == (_local(T0), "", "", who, details)


# --- notes ------------------------------------------------------------------

ROW = _period()
TOP_COMMENT = _comment()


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
            ["Jenkins: down", NO_COMMENTS_NOTE],
            id="jenkins-reason-hides-note",
        ),
        pytest.param(
            _timeline((ROW,), jenkins_note="searched"),
            ["searched", NO_COMMENTS_NOTE],
            id="jenkins-note-only",
        ),
        pytest.param(
            _timeline(github_error="boom", jenkins_error="down"),
            ["GitHub: boom", "Jenkins: down"],
            id="both-reasons",
        ),
        pytest.param(
            _timeline(), [NO_COMMENTS_NOTE, "no history"], id="no-rows-no-errors"
        ),
        pytest.param(_timeline((ROW,)), [NO_COMMENTS_NOTE], id="rows-no-comments"),
        pytest.param(
            _timeline((ROW,), jenkins_note="searched", comments_error="limited"),
            ["searched", "Comments: limited"],
            id="comments-reason",
        ),
        pytest.param(
            _timeline(comments_error="limited"),
            ["Comments: limited"],
            id="comments-reason-no-rows",
        ),
        pytest.param(_timeline((ROW, TOP_COMMENT)), [], id="top-level-comment"),
        pytest.param(
            _timeline((_period(comments=(TOP_COMMENT,)),)), [], id="period-comment"
        ),
        pytest.param(
            _timeline(
                (_period(builds=(BuildEntry(_build(1, T0), "x", (TOP_COMMENT,)),)),)
            ),
            [],
            id="period-build-comment",
        ),
        pytest.param(
            _timeline((BuildEntry(_build(1, T0), "x", (TOP_COMMENT,)),)),
            [],
            id="top-level-build-comment",
        ),
        pytest.param(
            _timeline((ROW,), pr_error="PR lookup failed"),
            [NO_COMMENTS_NOTE, "PRs: PR lookup failed"],
            id="pr-reason",
        ),
        pytest.param(
            _timeline(
                (ROW,),
                github_error="boom",
                jenkins_error="down",
                pr_error="PR lookup failed",
            ),
            ["GitHub: boom", "Jenkins: down", "PRs: PR lookup failed"],
            id="pr-reason-after-other-parts",
        ),
        pytest.param(
            _timeline(pr_error="PR lookup failed"),
            [NO_COMMENTS_NOTE, "PRs: PR lookup failed"],
            id="pr-reason-only-no-history-line",
        ),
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


COMMENT_URL = "https://github.com/o/r/issues/1#issuecomment-9"


def test_table_rows_comment_row() -> None:
    body = "\n".join(f"line {i}" for i in range(12))
    comment = _comment(body, url=COMMENT_URL)
    rows = table_rows(_timeline((comment,)))
    assert len(rows) == 1
    row = rows[0]
    assert row.cells == row_cells(comment, NOW)
    assert row.url == COMMENT_URL
    assert row.tooltip.splitlines() == [f"line {i}" for i in range(TOOLTIP_LINES)]
    assert TOOLTIP_LINES == 10
    assert row.children == ()


def test_table_rows_period_children_ordered_by_time() -> None:
    late_build = _entry(10, T0 + timedelta(minutes=3))
    early_comment = _comment("early", at=T0 + timedelta(minutes=1), url=COMMENT_URL)
    period = _period(builds=(late_build,), comments=(early_comment,))
    rows = table_rows(_timeline((period,)))
    assert [child.url for child in rows[0].children] == [
        COMMENT_URL,
        console_url(late_build.build),
    ]


def test_table_rows_build_comment_is_child() -> None:
    comment = _comment("note", url=COMMENT_URL)
    entry = BuildEntry(_build(7, T0), "implement", (comment,))
    rows = table_rows(_timeline((_period(builds=(entry,)), entry)))
    period_build = rows[0].children[0]
    top_build = rows[1]
    for build_row in (period_build, top_build):
        assert [child.url for child in build_row.children] == [COMMENT_URL]
        assert build_row.children[0].cells == row_cells(comment, NOW)


def test_timeline_text_comments() -> None:
    untrusted = _comment(
        "secret first\nsecret second",
        author="mallory",
        trusted=False,
        url=COMMENT_URL,
    )
    build_comment = _comment("under build", url=COMMENT_URL + "0")
    entry = BuildEntry(
        _build(7, T0 + timedelta(minutes=1)), "implement", (build_comment,)
    )
    period = _period(builds=(entry,), comments=(untrusted,))
    top = _comment("top note", at=NOW, url=COMMENT_URL + "1")
    text = timeline_text(_timeline((period, top)))
    lines = text.splitlines()

    assert "secret" not in text
    assert "[untrusted @mallory] body withheld" in text
    for url in (COMMENT_URL, COMMENT_URL + "0", COMMENT_URL + "1"):
        assert url in text
    assert any(
        line.startswith("    comment: ") and line.endswith(f"  {COMMENT_URL}")
        for line in lines
    )
    assert any(
        line.startswith("    build: ") and console_url(entry.build) in line
        for line in lines
    )
    assert any(
        line.startswith("        comment: ") and "under build" in line for line in lines
    )
    assert (
        "  |  ".join(row_cells(top, NOW, withhold=True)) + (f"  {COMMENT_URL}1")
        in lines
    )


PR_ROW = PrEvent(T0 + timedelta(minutes=30), "opened", "#12", "alice", PR_URL)


def test_table_rows_pr_row_links_to_pr() -> None:
    rows = table_rows(_timeline((PR_ROW,)))
    assert len(rows) == 1
    row = rows[0]
    assert row.cells == row_cells(PR_ROW, NOW)
    assert row.url == PR_URL
    assert row.tooltip == PR_URL
    assert row.children == ()


def test_timeline_text_pr_row_ends_with_url() -> None:
    lines = timeline_text(_timeline((PR_ROW,))).splitlines()
    expected = "  |  ".join(row_cells(PR_ROW, NOW)) + f"  {PR_URL}"
    assert expected in lines


def test_timeline_text_without_rows() -> None:
    lines = timeline_text(_timeline(github_error="boom")).splitlines()
    assert lines == [f"Issue timeline as of {_local(NOW)}", "GitHub: boom"]


# --- timeline_json ----------------------------------------------------------


def _json(timeline: IssueTimeline) -> Any:
    return json.loads(timeline_json(timeline))


def test_timeline_json_top_level() -> None:
    data = _json(TIMELINE)
    assert data["kind"] == "IssueTimeline"
    assert set(data) == {
        "kind",
        "rows",
        "now",
        "github_error",
        "jenkins_error",
        "jenkins_note",
        "comments_error",
        "github_not_found",
    }
    assert data["now"] == "2026-01-01T13:00:00+00:00"
    assert data["github_not_found"] is False


def test_timeline_json_row_kinds_and_nesting() -> None:
    busy, close, top = _json(TIMELINE)["rows"]
    assert [busy["kind"], close["kind"], top["kind"]] == [
        "Period",
        "StateChange",
        "BuildEntry",
    ]
    assert top["build"]["kind"] == "BuildInfo"
    assert top["build"]["number"] == 20
    assert top["step"] == "create-plan"
    assert [child["kind"] for child in busy["builds"]] == ["BuildEntry", "BuildEntry"]
    assert [child["build"]["number"] for child in busy["builds"]] == [10, 11]
    assert busy["builds"][1]["build"]["status"] == "failure"
    assert busy["bot_build"] is None
    assert close == {
        "kind": "StateChange",
        "at": "2026-01-01T11:00:00+00:00",
        "event": "closed",
        "actor": "alice",
    }


def test_timeline_json_bot_build_is_nested() -> None:
    period = _period(from_label=P06, role="bot", bot_build=_entry(2935))
    row = _json(_timeline((period,)))["rows"][0]
    assert row["bot_build"]["kind"] == "BuildEntry"
    assert row["bot_build"]["build"]["kind"] == "BuildInfo"
    assert row["bot_build"]["build"]["number"] == 2935


def test_timeline_json_durations_in_seconds() -> None:
    rows = _json(_timeline((_period(), _period(duration=None))))["rows"]
    assert rows[0]["duration"] == 300.0
    assert rows[1]["duration"] is None


def test_timeline_json_times_in_utc() -> None:
    plus_two = timezone(timedelta(hours=2))
    start = datetime(2026, 1, 1, 12, 0, 0, tzinfo=plus_two)
    row = _json(_timeline((_period(start=start),)))["rows"][0]
    assert row["start"] == "2026-01-01T10:00:00+00:00"


def test_timeline_json_part_errors_and_note() -> None:
    data = _json(
        _timeline(github_error="boom", jenkins_error="down", jenkins_note="searched")
    )
    assert data["github_error"] == "boom"
    assert data["jenkins_error"] == "down"
    assert data["jenkins_note"] == "searched"
    assert data["comments_error"] is None


def test_timeline_json_comments_error() -> None:
    assert _json(_timeline(comments_error="limited"))["comments_error"] == "limited"


def test_timeline_json_comment_rows() -> None:
    failure_comment = _comment("## ❌ ...", failure=_failure(), url=COMMENT_URL)
    entry = BuildEntry(_build(7, T0), "implement", (failure_comment,))
    plain = _comment("note", url=COMMENT_URL + "1")
    period = _period(builds=(entry,), comments=(plain,))
    row = _json(_timeline((period,)))["rows"][0]

    assert row["comments"] == [
        {
            "kind": "CommentEntry",
            "at": "2026-01-01T10:00:00+00:00",
            "author": "alice",
            "body": "note",
            "url": COMMENT_URL + "1",
            "trusted": True,
            "failure": None,
        }
    ]
    nested = row["builds"][0]["comments"][0]
    assert nested["kind"] == "CommentEntry"
    assert nested["failure"] == {
        "kind": "FailureComment",
        "title": "Implementation",
        "failure_kind": "Failed",
        "error": "boom",
        "reason": None,
        "build_url": None,
    }


def test_timeline_json_withholds_untrusted_body() -> None:
    untrusted = _comment("secret body", author="mallory", trusted=False)
    text = timeline_json(_timeline((untrusted,)))
    row = json.loads(text)["rows"][0]

    assert "secret" not in text
    assert row["body"] == "[untrusted @mallory] body withheld"
    assert row["trusted"] is False


def test_timeline_json_github_not_found() -> None:
    timeline = IssueTimeline((), NOW, "not found", None, None, github_not_found=True)
    assert _json(timeline)["github_not_found"] is True


def test_timeline_json_is_one_line() -> None:
    assert "\n" not in timeline_json(TIMELINE)


@dataclass(frozen=True)
class _KindRow:
    kind: str


def test_to_json_rejects_field_named_kind() -> None:
    with pytest.raises(ValueError, match="_KindRow"):
        _to_json(_KindRow("opened"))


def test_timeline_json_rejects_row_with_field_named_kind() -> None:
    row: Any = _KindRow("opened")
    with pytest.raises(ValueError, match="'kind' is reserved"):
        timeline_json(_timeline((row,)))
