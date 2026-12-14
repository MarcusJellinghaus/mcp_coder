"""Shared fakes, helpers and constants for the ``load_timeline`` tests."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    CommentData,
    EventData,
    IssuePR,
    IssuePRs,
)
from mcp_coder.services.issue_timeline import load
from mcp_coder.services.issue_timeline.load import load_timeline
from mcp_coder.services.issue_timeline.timeline import BuildEntry, IssueTimeline

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
NOW = T0 + timedelta(hours=2)
URL = "https://github.com/owner/repo"
JOB = "A/Executor"
PAUSED_UNTIL = T0 + timedelta(hours=1)


def _iso(at: datetime) -> str:
    return at.isoformat()


def _event(
    event: str, label: str | None, created_at: str, actor: str | None = "alice"
) -> EventData:
    return {"event": event, "label": label, "created_at": created_at, "actor": actor}


def _build(
    number: int, ts: datetime, label: str | None, display_name: str
) -> BuildInfo:
    return BuildInfo(
        job_path="Windows-Agents/Executor",
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status="success",
        timestamp=ts,
        duration_ms=60000,
        url=f"https://jenkins/job/Executor/{number}/",
        display_name=display_name,
        label=label,
    )


class FakeIssueManager:
    """Stands in for the ``IssueManager`` class; records constructions and calls."""

    def __init__(
        self,
        events: Iterable[EventData] = (),
        error: Exception | None = None,
        init_error: Exception | None = None,
        comments: Iterable[CommentData] = (),
        comments_error: Exception | None = None,
    ) -> None:
        self.events = list(events)
        self.error = error
        self.init_error = init_error
        self.comments = list(comments)
        self.comments_error = comments_error
        self.constructed: list[str] = []
        self.calls: list[tuple[int, Any]] = []
        self.comment_calls: list[int] = []

    def __call__(self, *, repo_url: str) -> FakeIssueManager:
        self.constructed.append(repo_url)
        if self.init_error is not None:
            raise self.init_error
        return self

    def get_issue_events(
        self, issue_number: int, event_types: Any = None
    ) -> list[EventData]:
        """Record the call; raise ``error`` or return the scripted events."""
        self.calls.append((issue_number, event_types))
        if self.error is not None:
            raise self.error
        return list(self.events)

    def get_comments(self, issue_number: int) -> list[CommentData]:
        """Record the call; raise ``comments_error`` or return the comments."""
        self.comment_calls.append(issue_number)
        if self.comments_error is not None:
            raise self.comments_error
        return list(self.comments)


class FakeClient:
    """Records the build-list calls; returns or raises a scripted outcome."""

    def __init__(
        self, builds: Iterable[BuildInfo] = (), error: Exception | None = None
    ) -> None:
        self.builds = list(builds)
        self.error = error
        self.calls: list[tuple[list[str], int]] = []
        self.older: list[BuildInfo] = []
        self.older_error: Exception | None = None
        self.range_calls: list[tuple[str, int, int]] = []

    def get_builds_overview(
        self, paths: Iterable[str], recent_limit: int
    ) -> list[BuildInfo]:
        """Record the paths and limit; raise ``error`` or return the builds."""
        self.calls.append((list(paths), recent_limit))
        if self.error is not None:
            raise self.error
        return list(self.builds)

    def get_job_builds(self, job_path: str, start: int, end: int) -> list[BuildInfo]:
        """Record the range; raise ``older_error`` or return the older builds."""
        self.range_calls.append((job_path, start, end))
        if self.older_error is not None:
            raise self.older_error
        return list(self.older)


class ClientFactory:
    """Stands in for ``create_jenkins_client``; raises ``error`` when set."""

    def __init__(self, client: FakeClient, error: Exception | None = None) -> None:
        self.client = client
        self.error = error
        self.calls = 0

    def __call__(self) -> FakeClient:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.client


NO_PRS = IssuePRs()


class FakePrLookup:
    """Stands in for ``query_issue_prs``; records calls and returns ``result``."""

    def __init__(self, result: IssuePRs | None = NO_PRS) -> None:
        self.result = result
        self.calls: list[tuple[Any, int]] = []

    def __call__(self, manager: Any, issue_number: int) -> IssuePRs | None:
        self.calls.append((manager, issue_number))
        return self.result


OPENED = "2026-01-01T10:30:00Z"
MERGED = "2026-01-01T11:00:00Z"
CLOSED = "2026-01-01T11:05:00Z"


def _pr(
    ref: str = "#12",
    state: str = "open",
    author: str = "alice",
    created_at: str | None = OPENED,
    merged_at: str | None = None,
    closed_at: str | None = None,
) -> IssuePR:
    return IssuePR(
        ref=ref,
        state=state,
        is_draft=False,
        base="main",
        author=author,
        association="OWNER",
        created_at=created_at,
        merged_at=merged_at,
        closed_at=closed_at,
    )


EVENTS = [
    _event("labeled", "status-01:created", _iso(T0)),
    _event("closed", None, _iso(T0 + timedelta(minutes=10)), "bob"),
]
OWN_BUILD = _build(
    5,
    T0 + timedelta(minutes=5),
    "repo - #1 - implement",
    "repo - #1 - implement - #5",
)
UNNAMED_BUILD = _build(7, T0 + timedelta(minutes=20), "repo - #1 - implement", "#7")
BUILDS = [
    UNNAMED_BUILD,
    _build(6, T0, "repo - #2 - implement", "repo - #2 - implement - #6"),
    _build(8, T0, "repo2 - #1 - plan", "repo2 - #1 - plan - #8"),
    _build(9, T0, None, "repo - main - test"),
    OWN_BUILD,
]
OWN_ENTRIES = [
    BuildEntry(OWN_BUILD, "implement"),
    BuildEntry(UNNAMED_BUILD, "implement"),
]
NOTE = f"searched the newest {len(BUILDS)} builds of {JOB}"


class Fakes:
    """The installed GitHub and Jenkins fakes."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.github = FakeIssueManager(EVENTS)
        self.client = FakeClient(BUILDS)
        self.factory = ClientFactory(self.client)
        self.prs = FakePrLookup()
        monkeypatch.setattr(load, "IssueManager", self.github)
        monkeypatch.setattr(load, "create_jenkins_client", self.factory)
        monkeypatch.setattr(
            load, "get_trusted_commenters", lambda: frozenset({"trusted-login"})
        )
        monkeypatch.setattr(load, "query_issue_prs", self.prs)


def _load(job: str | None = JOB, paused_until: datetime | None = None) -> IssueTimeline:
    return load_timeline("repo", URL, job, 1, paused_until, NOW)


def _warnings(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        r
        for r in caplog.records
        if r.name == load.__name__ and r.levelno == logging.WARNING
    ]
