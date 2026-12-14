"""Tests for services.issue_timeline.load: ``load_timeline`` with faked GitHub and Jenkins."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mcp_coder.jenkins_operations.client_base import (
    JenkinsError,
    JenkinsTimeoutError,
)
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    EventData,
    GitHubRateLimitError,
    IssueEventType,
    IssueIdentityMismatchError,
)
from mcp_coder.services.issue_timeline import load
from mcp_coder.services.issue_timeline.load import (
    BUILDS_CAP_HISTORY,
    BUILDS_SEARCHED,
    HISTORY_EVENT_TYPES,
    load_timeline,
    rate_limit_text,
)
from mcp_coder.services.issue_timeline.timeline import (
    BuildEntry,
    IssueTimeline,
    StateChange,
    TimelineRow,
    build_timeline,
    changes_from_events,
)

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
    ) -> None:
        self.events = list(events)
        self.error = error
        self.init_error = init_error
        self.constructed: list[str] = []
        self.calls: list[tuple[int, Any]] = []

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
EXPECTED_EVENT_ROWS = build_timeline(changes_from_events(EVENTS), [], NOW)
NOTE = f"searched the newest {len(BUILDS)} builds of {JOB}"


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


class Fakes:
    """The installed GitHub and Jenkins fakes."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.github = FakeIssueManager(EVENTS)
        self.client = FakeClient(BUILDS)
        self.factory = ClientFactory(self.client)
        monkeypatch.setattr(load, "IssueManager", self.github)
        monkeypatch.setattr(load, "create_jenkins_client", self.factory)


@pytest.fixture(name="fakes")
def fixture_fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    return Fakes(monkeypatch)


def _load(job: str | None = JOB, paused_until: datetime | None = None) -> IssueTimeline:
    return load_timeline("repo", URL, job, 1, paused_until, NOW)


def _builds_only(timeline: IssueTimeline) -> list[TimelineRow]:
    return [row for row in timeline.rows if isinstance(row, BuildEntry)]


def test_load_timeline_both_parts_ok(fakes: Fakes) -> None:
    timeline = _load()

    assert fakes.github.constructed == [URL]
    assert fakes.github.calls == [(1, list(HISTORY_EVENT_TYPES))]
    assert set(HISTORY_EVENT_TYPES) == {
        IssueEventType.LABELED,
        IssueEventType.UNLABELED,
        IssueEventType.CLOSED,
        IssueEventType.REOPENED,
    }
    assert fakes.factory.calls == 1
    assert fakes.client.calls == [([JOB], BUILDS_SEARCHED)]
    assert fakes.client.range_calls == []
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


def test_issue_timeline_is_frozen() -> None:
    timeline = IssueTimeline((), NOW, None, None, None)

    with pytest.raises(dataclasses.FrozenInstanceError):
        timeline.now = T0  # type: ignore[misc]


PAGE1_NEWEST = T0 + timedelta(hours=1)


def _warnings(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        r
        for r in caplog.records
        if r.name == load.__name__ and r.levelno == logging.WARNING
    ]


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
