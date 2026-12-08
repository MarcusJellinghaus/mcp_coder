"""Tests for hub.core.history: pairing, ordering and text of history entries."""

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
    build_history,
    console_url,
    entry_text,
    entry_time,
    format_duration,
    load_history,
    parse_event_time,
    rate_limit_text,
)
from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.jenkins_operations.client import JenkinsError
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


def _entry(number: int, ts: datetime, step: str = "implement") -> BuildEntry:
    return BuildEntry(_build(number, ts), step)


def _local(at: datetime) -> str:
    return at.astimezone().strftime("%Y-%m-%d %H:%M")


# --- parse_event_time -------------------------------------------------------


@pytest.mark.parametrize(
    ("created_at", "expected"),
    [
        ("2026-01-01T10:00:00Z", T0),
        ("2026-01-01T10:00:00+00:00", T0),
        ("2026-01-01T12:00:00+02:00", T0),
        ("2026-01-01T10:00:00", T0),
        ("", None),
        ("not a time", None),
    ],
)
def test_parse_event_time(created_at: str, expected: datetime | None) -> None:
    result = parse_event_time(created_at)
    assert result == expected
    if result is not None:
        assert result.tzinfo == UTC


# --- build_history: status pairing ------------------------------------------


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        pytest.param(
            [
                _event("unlabeled", "status-01:created", _iso(T0), "bob"),
                _event(
                    "labeled",
                    "status-02:planning",
                    _iso(T0 + timedelta(seconds=3)),
                    "alice",
                ),
            ],
            [
                StatusChange(
                    T0 + timedelta(seconds=3),
                    "status-01:created",
                    "status-02:planning",
                    "alice",
                )
            ],
            id="paired-within-window",
        ),
        pytest.param(
            [
                _event("unlabeled", "status-01:created", _iso(T0), "bob"),
                _event(
                    "labeled",
                    "status-02:planning",
                    _iso(T0 + timedelta(seconds=6)),
                    "alice",
                ),
            ],
            [
                StatusChange(T0, "status-01:created", None, "bob"),
                StatusChange(
                    T0 + timedelta(seconds=6), None, "status-02:planning", "alice"
                ),
            ],
            id="outside-window-unpaired",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", _iso(T0))],
            [StatusChange(T0, None, "status-01:created", "alice")],
            id="unpaired-labeled",
        ),
        pytest.param(
            [_event("unlabeled", "status-01:created", _iso(T0))],
            [StatusChange(T0, "status-01:created", None, "alice")],
            id="unpaired-unlabeled",
        ),
        pytest.param(
            [
                _event("labeled", "bug", _iso(T0)),
                _event("unlabeled", "enhancement", _iso(T0)),
                _event("labeled", "status-03f:old-name", _iso(T0)),
            ],
            [StatusChange(T0, None, "status-03f:old-name", "alice")],
            id="non-status-dropped-old-name-kept",
        ),
        pytest.param(
            [
                _event("closed", None, _iso(T0), "bob"),
                _event("reopened", None, _iso(T0 + timedelta(minutes=1)), None),
            ],
            [
                StateChange(T0, "closed", "bob"),
                StateChange(T0 + timedelta(minutes=1), "reopened", None),
            ],
            id="closed-reopened",
        ),
        pytest.param(
            [
                _event("labeled", "status-01:created", ""),
                _event("labeled", "status-02:planning", "garbage"),
                _event("labeled", "status-03:ready", _iso(T0)),
            ],
            [StatusChange(T0, None, "status-03:ready", "alice")],
            id="empty-and-malformed-time-skipped",
        ),
    ],
)
def test_build_history_events(
    events: list[EventData], expected: list[HistoryEntry]
) -> None:
    assert build_history(events, []) == expected


def test_build_history_order_independent_at_equal_time() -> None:
    first = _event("unlabeled", "status-01:created", _iso(T0), "bob")
    second = _event("labeled", "status-02:planning", _iso(T0), "bob")
    third = _event("labeled", "status-03:ready", _iso(T0), "carol")
    forward = build_history([first, second, third], [])
    backward = build_history([third, second, first], [])
    assert forward == backward


def test_build_history_prefers_same_actor_pairs() -> None:
    events = [
        _event("unlabeled", "status-01:a", _iso(T0), "alice"),
        _event("unlabeled", "status-02:b", _iso(T0), "bob"),
        _event("labeled", "status-03:c", _iso(T0), "bob"),
        _event("labeled", "status-04:d", _iso(T0), "alice"),
    ]
    result = build_history(events, [])
    assert set(result) == {
        StatusChange(T0, "status-01:a", "status-04:d", "alice"),
        StatusChange(T0, "status-02:b", "status-03:c", "bob"),
    }


