"""Tests for hub.core.history: ``load_history`` with faked GitHub and Jenkins."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mcp_coder.hub.core import history
from mcp_coder.hub.core.footer.base import hhmm
from mcp_coder.hub.core.history import (
    BUILDS_SEARCHED,
    HISTORY_EVENT_TYPES,
    BuildEntry,
    HistoryEntry,
    HistoryPayload,
    StateChange,
    StatusChange,
    load_history,
    rate_limit_text,
)
from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    EventData,
    GitHubRateLimitError,
    IssueEventType,
    IssueIdentityMismatchError,
)
from tests.hub.conftest import make_repo_ref

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)


def _iso(at: datetime) -> str:
    return at.isoformat()


def _event(
    event: str, label: str | None, created_at: str, actor: str | None = "alice"
) -> EventData:
    return {"event": event, "label": label, "created_at": created_at, "actor": actor}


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


# --- load_history ------------------------------------------------------------

KEY: IssueKey = ("owner/repo", 1)
JOB = "A/Executor"
PAUSED_UNTIL = T0 + timedelta(hours=1)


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
    """Records ``get_builds_overview`` calls; returns or raises a scripted outcome."""

    def __init__(
        self, builds: Iterable[BuildInfo] = (), error: Exception | None = None
    ) -> None:
        self.builds = list(builds)
        self.error = error
        self.calls: list[tuple[list[str], int]] = []

    def get_builds_overview(
        self, paths: Iterable[str], recent_limit: int
    ) -> list[BuildInfo]:
        """Record the paths and limit; raise ``error`` or return the builds."""
        self.calls.append((list(paths), recent_limit))
        if self.error is not None:
            raise self.error
        return list(self.builds)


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


def _registry(job: str | None = JOB) -> RepoRegistry:
    return RepoRegistry(
        refs=(
            dataclasses.replace(make_repo_ref("repo"), executor_job_path=job),
            dataclasses.replace(make_repo_ref("repo2", 1), executor_job_path=job),
        )
    )


def _named(
    number: int, ts: datetime, label: str | None, display_name: str
) -> BuildInfo:
    return dataclasses.replace(
        _build(number, ts), label=label, display_name=display_name
    )


EVENTS = [
    _event("labeled", "status-01:created", _iso(T0)),
    _event("closed", None, _iso(T0 + timedelta(minutes=10)), "bob"),
]
OWN_BUILD = _named(
    5,
    T0 + timedelta(minutes=5),
    "repo - #1 - implement",
    "repo - #1 - implement - #5",
)
UNNAMED_BUILD = _named(7, T0 + timedelta(minutes=20), "repo - #1 - implement", "#7")
BUILDS = [
    UNNAMED_BUILD,
    _named(6, T0, "repo - #2 - implement", "repo - #2 - implement - #6"),
    _named(8, T0, "repo2 - #1 - plan", "repo2 - #1 - plan - #8"),
    _named(9, T0, None, "repo - main - test"),
    OWN_BUILD,
]
EXPECTED_EVENTS: tuple[HistoryEntry, ...] = (
    StatusChange(T0, None, "status-01:created", "alice"),
    StateChange(T0 + timedelta(minutes=10), "closed", "bob"),
)
NOTE = f"searched the newest 100 builds of {JOB}"


class Fakes:
    """The installed GitHub and Jenkins fakes."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.github = FakeIssueManager(EVENTS)
        self.client = FakeClient(BUILDS)
        self.factory = ClientFactory(self.client)
        monkeypatch.setattr(history, "IssueManager", self.github)
        monkeypatch.setattr(history, "create_jenkins_client", self.factory)


@pytest.fixture(name="fakes")
def fixture_fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    return Fakes(monkeypatch)


def _load(
    registry: RepoRegistry | None = None,
    repo: str = "repo",
    paused_until: datetime | None = None,
) -> HistoryPayload:
    return load_history(
        registry if registry is not None else _registry(),
        RepoName(repo),
        KEY,
        paused_until,
    )


def _builds_only(payload: HistoryPayload) -> list[HistoryEntry]:
    return [e for e in payload.entries if isinstance(e, BuildEntry)]


def _events_only(payload: HistoryPayload) -> tuple[HistoryEntry, ...]:
    return tuple(e for e in payload.entries if not isinstance(e, BuildEntry))


