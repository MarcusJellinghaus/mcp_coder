"""Tests for hub.core.sources.repo_alerts: ``RepoAlertsSource.poll``."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
from typing import Any, cast

import pytest

from mcp_coder.hub.core import publish, sources
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.repo_alerts import (
    REPO_ALERTS,
    SOURCE_NAME,
    RepoAlertsEntry,
    RepoAlertsSource,
)
from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    RepoAlertKind,
    RepoAlerts,
)
from tests.hub.builders import NOW, make_registry, make_snapshot
from tests.hub.fakes import FakeClock

URL_A = "https://github.com/owner/a"
URL_B = "https://github.com/owner/b"


def _kind(count: int = 0) -> RepoAlertKind:
    return {
        "count": count,
        "truncated": False,
        "items": [],
        "unavailable": None,
        "severity_counts": {},
    }


def _alerts(dependabot: int = 0) -> RepoAlerts:
    return {
        "dependabot": _kind(dependabot),
        "secret_scanning": _kind(),
        "code_scanning": _kind(),
        "fetched_at": "2026-01-01T00:00:00Z",
    }


class Reader:
    """Scripted per-URL reader that records ``(url, force)`` calls."""

    def __init__(self, results: dict[str, RepoAlerts | Exception]) -> None:
        self.results = results
        self.calls: list[tuple[str, bool]] = []

    def __call__(self, repo_url: str, force: bool) -> RepoAlerts:
        self.calls.append((repo_url, force))
        result = self.results[repo_url]
        if isinstance(result, Exception):
            raise result
        return result


def _ctx(*, full: bool = False, settings: dict[str, Any] | None = None) -> PollContext:
    return PollContext(
        repos=make_registry("a", "b", "c"),
        settings=Settings(settings or {"repos": {"c": {"show": False}}}),
        snapshot=make_snapshot(),
        active_keys=frozenset(),
        full=full,
    )


def _source(reader: Reader) -> RepoAlertsSource:
    return RepoAlertsSource(read=reader, clock=FakeClock())


def _entries(result: SourceResult) -> Mapping[RepoName, RepoAlertsEntry]:
    value = result.global_facts[REPO_ALERTS].value
    assert value is not None
    return cast(Mapping[RepoName, RepoAlertsEntry], value)


def test_source_attributes() -> None:
    source = RepoAlertsSource()
    assert source.name == SOURCE_NAME == "repo_alerts"
    assert source.cost == "github"
    assert source.interval == timedelta(days=3650)
    assert source.after == ()
    assert source.enabled(Settings({})) is True


def test_first_poll_reads_shown_repos_through_the_cache() -> None:
    reader = Reader({URL_A: _alerts(1), URL_B: _alerts(2)})

    result = _source(reader).poll(_ctx())

    assert reader.calls == [(URL_A, False), (URL_B, False)]
    fact = result.global_facts[REPO_ALERTS]
    assert fact.fetched_at == NOW
    assert fact.value == {
        RepoName("a"): RepoAlertsEntry(_alerts(1)),
        RepoName("b"): RepoAlertsEntry(_alerts(2)),
    }
    assert not result.facts
    assert not result.issues


def test_second_non_full_poll_makes_no_request() -> None:
    reader = Reader({URL_A: _alerts(), URL_B: _alerts()})
    source = _source(reader)
    source.poll(_ctx())
    reader.calls.clear()

    result = source.poll(_ctx())

    assert reader.calls == []
    assert REPO_ALERTS not in result.global_facts


def test_full_poll_forces_every_shown_repo() -> None:
    reader = Reader({URL_A: _alerts(), URL_B: _alerts()})
    source = _source(reader)
    source.poll(_ctx())
    reader.calls.clear()

    result = source.poll(_ctx(full=True))

    assert reader.calls == [(URL_A, True), (URL_B, True)]
    assert REPO_ALERTS in result.global_facts


def test_rate_limited_first_poll_leaves_source_unread() -> None:
    reader = Reader({URL_A: GitHubRateLimitError("limit"), URL_B: _alerts()})
    source = _source(reader)

    with pytest.raises(GitHubRateLimitError):
        source.poll(_ctx())

    reader.results[URL_A] = _alerts(3)
    reader.calls.clear()
    result = source.poll(_ctx())

    assert reader.calls == [(URL_A, False), (URL_B, False)]
    assert _entries(result)[RepoName("a")] == RepoAlertsEntry(_alerts(3))


def test_repo_error_keeps_previous_alerts_and_sets_error() -> None:
    reader = Reader({URL_A: _alerts(1), URL_B: _alerts(2)})
    source = _source(reader)
    source.poll(_ctx())
    reader.results = {URL_A: RuntimeError("boom"), URL_B: _alerts(5)}

    result = source.poll(_ctx(full=True))

    value = _entries(result)
    assert value[RepoName("a")] == RepoAlertsEntry(_alerts(1), "boom")
    assert value[RepoName("b")] == RepoAlertsEntry(_alerts(5))


def test_repo_error_without_previous_data_has_no_alerts() -> None:
    reader = Reader({URL_A: RuntimeError("boom"), URL_B: _alerts()})

    result = _source(reader).poll(_ctx())

    assert _entries(result)[RepoName("a")] == RepoAlertsEntry(None, "boom")


def test_non_full_poll_retries_failed_repos_until_a_read_succeeds() -> None:
    reader = Reader({URL_A: RuntimeError("offline"), URL_B: RuntimeError("offline")})
    source = _source(reader)
    first = source.poll(_ctx())
    assert _entries(first) == {
        RepoName("a"): RepoAlertsEntry(None, "offline"),
        RepoName("b"): RepoAlertsEntry(None, "offline"),
    }

    reader.results = {URL_A: _alerts(2), URL_B: RuntimeError("offline")}
    reader.calls.clear()
    second = source.poll(_ctx())

    assert reader.calls == [(URL_A, False), (URL_B, False)]
    assert _entries(second) == {
        RepoName("a"): RepoAlertsEntry(_alerts(2)),
        RepoName("b"): RepoAlertsEntry(None, "offline"),
    }

    reader.results = {URL_A: RuntimeError("not re-read"), URL_B: _alerts(1)}
    reader.calls.clear()
    third = source.poll(_ctx())

    assert reader.calls == [(URL_B, False)]
    assert _entries(third) == {
        RepoName("a"): RepoAlertsEntry(_alerts(2)),
        RepoName("b"): RepoAlertsEntry(_alerts(1)),
    }

    reader.calls.clear()
    assert source.poll(_ctx()) == SourceResult()
    assert reader.calls == []


def test_rate_limit_in_second_repo_raises() -> None:
    reader = Reader({URL_A: _alerts(), URL_B: GitHubRateLimitError("limit")})

    with pytest.raises(GitHubRateLimitError):
        _source(reader).poll(_ctx())

    assert reader.calls == [(URL_A, False), (URL_B, False)]


def test_registered_last_and_footer_only() -> None:
    assert isinstance(sources.SOURCES[-1], RepoAlertsSource)
    assert SOURCE_NAME in publish.FOOTER_ONLY_SOURCES
