"""Tests for hub.core.sources.issue_cache: ``IssueCacheSource.poll``."""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, cast

import pytest

from mcp_coder.hub.core.model import (
    Fact,
    HubSnapshot,
    IssueKey,
    RepoName,
    SourceState,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources import issue_cache
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.issue_cache import (
    LAUNCH_PREVIEW,
    ME,
    IssueCacheSource,
    LaunchPreview,
)
from mcp_coder.mcp_workspace_github import (
    GithubException,
    GitHubRateLimitError,
    IssueData,
    RepoIdentifier,
)
from mcp_coder.workflows.vscodeclaude.types import VSCodeClaudeSession
from tests.hub.builders import (
    NOW,
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)

LAST_CHECKED = NOW - timedelta(minutes=2)
SESSION = cast(VSCodeClaudeSession, {"repo": "owner/a", "issue_number": 7})


@dataclass
class G2:
    """Scripted stand-ins for the G2 / mcp-workspace calls of the source."""

    cached: dict[str, dict[str, dict[int, IssueData]]] = field(default_factory=dict)
    failed: dict[str, set[str]] = field(default_factory=dict)
    username: str | Exception = "me"
    sessions: list[VSCodeClaudeSession] | Exception = field(
        default_factory=lambda: [SESSION]
    )
    eligible: list[tuple[str, IssueData]] = field(default_factory=list)
    needs_branch: set[tuple[str, int]] = field(default_factory=set)
    untrusted: set[tuple[str, int]] = field(default_factory=set)
    cache_calls: list[tuple[list[str], Any, bool, Any]] = field(default_factory=list)
    eligible_calls: list[tuple[list[str], Any]] = field(default_factory=list)
    untrusted_calls: list[tuple[Any, ...]] = field(default_factory=list)
    checked_calls: list[str] = field(default_factory=list)

    def build_cached(
        self,
        repo_names: list[str],
        sessions: list[VSCodeClaudeSession] | None = None,
        force_refresh: bool = False,
        extra_issues: Mapping[str, Collection[int]] | None = None,
    ) -> tuple[dict[str, dict[int, IssueData]], set[str]]:
        self.cache_calls.append(
            (list(repo_names), sessions, force_refresh, extra_issues)
        )
        name = repo_names[0]
        return dict(self.cached.get(name, {})), set(self.failed.get(name, set()))

    def last_checked(self, repo: RepoIdentifier) -> datetime | None:
        self.checked_calls.append(repo.full_name)
        return LAST_CHECKED

    def get_username(self) -> str:
        if isinstance(self.username, Exception):
            raise self.username
        return self.username

    def load_sessions(self) -> dict[str, Any]:
        if isinstance(self.sessions, Exception):
            raise self.sessions
        return {"sessions": list(self.sessions), "last_updated": ""}

    def build_eligible(
        self,
        repo_names: list[str],
        cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
    ) -> tuple[list[tuple[str, IssueData]], set[tuple[str, int]]]:
        self.eligible_calls.append((list(repo_names), cached_issues_by_repo))
        return list(self.eligible), set(self.needs_branch)

    def find_untrusted(self, *args: Any, **kwargs: Any) -> set[tuple[str, int]]:
        self.untrusted_calls.append((*args, kwargs))
        return set(self.untrusted)


@pytest.fixture(name="g2")
def fixture_g2(monkeypatch: pytest.MonkeyPatch) -> G2:
    """Patch every G2 / mcp-workspace call of the source with a ``G2``."""
    fake = G2()
    monkeypatch.setattr(issue_cache, "build_cached_issues_by_repo", fake.build_cached)
    monkeypatch.setattr(issue_cache, "get_issue_cache_last_checked", fake.last_checked)
    monkeypatch.setattr(issue_cache, "get_authenticated_username", fake.get_username)
    monkeypatch.setattr(issue_cache, "load_sessions_strict", fake.load_sessions)
    monkeypatch.setattr(
        issue_cache, "build_eligible_issues_with_branch_check", fake.build_eligible
    )
    monkeypatch.setattr(issue_cache, "find_untrusted_launch_keys", fake.find_untrusted)
    return fake


def _ctx(
    registry: RepoRegistry | None = None,
    *,
    settings: dict[str, Any] | None = None,
    full: bool = False,
    sources: dict[str, SourceState] | None = None,
    snapshot: HubSnapshot | None = None,
    active_keys: frozenset[IssueKey] = frozenset(),
) -> PollContext:
    return PollContext(
        repos=registry if registry is not None else make_registry("a", "b"),
        settings=Settings(settings or {}),
        snapshot=(
            snapshot if snapshot is not None else make_snapshot(sources=sources or {})
        ),
        active_keys=active_keys,
        full=full,
    )


def _issues(repo: str, *numbers: int) -> dict[int, IssueData]:
    return {n: make_issue(n, repo=repo) for n in numbers}


def _rate_limited_value_error() -> ValueError:
    cause = GithubException(
        403,
        {"message": "API rate limit exceeded"},
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1900000000"},
    )
    error = ValueError("could not read user")
    error.__cause__ = cause
    return error


def test_source_attributes() -> None:
    source = IssueCacheSource()
    assert source.name == "issue_cache"
    assert source.cost == "github"
    assert source.interval == timedelta(seconds=70)
    assert source.after == ()
    assert source.enabled(Settings({"repos": {"a": {"show": False}}})) is True


@pytest.mark.parametrize("full", [False, True])
def test_one_cache_call_per_shown_repo(g2: G2, full: bool) -> None:
    g2.cached = {
        "a": {"owner/a": _issues("owner/a", 1)},
        "b": {"owner/b": _issues("owner/b", 2)},
    }
    result = IssueCacheSource().poll(_ctx(full=full))
    assert g2.cache_calls == [
        (["a"], [SESSION], full, None),
        (["b"], [SESSION], full, None),
    ]
    assert set(result.issues) == {("owner/a", 1), ("owner/b", 2)}
    assert not result.repo_errors


def test_hidden_repo_is_not_called(g2: G2) -> None:
    g2.cached = {"b": {"owner/b": _issues("owner/b", 2)}}
    result = IssueCacheSource().poll(_ctx(settings={"repos": {"a": {"show": False}}}))
    assert [call[0] for call in g2.cache_calls] == [["b"]]
    assert set(result.repo_fetched) == {"b"}
    assert not result.repo_errors


def test_failed_repo_is_a_repo_error(g2: G2) -> None:
    g2.failed = {"a": {"owner/a"}}
    g2.cached = {"b": {"owner/b": _issues("owner/b", 2)}}
    result = IssueCacheSource().poll(_ctx())
    assert result.repo_errors == {RepoName("a"): "issue cache build failed"}
    assert set(result.issues) == {("owner/b", 2)}
    assert set(result.repo_fetched) == {"b"}


def test_repo_in_neither_is_a_config_error(g2: G2) -> None:
    g2.cached = {"b": {"owner/b": _issues("owner/b", 2)}}
    result = IssueCacheSource().poll(_ctx())
    assert result.repo_errors == {RepoName("a"): "repo config could not be loaded"}


def test_keys_use_the_registry_spelling(g2: G2) -> None:
    g2.cached = {"a": {"OWNER/A": _issues("OWNER/A", 3)}}
    result = IssueCacheSource().poll(_ctx(make_registry("a")))
    assert set(result.issues) == {("owner/a", 3)}
    assert result.repo_fetched == {RepoName("a"): LAST_CHECKED}


def test_fetched_at_is_the_cache_last_checked(g2: G2) -> None:
    g2.cached = {"a": {"owner/a": _issues("owner/a", 1, 2)}}
    result = IssueCacheSource().poll(_ctx(make_registry("a")))
    assert g2.checked_calls == ["owner/a"]
    assert {fact.fetched_at for fact in result.issues.values()} == {LAST_CHECKED}
    assert result.issues[("owner/a", 1)].value == make_issue(1, repo="owner/a")


def test_fetched_at_falls_back_to_now(g2: G2, monkeypatch: pytest.MonkeyPatch) -> None:
    g2.cached = {"a": {"owner/a": _issues("owner/a", 1)}}
    monkeypatch.setattr(issue_cache, "get_issue_cache_last_checked", lambda _r: None)
    result = IssueCacheSource().poll(_ctx(make_registry("a")))
    fetched = result.repo_fetched[RepoName("a")]
    assert fetched.tzinfo is not None
    assert result.issues[("owner/a", 1)].fetched_at == fetched


def test_me_is_the_username(g2: G2) -> None:
    result = IssueCacheSource().poll(_ctx())
    me = result.global_facts[ME]
    assert isinstance(me, Fact)
    assert me.value == "me"


def test_me_is_none_when_username_unknown(g2: G2) -> None:
    g2.username = ValueError("no token")
    result = IssueCacheSource().poll(_ctx())
    assert result.global_facts[ME].value is None


def test_rate_limit_on_username_propagates(g2: G2) -> None:
    g2.username = _rate_limited_value_error()
    with pytest.raises(GitHubRateLimitError):
        IssueCacheSource().poll(_ctx())


def test_rate_limit_in_cache_build_propagates(
    g2: G2, monkeypatch: pytest.MonkeyPatch
) -> None:
    del g2

    def raise_limit(*_args: Any, **_kwargs: Any) -> Any:
        raise GitHubRateLimitError("limit", reset_at=None)

    monkeypatch.setattr(issue_cache, "build_cached_issues_by_repo", raise_limit)
    with pytest.raises(GitHubRateLimitError):
        IssueCacheSource().poll(_ctx())


@pytest.mark.parametrize(
    "error", [OSError("locked"), json.JSONDecodeError("truncated", "{", 1)]
)
def test_sessions_read_error_skips_sessions_and_preview(
    g2: G2, error: Exception
) -> None:
    g2.sessions = error
    g2.cached = {"a": {"owner/a": _issues("owner/a", 1)}}
    result = IssueCacheSource().poll(_ctx(make_registry("a")))
    assert g2.cache_calls == [(["a"], None, False, None)]
    assert LAUNCH_PREVIEW not in result.global_facts
    assert not g2.eligible_calls
    assert set(result.issues) == {("owner/a", 1)}


def test_sessions_source_in_error_skips_preview(g2: G2) -> None:
    g2.cached = {"a": {"owner/a": _issues("owner/a", 1)}}
    result = IssueCacheSource().poll(
        _ctx(
            make_registry("a"),
            sources={"sessions": SourceState(last_error="sessions file unreadable")},
        )
    )
    assert LAUNCH_PREVIEW not in result.global_facts
    assert not g2.eligible_calls
    assert g2.cache_calls == [(["a"], [SESSION], False, None)]


def test_preview_built_from_repos_with_a_cache(g2: G2) -> None:
    hit = _issues("owner/a", 1, 7)
    g2.cached = {"a": {"owner/a": hit}}
    g2.failed = {"b": {"owner/b"}}
    g2.eligible = [("owner/a", hit[1])]
    g2.needs_branch = {("owner/a", 1)}
    g2.untrusted = {("owner/a", 1)}
    result = IssueCacheSource().poll(_ctx())
    assert g2.eligible_calls == [(["a"], {"owner/a": hit})]
    assert g2.untrusted_calls == [
        ([("owner/a", hit[1])], [SESSION], {("owner/a", 1)}, {"repo_filter": None})
    ]
    preview = result.global_facts[LAUNCH_PREVIEW].value
    assert preview == LaunchPreview(
        eligible=(("owner/a", hit[1]),),
        needs_branch=frozenset({("owner/a", 1)}),
        untrusted=frozenset({("owner/a", 1)}),
    )


def _scope_snapshot(*rows: tuple[int, str, tuple[str, ...]]) -> HubSnapshot:
    """Snapshot of ``owner/a`` scope rows given as (number, state, selected_by)."""
    views = [
        make_row(
            key=("owner/a", number),
            selected_by=selected_by,
            context="active" not in selected_by,
        )
        for number, _state, selected_by in rows
    ]
    issues = {
        ("owner/a", number): make_issue(number, repo="owner/a", state=state)
        for number, state, _selected_by in rows
    }
    return make_snapshot(rows=views, issues=issues)


@pytest.mark.parametrize("full", [False, True])
def test_kept_and_active_keys_are_extra_issues(g2: G2, full: bool) -> None:
    snapshot = _scope_snapshot(
        (7, "closed", ("kept_merged",)),
        (9, "open", ("active",)),
        (11, "open", ("all_open",)),
    )
    IssueCacheSource().poll(
        _ctx(
            make_registry("a", "b"),
            full=full,
            snapshot=snapshot,
            active_keys=frozenset({("owner/a", 9)}),
        )
    )
    assert g2.cache_calls == [
        (["a"], [SESSION], full, {"owner/a": [7, 9]}),
        (["b"], [SESSION], full, None),
    ]


@pytest.mark.parametrize(
    "snapshot",
    [_scope_snapshot((11, "open", ("all_open",))), make_snapshot()],
    ids=["open-context-only", "empty"],
)
def test_no_extra_issues_without_kept_or_active_rows(
    g2: G2, snapshot: HubSnapshot
) -> None:
    IssueCacheSource().poll(_ctx(make_registry("a"), snapshot=snapshot))
    assert g2.cache_calls == [(["a"], [SESSION], False, None)]