def test_load_history_both_parts_ok(fakes: Fakes) -> None:
    payload = _load()

    assert fakes.github.constructed == ["https://github.com/owner/repo"]
    assert fakes.github.calls == [(1, list(HISTORY_EVENT_TYPES))]
    assert set(HISTORY_EVENT_TYPES) == {
        IssueEventType.LABELED,
        IssueEventType.UNLABELED,
        IssueEventType.CLOSED,
        IssueEventType.REOPENED,
    }
    assert fakes.factory.calls == 1
    assert fakes.client.calls == [([JOB], 100)]
    assert BUILDS_SEARCHED == 100
    assert payload == HistoryPayload(
        entries=(
            StatusChange(T0, None, "status-01:created", "alice"),
            BuildEntry(OWN_BUILD, "implement"),
            StateChange(T0 + timedelta(minutes=10), "closed", "bob"),
            BuildEntry(UNNAMED_BUILD, "implement"),
        ),
        github_error=None,
        jenkins_error=None,
        jenkins_note=NOTE,
    )


def test_load_history_engine_pause_skips_github(fakes: Fakes) -> None:
    payload = _load(paused_until=PAUSED_UNTIL)

    assert not fakes.github.constructed
    assert payload.github_error == rate_limit_text(PAUSED_UNTIL)
    assert payload.github_error == f"rate limited until {hhmm(PAUSED_UNTIL)}"
    assert payload.jenkins_error is None
    assert payload.jenkins_note == NOTE
    assert _builds_only(payload) == [
        BuildEntry(OWN_BUILD, "implement"),
        BuildEntry(UNNAMED_BUILD, "implement"),
    ]
    assert not _events_only(payload)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        pytest.param(
            GitHubRateLimitError("x", reset_at=PAUSED_UNTIL),
            f"rate limited until {hhmm(PAUSED_UNTIL)}",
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
def test_load_history_github_errors(
    fakes: Fakes, error: Exception, expected: str
) -> None:
    fakes.github.error = error

    payload = _load()

    assert payload.github_error == expected
    assert payload.jenkins_error is None
    assert payload.jenkins_note == NOTE
    assert len(_builds_only(payload)) == 2
    assert not _events_only(payload)


def test_load_history_issue_manager_constructor_error(fakes: Fakes) -> None:
    fakes.github.init_error = ValueError("GitHub token not configured")

    payload = _load()

    assert payload.github_error == "GitHub token not configured"
    assert not fakes.github.calls
    assert len(_builds_only(payload)) == 2


def test_rate_limit_text_without_reset() -> None:
    assert rate_limit_text(None) == "rate limited (reset time unknown)"


def test_load_history_without_executor_job_path(fakes: Fakes) -> None:
    payload = _load(registry=_registry(job=None))

    assert fakes.factory.calls == 0
    assert payload.jenkins_error == "no executor_job_path for repo"
    assert payload.jenkins_note is None
    assert payload.github_error is None
    assert payload.entries == EXPECTED_EVENTS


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
def test_load_history_jenkins_errors(
    fakes: Fakes,
    caplog: pytest.LogCaptureFixture,
    factory_error: Exception | None,
    client_error: Exception | None,
    expected: str,
) -> None:
    fakes.factory.error = factory_error
    fakes.client.error = client_error

    with caplog.at_level(logging.WARNING, logger=history.__name__):
        payload = _load()

    assert payload.jenkins_error == expected
    assert payload.jenkins_note is None
    assert payload.github_error is None
    assert payload.entries == EXPECTED_EVENTS
    warnings = [
        r
        for r in caplog.records
        if r.name == history.__name__ and r.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert JOB in warnings[0].getMessage()
    assert expected in warnings[0].getMessage()


def test_load_history_both_parts_failing(fakes: Fakes) -> None:
    fakes.github.error = RuntimeError("github down")
    fakes.client.error = JenkinsError("jenkins down")

    payload = _load()

    assert payload == HistoryPayload((), "github down", "jenkins down", None)


def test_load_history_repo_not_configured(fakes: Fakes) -> None:
    payload = _load(repo="other")

    reason = "repo other not configured"
    assert payload == HistoryPayload((), reason, reason, None)
    assert not fakes.github.constructed
    assert fakes.factory.calls == 0
