"""Tests for hub.core.sources.sessions: ``SessionsSource.poll``."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.model import IssueKey
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources import sessions as sessions_module
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS_SUMMARY,
    SessionPart,
    SessionsSource,
)
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAssessment,
    VSCodeClaudeSession,
)
from tests.hub.conftest import (
    make_issue,
    make_registry,
    make_snapshot,
)
from tests.hub.session_fixtures import make_assessment, make_session


@dataclass
class G2:
    """Scripted stand-ins for the G2 calls of the source."""

    sessions: list[VSCodeClaudeSession] | Exception = field(default_factory=list)
    config: dict[str, Any] | Exception = field(
        default_factory=lambda: {"workspace_base": "C:/w", "max_sessions": 3}
    )
    to_be_deleted: set[str] = field(default_factory=set)
    assess_error: Exception | None = None
    assess_calls: list[tuple[list[VSCodeClaudeSession], Any, dict[str, Any]]] = field(
        default_factory=list
    )
    lock_held: list[bool] = field(default_factory=list)
    tbd_calls: list[str] = field(default_factory=list)

    def load_sessions(self) -> dict[str, Any]:
        if isinstance(self.sessions, Exception):
            raise self.sessions
        return {"sessions": list(self.sessions), "last_updated": ""}

    def load_config(self) -> dict[str, Any]:
        if isinstance(self.config, Exception):
            raise self.config
        return self.config

    def build_assessments(
        self,
        sessions: list[VSCodeClaudeSession],
        cached: dict[str, dict[int, IssueData]] | None = None,
        **kwargs: Any,
    ) -> dict[str, SessionAssessment]:
        self.lock_held.append(DETECTION_LOCK.locked())
        self.assess_calls.append((list(sessions), cached, kwargs))
        if self.assess_error is not None:
            raise self.assess_error
        return {s["folder"]: make_assessment(s["folder"]) for s in sessions}

    def load_tbd(self, workspace_base: str) -> set[str]:
        self.tbd_calls.append(workspace_base)
        return set(self.to_be_deleted)


@pytest.fixture(name="g2")
def fixture_g2(monkeypatch: pytest.MonkeyPatch) -> G2:
    """Patch every G2 call of the source with a ``G2``."""
    fake = G2()
    monkeypatch.setattr(sessions_module, "load_sessions_strict", fake.load_sessions)
    monkeypatch.setattr(sessions_module, "load_vscodeclaude_config", fake.load_config)
    monkeypatch.setattr(sessions_module, "build_assessments", fake.build_assessments)
    monkeypatch.setattr(sessions_module, "load_to_be_deleted", fake.load_tbd)
    return fake


def _ctx(
    registry: RepoRegistry | None = None,
    *,
    settings: dict[str, Any] | None = None,
    issues: dict[IssueKey, IssueData] | None = None,
) -> PollContext:
    return PollContext(
        repos=registry if registry is not None else make_registry("a", "b"),
        settings=Settings(settings or {}),
        snapshot=make_snapshot(issues=issues or {}),
        active_keys=frozenset(),
        full=False,
    )


def test_source_attributes() -> None:
    source = SessionsSource()
    assert source.name == "sessions"
    assert source.cost == "local"
    assert source.interval == timedelta(seconds=10)
    assert source.after == ("issue_cache",)
    assert source.enabled(Settings({})) is True


@pytest.mark.parametrize(
    "error", [OSError("locked"), json.JSONDecodeError("truncated", "{", 1)]
)
def test_unreadable_sessions_file_raises(g2: G2, error: Exception) -> None:
    g2.sessions = error
    with pytest.raises(type(error)):
        SessionsSource().poll(_ctx())
    assert not g2.assess_calls


def test_missing_workspace_base_raises(g2: G2) -> None:
    g2.config = ValueError("workspace_base not configured")
    with pytest.raises(ValueError, match="workspace_base"):
        SessionsSource().poll(_ctx())
    assert not g2.assess_calls


def test_build_assessments_arguments_and_lock(g2: G2) -> None:
    g2.sessions = [make_session(1, repo="owner/a")]
    cached_a = make_issue(1, repo="owner/a")
    SessionsSource().poll(_ctx(issues={("owner/a", 1): cached_a}))
    assert len(g2.assess_calls) == 1
    sessions, cached, kwargs = g2.assess_calls[0]
    assert sessions == [make_session(1, repo="owner/a")]
    assert cached == {"owner/a": {1: cached_a}, "owner/b": {}}
    assert kwargs == {"fetch_missing": False, "decision_log_level": logging.DEBUG}
    assert g2.lock_held == [True]
    assert not DETECTION_LOCK.locked()


def test_unconfigured_and_hidden_repos_are_not_assessed(g2: G2) -> None:
    g2.sessions = [
        make_session(1, repo="owner/a"),
        make_session(2, repo="owner/b"),
        make_session(3, repo="other/x"),
    ]
    result = SessionsSource().poll(_ctx(settings={"repos": {"b": {"show": False}}}))
    sessions, cached, _ = g2.assess_calls[0]
    assert [s["issue_number"] for s in sessions] == [1]
    assert cached == {"owner/a": {}}
    assert set(result.facts) == {("owner/a", 1)}
    assert result.global_facts[SESSIONS_SUMMARY].value == 1


def test_session_lands_on_the_canonical_key(g2: G2) -> None:
    g2.sessions = [make_session(5, repo="OWNER/A")]
    result = SessionsSource().poll(_ctx(make_registry("a")))
    assert set(result.facts) == {("owner/a", 5)}


def test_two_sessions_for_one_key_give_one_fact_with_two_parts(g2: G2) -> None:
    first = make_session(4, repo="owner/a", folder="C:/w/a_4")
    second = make_session(4, repo="owner/a", folder="C:/w/a_4_2")
    g2.sessions = [first, second]
    result = SessionsSource().poll(_ctx())
    fact = result.facts[("owner/a", 4)]
    assert fact.value == (
        SessionPart(first, make_assessment("C:/w/a_4"), False),
        SessionPart(second, make_assessment("C:/w/a_4_2"), False),
    )
    assert fact.error is None
    assert result.global_facts[SESSIONS_SUMMARY].value == 2


def test_to_be_deleted_flag_from_the_registry(g2: G2) -> None:
    g2.sessions = [
        make_session(1, repo="owner/a", folder="C:/w/a_1"),
        make_session(2, repo="owner/a", folder="C:/w/a_2"),
    ]
    g2.to_be_deleted = {"a_2"}
    result = SessionsSource().poll(_ctx())
    assert g2.tbd_calls == ["C:/w"]
    flags = {
        key: [part.to_be_deleted for part in fact.value or ()]
        for key, fact in result.facts.items()
    }
    assert flags == {("owner/a", 1): [False], ("owner/a", 2): [True]}


def test_summary_counts_sessions_of_shown_repos(g2: G2) -> None:
    g2.sessions = []
    result = SessionsSource().poll(_ctx())
    assert result.global_facts[SESSIONS_SUMMARY].value == 0
    assert not result.facts


def test_rate_limit_from_build_assessments_propagates(g2: G2) -> None:
    g2.sessions = [make_session(1, repo="owner/a")]
    g2.assess_error = GitHubRateLimitError("limit", reset_at=None)
    with pytest.raises(GitHubRateLimitError):
        SessionsSource().poll(_ctx())
    assert not DETECTION_LOCK.locked()
