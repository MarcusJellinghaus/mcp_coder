"""Tests for services.issue_timeline.load: closing-PR events and their lookup."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    IssueIdentityMismatchError,
    IssuePR,
    IssuePRs,
)
from mcp_coder.services.issue_timeline import load
from mcp_coder.services.issue_timeline.load import (
    PR_LOOKUP_FAILED,
    pr_events,
    rate_limit_text,
)
from mcp_coder.services.issue_timeline.timeline import (
    PrEvent,
    build_timeline,
    changes_from_events,
)
from tests.services.issue_timeline._fakes import (
    CLOSED,
    EVENTS,
    MERGED,
    NOTE,
    NOW,
    OWN_ENTRIES,
    PAUSED_UNTIL,
    URL,
    Fakes,
    _load,
    _pr,
    _warnings,
)


@pytest.mark.parametrize(
    ("pr", "expected_kinds"),
    [
        pytest.param(
            _pr(state="merged", merged_at=MERGED, closed_at=MERGED),
            ["opened", "merged"],
            id="merged-no-closed-row",
        ),
        pytest.param(
            _pr(state="closed", closed_at=CLOSED), ["opened", "closed"], id="closed"
        ),
        pytest.param(_pr(state="open"), ["opened"], id="open"),
        pytest.param(
            _pr(state="merged", created_at=None, merged_at=MERGED),
            ["merged"],
            id="no-created-at",
        ),
        pytest.param(
            _pr(state="merged", merged_at="not a time"),
            ["opened"],
            id="unparseable-merged-at",
        ),
    ],
)
def test_pr_events_kinds(pr: IssuePR, expected_kinds: list[str]) -> None:
    events = pr_events(IssuePRs(prs=(pr,)), URL)

    assert [event.kind for event in events] == expected_kinds
    for event in events:
        assert event.at.utcoffset() == timedelta(0)
        assert event.role == "human"


def test_pr_events_times_are_aware_utc() -> None:
    pr = _pr(state="closed", closed_at=CLOSED)

    events = pr_events(IssuePRs(prs=(pr,)), URL)

    assert [event.at for event in events] == [
        datetime(2026, 1, 1, 10, 30, tzinfo=UTC),
        datetime(2026, 1, 1, 11, 5, tzinfo=UTC),
    ]


@pytest.mark.parametrize(
    ("ref", "expected_url"),
    [
        pytest.param("o/other#3", "https://github.com/o/other/pull/3", id="cross-repo"),
        pytest.param("#12", "https://github.com/owner/repo/pull/12", id="same-repo"),
    ],
)
def test_pr_events_url(ref: str, expected_url: str) -> None:
    events = pr_events(IssuePRs(prs=(_pr(ref=ref),)), URL)

    assert events == [
        PrEvent(
            datetime(2026, 1, 1, 10, 30, tzinfo=UTC),
            "opened",
            ref,
            "alice",
            expected_url,
        )
    ]


def test_pr_events_keeps_empty_author() -> None:
    events = pr_events(IssuePRs(prs=(_pr(author=""),)), URL)

    assert [event.author for event in events] == [""]


def test_pr_events_without_prs() -> None:
    assert not pr_events(IssuePRs(), URL)


def test_load_timeline_pr_lookup_failed(
    fakes: Fakes, caplog: pytest.LogCaptureFixture
) -> None:
    fakes.prs.result = None

    with caplog.at_level(logging.WARNING, logger=load.__name__):
        timeline = _load()

    assert timeline.pr_error == PR_LOOKUP_FAILED
    assert PR_LOOKUP_FAILED == "PR lookup failed"
    assert timeline.github_error is None
    assert timeline.jenkins_error is None
    assert timeline.jenkins_note == NOTE
    assert timeline.rows == build_timeline(
        changes_from_events(EVENTS), OWN_ENTRIES, NOW
    )
    warnings = _warnings(caplog)
    assert len(warnings) == 1
    assert "#1" in warnings[0].getMessage()


def test_load_timeline_with_merged_pr(fakes: Fakes) -> None:
    issue_prs = IssuePRs(prs=(_pr(state="merged", merged_at=MERGED),))
    fakes.prs.result = issue_prs
    expected_prs = pr_events(issue_prs, URL)

    timeline = _load()

    assert timeline.pr_error is None
    assert timeline.rows == build_timeline(
        changes_from_events(EVENTS), OWN_ENTRIES, NOW, prs=expected_prs
    )
    assert [row.kind for row in timeline.rows if isinstance(row, PrEvent)] == [
        "opened",
        "merged",
    ]


@pytest.mark.parametrize(
    ("paused_until", "init_error", "events_error"),
    [
        pytest.param(PAUSED_UNTIL, None, None, id="paused"),
        pytest.param(
            None, ValueError("GitHub token not configured"), None, id="constructor"
        ),
        pytest.param(
            None,
            None,
            GitHubRateLimitError("x", reset_at=PAUSED_UNTIL),
            id="rate-limit",
        ),
    ],
)
def test_load_timeline_skips_pr_lookup(
    fakes: Fakes,
    paused_until: datetime | None,
    init_error: Exception | None,
    events_error: Exception | None,
) -> None:
    fakes.github.init_error = init_error
    fakes.github.error = events_error

    timeline = _load(paused_until=paused_until)

    assert fakes.prs.calls == []
    assert timeline.github_error is not None
    assert timeline.pr_error == timeline.github_error
    if paused_until is not None:
        assert timeline.pr_error == rate_limit_text(PAUSED_UNTIL)


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(RuntimeError("boom"), id="other-error"),
        pytest.param(
            IssueIdentityMismatchError("Issue #1 was transferred to owner/elsewhere"),
            id="identity-mismatch",
        ),
    ],
)
def test_load_timeline_events_error_still_looks_up_prs(
    fakes: Fakes, error: Exception
) -> None:
    fakes.github.error = error
    fakes.prs.result = IssuePRs(prs=(_pr(),))

    timeline = _load()

    assert fakes.prs.calls == [(fakes.github, 1)]
    assert timeline.github_error == str(error)
    assert timeline.pr_error is None
    assert [row.kind for row in timeline.rows if isinstance(row, PrEvent)] == ["opened"]
