"""Tests for services.issue_timeline.load: ``load_timeline`` with faked GitHub and Jenkins."""

from __future__ import annotations

import dataclasses
import logging
import os
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.jenkins_operations.client_base import (
    JenkinsError,
    JenkinsTimeoutError,
)
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    CommentData,
    GithubException,
    GitHubRateLimitError,
    IssueEventType,
    IssueIdentityMismatchError,
)
from mcp_coder.services.issue_timeline import load
from mcp_coder.services.issue_timeline.load import (
    BUILDS_CAP_HISTORY,
    BUILDS_SEARCHED,
    HISTORY_EVENT_TYPES,
    rate_limit_text,
)
from mcp_coder.services.issue_timeline.timeline import (
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    Period,
    StateChange,
    TimelineRow,
    build_timeline,
    changes_from_events,
    comment_entry,
)
from mcp_coder.workflow_utils.failure_handling import build_failure_comment
from tests.services.issue_timeline._fakes import (
    EVENTS,
    JOB,
    NOTE,
    NOW,
    OWN_BUILD,
    OWN_ENTRIES,
    PAUSED_UNTIL,
    T0,
    UNNAMED_BUILD,
    URL,
    Fakes,
    _build,
    _iso,
    _load,
    _warnings,
)

_FAILURE_MODULE = "mcp_coder.workflow_utils.failure_handling"


def _comment_data(
    at: datetime,
    body: str = "text",
    author: str = "alice",
    association: str = "OWNER",
    comment_id: int = 1,
) -> CommentData:
    return {
        "id": comment_id,
        "body": body,
        "user": author,
        "created_at": _iso(at),
        "updated_at": _iso(at),
        "url": f"https://github.com/owner/repo/issues/1#issuecomment-{comment_id}",
        "author_association": association,
    }


def _failure_body() -> str:
    """Return a workflow failure comment naming ``OWN_BUILD``."""
    with (
        patch(f"{_FAILURE_MODULE}._branch_head", return_value=("feat", "abc1234")),
        patch.dict(
            os.environ,
            {"BUILD_URL": "https://jenkins/job/Windows-Agents/job/Executor/5/"},
            clear=True,
        ),
    ):
        return build_failure_comment(
            Path("/fake/project"),
            title="Implementation",
            kind="Failed",
            fields=[("Error", "boom")],
        )


EXPECTED_EVENT_ROWS = build_timeline(changes_from_events(EVENTS), [], NOW)


def _page(first_number: int, count: int, newest: datetime) -> list[BuildInfo]:
    """Return ``count`` builds of another issue, newest first, 1 s apart."""
    return [
        _build(
            first_number - i,
            newest - timedelta(seconds=i),
            "repo - #2 - implement",
            f"repo - #2 - implement - #{first_number - i}",
        )
        for i in range(count)
    ]


def _builds_only(timeline: IssueTimeline) -> list[TimelineRow]:
    return [row for row in timeline.rows if isinstance(row, BuildEntry)]


def test_load_timeline_both_parts_ok(fakes: Fakes) -> None:
    timeline = _load()

    assert fakes.github.constructed == [URL]
    assert fakes.github.calls == [(1, list(HISTORY_EVENT_TYPES))]
    assert fakes.prs.calls == [(fakes.github, 1)]
    assert timeline.pr_error is None
    assert set(HISTORY_EVENT_TYPES) == {
        IssueEventType.LABELED,
        IssueEventType.UNLABELED,
        IssueEventType.CLOSED,
        IssueEventType.REOPENED,
    }
    assert fakes.factory.calls == 1
    assert fakes.client.calls == [([JOB], BUILDS_SEARCHED)]
    assert fakes.client.range_calls == []
    assert BUILDS_SEARCHED == 100
    assert BUILDS_CAP_HISTORY == 1000
    assert timeline == IssueTimeline(
        rows=build_timeline(changes_from_events(EVENTS), OWN_ENTRIES, NOW),
        now=NOW,
        github_error=None,
        jenkins_error=None,
        jenkins_note=NOTE,
    )
    assert _builds_only(timeline) == OWN_ENTRIES
    assert any(
        isinstance(row, StateChange) and row.event == "closed" for row in timeline.rows
    )