def test_build_history_paired_actor_falls_back_to_unlabel_actor() -> None:
    events = [
        _event("unlabeled", "status-01:a", _iso(T0), "bob"),
        _event("labeled", "status-02:b", _iso(T0 + timedelta(seconds=1)), None),
    ]
    assert build_history(events, []) == [
        StatusChange(T0 + timedelta(seconds=1), "status-01:a", "status-02:b", "bob")
    ]


# --- build_history: builds and ordering -------------------------------------


@pytest.mark.parametrize(
    ("events", "builds", "expected"),
    [
        pytest.param([], [], [], id="both-empty"),
        pytest.param(
            [],
            [_entry(2, T0 + timedelta(minutes=5)), _entry(1, T0)],
            [_entry(1, T0), _entry(2, T0 + timedelta(minutes=5))],
            id="builds-only-sorted",
        ),
        pytest.param(
            [],
            [_entry(3, T0), _entry(2, T0)],
            [_entry(2, T0), _entry(3, T0)],
            id="builds-equal-time-by-number",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", _iso(T0))],
            [],
            [StatusChange(T0, None, "status-01:created", "alice")],
            id="events-only",
        ),
        pytest.param(
            [
                _event("labeled", "status-01:created", _iso(T0)),
                _event("closed", None, _iso(T0 + timedelta(minutes=10))),
            ],
            [
                _entry(2, T0 + timedelta(minutes=20)),
                _entry(1, T0 + timedelta(minutes=5)),
            ],
            [
                StatusChange(T0, None, "status-01:created", "alice"),
                _entry(1, T0 + timedelta(minutes=5)),
                StateChange(T0 + timedelta(minutes=10), "closed", "alice"),
                _entry(2, T0 + timedelta(minutes=20)),
            ],
            id="interleaved-by-time",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", _iso(T0))],
            [_entry(1, T0)],
            [StatusChange(T0, None, "status-01:created", "alice"), _entry(1, T0)],
            id="change-before-build-at-equal-time",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", "2026-01-01T12:00:00+02:00")],
            [_entry(1, T0 - timedelta(minutes=30))],
            [
                _entry(1, T0 - timedelta(minutes=30)),
                StatusChange(T0, None, "status-01:created", "alice"),
            ],
            id="offset-compared-as-utc",
        ),
    ],
)
def test_build_history_ordering(
    events: list[EventData],
    builds: list[BuildEntry],
    expected: list[HistoryEntry],
) -> None:
    result = build_history(events, builds)
    assert result == expected
    for entry in result:
        assert entry_time(entry).tzinfo == UTC


# --- formatting --------------------------------------------------------------


@pytest.mark.parametrize(
    ("ms", "expected"),
    [(0, "0 s"), (59999, "59 s"), (60000, "1 min"), (3_725_000, "62 min")],
)
def test_format_duration(ms: int, expected: str) -> None:
    assert format_duration(ms) == expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://jenkins/job/Executor/5/", "https://jenkins/job/Executor/5/console"),
        ("https://jenkins/job/Executor/5", "https://jenkins/job/Executor/5/console"),
    ],
)
def test_console_url(url: str, expected: str) -> None:
    assert console_url(_build(5, T0, url=url)) == expected


@pytest.mark.parametrize(
    ("entry", "suffix"),
    [
        (
            StatusChange(T0, "status-01:created", "status-02:planning", "alice"),
            "  status-01:created → status-02:planning  by alice",
        ),
        (
            StatusChange(T0, None, "status-02:planning", None),
            "  — → status-02:planning",
        ),
        (StatusChange(T0, "status-01:created", None, None), "  status-01:created → —"),
        (StateChange(T0, "closed", "bob"), "  issue closed  by bob"),
        (StateChange(T0, "reopened", None), "  issue reopened"),
        (BuildEntry(_build(7, T0), "implement"), "  implement #7  1 min  success"),
        (
            BuildEntry(_build(7, T0, status="failure", duration_ms=5000), "plan"),
            "  plan #7  5 s  failure",
        ),
        (
            BuildEntry(_build(7, T0, status="running", duration_ms=None), "implement"),
            "  implement #7  running",
        ),
        (
            BuildEntry(_build(7, T0, status="aborted", duration_ms=None), "implement"),
            "  implement #7  aborted",
        ),
    ],
)
def test_entry_text(entry: HistoryEntry, suffix: str) -> None:
    assert entry_text(entry) == _local(T0) + suffix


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
