"""Tests for services.issue_timeline.render: ``timeline_json`` and ``_to_json``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from mcp_coder.services.issue_timeline.render import _to_json, timeline_json
from mcp_coder.services.issue_timeline.timeline import BuildEntry, IssueTimeline
from tests.services.issue_timeline.test_render import (
    COMMENT_URL,
    NOW,
    P06,
    PR_ROW,
    PR_URL,
    T0,
    TIMELINE,
    _build,
    _comment,
    _entry,
    _failure,
    _period,
    _timeline,
)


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
        "pr_error",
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
    assert data["pr_error"] is None


def test_timeline_json_comments_error() -> None:
    assert _json(_timeline(comments_error="limited"))["comments_error"] == "limited"


def test_timeline_json_pr_error() -> None:
    assert _json(_timeline(pr_error="PR lookup failed"))["pr_error"] == (
        "PR lookup failed"
    )


def test_timeline_json_pr_row_writes_its_kind_as_pr_kind() -> None:
    row = _json(_timeline((PR_ROW,)))["rows"][0]
    assert row == {
        "kind": "PrEvent",
        "at": "2026-01-01T10:30:00+00:00",
        "pr_kind": "opened",
        "ref": "#12",
        "author": "alice",
        "url": PR_URL,
        "role": "human",
    }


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