def test_load_timeline_engine_pause_skips_github(fakes: Fakes) -> None:
    timeline = _load(paused_until=PAUSED_UNTIL)

    assert not fakes.github.constructed
    assert timeline.github_error == rate_limit_text(PAUSED_UNTIL)
    assert (
        timeline.github_error == f"rate limited until {PAUSED_UNTIL.astimezone():%H:%M}"
    )
    assert timeline.jenkins_error is None
    assert timeline.jenkins_note == NOTE
    assert timeline.rows == tuple(OWN_ENTRIES)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        pytest.param(
            GitHubRateLimitError("x", reset_at=PAUSED_UNTIL),
            f"rate limited until {PAUSED_UNTIL.astimezone():%H:%M}",
            id="rate-limit-with-reset",
        ),
        pytest.param(
            GitHubRateLimitError("x", reset_at=None),
            "rate limited (reset time unknown)",
            id="rate-limit-without-reset",
        ),
        pytest.param(
            IssueIdentityMismatchError("Issue #1 was transferred to owner/elsewhere"),
            "Issue #1 was transferred to owner/elsewhere",
            id="identity-mismatch",
        ),
        pytest.param(RuntimeError("boom"), "boom", id="other-error"),
    ],
)
def test_load_timeline_github_errors(
    fakes: Fakes, error: Exception, expected: str
) -> None:
    fakes.github.error = error

    timeline = _load()

    assert timeline.github_error == expected
    assert timeline.jenkins_error is None
    assert timeline.jenkins_note == NOTE
    assert timeline.rows == tuple(OWN_ENTRIES)


def test_load_timeline_issue_manager_constructor_error(fakes: Fakes) -> None:
    fakes.github.init_error = ValueError("GitHub token not configured")

    timeline = _load()

    assert timeline.github_error == "GitHub token not configured"
    assert not fakes.github.calls
    assert timeline.rows == tuple(OWN_ENTRIES)


@pytest.mark.parametrize("status", [404, 410])
def test_load_timeline_github_not_found(fakes: Fakes, status: int) -> None:
    error = GithubException(status, {"message": "Not Found"})
    fakes.github.error = error

    timeline = _load()

    assert timeline.github_not_found is True
    assert timeline.github_error == str(error)
    assert timeline.jenkins_error is None
    assert timeline.jenkins_note == NOTE
    assert timeline.rows == tuple(OWN_ENTRIES)


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(
            GithubException(500, {"message": "Server Error"}), id="github-500"
        ),
        pytest.param(
            IssueIdentityMismatchError("Issue #1 was transferred to owner/elsewhere"),
            id="identity-mismatch",
        ),
        pytest.param(GitHubRateLimitError("x", reset_at=PAUSED_UNTIL), id="rate-limit"),
        pytest.param(RuntimeError("boom"), id="other-error"),
    ],
)
def test_load_timeline_github_failure_is_not_not_found(
    fakes: Fakes, error: Exception
) -> None:
    fakes.github.error = error

    timeline = _load()

    assert timeline.github_error is not None
    assert timeline.github_not_found is False


def test_load_timeline_github_ok_is_not_not_found(fakes: Fakes) -> None:
    assert _load().github_not_found is False


def test_rate_limit_text_without_reset() -> None:
    assert rate_limit_text(None) == "rate limited (reset time unknown)"


def test_load_timeline_without_executor_job_path(fakes: Fakes) -> None:
    timeline = _load(job=None)

    assert fakes.factory.calls == 0
    assert timeline.jenkins_error == "no executor_job_path for repo"
    assert timeline.jenkins_note is None
    assert timeline.github_error is None
    assert timeline.rows == EXPECTED_EVENT_ROWS


@pytest.mark.parametrize(
    ("factory_error", "client_error", "expected"),
    [
        pytest.param(
            ValueError("Jenkins not configured"),
            None,
            "Jenkins not configured",
            id="client-creation",
        ),
        pytest.param(
            None,
            JenkinsError("Failed to list builds under 'A/Executor'"),
            "Failed to list builds under 'A/Executor'",
            id="overview-request",
        ),
    ],
)
def test_load_timeline_jenkins_errors(
    fakes: Fakes,
    caplog: pytest.LogCaptureFixture,
    factory_error: Exception | None,
    client_error: Exception | None,
    expected: str,
) -> None:
    fakes.factory.error = factory_error
    fakes.client.error = client_error

    with caplog.at_level(logging.WARNING, logger=load.__name__):
        timeline = _load()

    assert timeline.jenkins_error == expected
    assert timeline.jenkins_note is None
    assert timeline.github_error is None
    assert timeline.rows == EXPECTED_EVENT_ROWS
    warnings = [
        r
        for r in caplog.records
        if r.name == load.__name__ and r.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert JOB in warnings[0].getMessage()
    assert expected in warnings[0].getMessage()


def test_load_timeline_both_parts_failing(fakes: Fakes) -> None:
    fakes.github.error = RuntimeError("github down")
    fakes.client.error = JenkinsError("jenkins down")

    timeline = _load()

    assert timeline == IssueTimeline((), NOW, "github down", "jenkins down", None)


def _all_comments(rows: Iterable[TimelineRow]) -> list[CommentEntry]:
    """Return every comment in the row tree: top level, under periods and builds."""
    found: list[CommentEntry] = []
    for row in rows:
        if isinstance(row, CommentEntry):
            found.append(row)
        elif isinstance(row, BuildEntry):
            found.extend(row.comments)
        elif isinstance(row, Period):
            found.extend(row.comments)
            for build in row.builds:
                found.extend(build.comments)
    return found


COMMENTS = [
    _comment_data(T0 + timedelta(minutes=2), "plain note", comment_id=1),
    _comment_data(T0 + timedelta(minutes=6), _failure_body(), comment_id=2),
]


def test_load_timeline_comments_loaded(fakes: Fakes) -> None:
    fakes.github.comments = COMMENTS

    timeline = _load()

    assert fakes.github.constructed == [URL]
    assert fakes.github.comment_calls == [1]
    entries = [comment_entry(c, True) for c in COMMENTS]
    assert timeline.rows == build_timeline(
        changes_from_events(EVENTS), OWN_ENTRIES, NOW, comments=entries
    )
    assert timeline.comments_error is None
    assert timeline.github_error is None
    assert len(_all_comments(timeline.rows)) == 2
    own = next(
        row
        for row in _all_comments(timeline.rows)
        if row.url.endswith("issuecomment-2")
    )
    assert own.failure is not None


def test_load_timeline_comment_trust(fakes: Fakes) -> None:
    body = _failure_body()
    fakes.github.comments = [
        _comment_data(T0, body, "trusted-login", "NONE", comment_id=1),
        _comment_data(T0, body, "mallory", "NONE", comment_id=2),
    ]

    timeline = _load()

    by_author = {c.author: c for c in _all_comments(timeline.rows)}
    assert by_author["trusted-login"].trusted
    assert by_author["trusted-login"].failure is not None
    assert not by_author["mallory"].trusted
    assert by_author["mallory"].failure is None


def test_load_timeline_comments_error_alone(fakes: Fakes) -> None:
    fakes.github.comments_error = RuntimeError("boom")

    timeline = _load()

    assert timeline.comments_error == "boom"
    assert timeline.github_error is None
    assert any(isinstance(row, StateChange) for row in timeline.rows)
    assert not _all_comments(timeline.rows)


def test_load_timeline_comments_rate_limit(fakes: Fakes) -> None:
    fakes.github.comments_error = GitHubRateLimitError("x", reset_at=PAUSED_UNTIL)

    timeline = _load()

    assert timeline.comments_error == rate_limit_text(PAUSED_UNTIL)
    assert timeline.github_error is None


def test_load_timeline_events_rate_limit_skips_comments(fakes: Fakes) -> None:
    fakes.github.error = GitHubRateLimitError("x", reset_at=PAUSED_UNTIL)
    fakes.github.comments = COMMENTS

    timeline = _load()

    assert not fakes.github.comment_calls
    assert timeline.github_error == rate_limit_text(PAUSED_UNTIL)
    assert timeline.comments_error == timeline.github_error
    assert timeline.rows == tuple(OWN_ENTRIES)


def test_load_timeline_events_error_still_requests_comments(fakes: Fakes) -> None:
    fakes.github.error = RuntimeError("events down")
    fakes.github.comments = COMMENTS

    timeline = _load()

    assert fakes.github.comment_calls == [1]
    assert timeline.github_error == "events down"
    assert timeline.comments_error is None
    assert len(_all_comments(timeline.rows)) == 2


def test_load_timeline_pause_sets_both_reasons(fakes: Fakes) -> None:
    timeline = _load(paused_until=PAUSED_UNTIL)

    assert not fakes.github.constructed
    assert not fakes.github.comment_calls
    assert timeline.github_error == rate_limit_text(PAUSED_UNTIL)
    assert timeline.comments_error == timeline.github_error


def test_load_timeline_constructor_error_sets_both_reasons(fakes: Fakes) -> None:
    fakes.github.init_error = ValueError("GitHub token not configured")

    timeline = _load()

    assert timeline.github_error == "GitHub token not configured"
    assert timeline.comments_error == "GitHub token not configured"
    assert not fakes.github.calls
    assert not fakes.github.comment_calls


def test_issue_timeline_is_frozen() -> None:
    timeline = IssueTimeline((), NOW, None, None, None)

    with pytest.raises(dataclasses.FrozenInstanceError):
        timeline.now = T0  # type: ignore[misc]


PAGE1_NEWEST = T0 + timedelta(hours=1)


def test_load_timeline_loads_older_builds(fakes: Fakes) -> None:
    page1 = _page(2000, 100, PAGE1_NEWEST)
    fakes.client.builds = page1
    fakes.client.older = [page1[-1], OWN_BUILD]

    timeline = _load()

    assert fakes.client.range_calls == [(JOB, 100, 1000)]
    assert fakes.factory.calls == 1
    assert _builds_only(timeline) == [BuildEntry(OWN_BUILD, "implement")]
    assert timeline.jenkins_error is None
    assert timeline.jenkins_note == f"searched the newest 101 builds of {JOB}"


@pytest.mark.parametrize(
    "case",
    [
        "issue-start-reached",
        "github-failed",
        "github-paused",
        "no-status-events",
        "short-page",
    ],
)
def test_load_timeline_one_page(fakes: Fakes, case: str) -> None:
    fakes.client.builds = _page(2000, 100, PAGE1_NEWEST)
    paused_until: datetime | None = None
    if case == "issue-start-reached":
        fakes.client.builds = _page(2000, 100, T0 + timedelta(seconds=50))
    elif case == "github-failed":
        fakes.github.error = RuntimeError("github down")
    elif case == "github-paused":
        paused_until = PAUSED_UNTIL
    elif case == "no-status-events":
        fakes.github.events = [EVENTS[1]]
    elif case == "short-page":
        fakes.client.builds = _page(2000, 99, PAGE1_NEWEST)

    timeline = _load(paused_until=paused_until)

    assert fakes.client.range_calls == []
    assert timeline.jenkins_error is None
    assert timeline.jenkins_note == (
        f"searched the newest {len(fakes.client.builds)} builds of {JOB}"
    )


@pytest.mark.parametrize("cut", [True, False], ids=["cap-reached", "start-reached"])
def test_load_timeline_cap(fakes: Fakes, cut: bool) -> None:
    fakes.client.builds = _page(2000, 100, PAGE1_NEWEST)
    older_newest = (
        PAGE1_NEWEST - timedelta(seconds=100) if cut else T0 + timedelta(seconds=800)
    )
    fakes.client.older = _page(1900, 900, older_newest)
    oldest = fakes.client.older[-1].timestamp

    timeline = _load()

    assert fakes.client.range_calls == [(JOB, 100, 1000)]
    assert (oldest > T0) is cut
    base = f"searched the newest 1000 builds of {JOB}"
    if cut:
        assert timeline.jenkins_note == (
            f"{base}; builds before {oldest.astimezone():%Y-%m-%d %H:%M} not loaded"
        )
    else:
        assert timeline.jenkins_note == base


@pytest.mark.parametrize(
    ("error", "suffix"),
    [
        pytest.param(
            JenkinsTimeoutError("Failed to list builds: timed out"),
            "; older builds not loaded (Jenkins timed out); rerun",
            id="timeout",
        ),
        pytest.param(
            JenkinsError("boom"), "; older builds not loaded: boom", id="other-error"
        ),
    ],
)
def test_load_timeline_second_request_fails(
    fakes: Fakes, caplog: pytest.LogCaptureFixture, error: Exception, suffix: str
) -> None:
    page1 = [*_page(2000, 98, PAGE1_NEWEST), OWN_BUILD, UNNAMED_BUILD]
    assert len(page1) == BUILDS_SEARCHED
    assert all(build.timestamp > T0 for build in page1)
    fakes.client.builds = page1
    fakes.client.older_error = error

    with caplog.at_level(logging.WARNING, logger=load.__name__):
        timeline = _load()

    assert fakes.client.range_calls == [(JOB, 100, 1000)]
    assert timeline.jenkins_error is None
    assert timeline.jenkins_note == f"searched the newest 100 builds of {JOB}{suffix}"
    assert _builds_only(timeline) == OWN_ENTRIES
    assert len(_warnings(caplog)) == 1
