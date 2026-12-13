"""Tests for hub.core.sources.pr_health: ``PrHealthSource``."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import Fact, IssueKey, LinkIndex, RowView
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources import pr_health as pr_health_module
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.pr_health import (
    PR,
    PrHealthSource,
    displayed_issue_keys,
    is_assessed,
)
from mcp_coder.hub.core.sources.pr_health_rules import GRACE, RECHECK
from mcp_coder.hub.core.state import EngineState
from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    IssueData,
    RepoIdentifier,
)
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import make_issue, make_registry, make_row, make_snapshot
from tests.hub.fakes import FakeClock

PR_CREATED = "status-10:pr-created"
MERGE_CONFLICT = "status-71:merge-conflict"
CODE_REVIEW = "status-07:code-review"

REPO = "owner/repo"
OTHER = "owner/other"
REPO_URL = "https://github.com/owner/repo"
OTHER_URL = "https://github.com/owner/other"

FINAL = PrHealth(
    issue_number=0,
    branch="1-feature",
    branch_status="linked",
    pr_number=518,
    pr_author="me",
    head_sha="abc123",
    draft=False,
    base_branch="main",
    mergeable_state="clean",
    ci_status="completed",
    ci_conclusion="success",
    author_trusted=True,
    alerts=(),
    alerts_final=True,
    trusted_feedback=False,
    untrusted_feedback=(),
    approved=None,
)

NON_FINAL = {
    "no_pr": PrHealth(0, branch="1-feature", branch_status="linked"),
    "lookup_error": replace(FINAL, lookup_error=("ci",)),
    "ci_running": replace(FINAL, ci_status="in_progress", ci_conclusion=None),
    "ci_none": replace(FINAL, ci_status="none", ci_conclusion=None),
    "mergeable_unknown": replace(FINAL, mergeable_state="unknown"),
    "alerts_not_final": replace(FINAL, alerts_final=False),
}

FINAL_VARIANTS = {
    "clean": FINAL,
    "merge_conflict": replace(FINAL, mergeable_state="dirty"),
    "ci_failed": replace(FINAL, ci_conclusion="failure"),
    "untrusted_author": replace(
        FINAL, author_trusted=False, alerts=None, alerts_final=None
    ),
}


@dataclass
class Env:  # pylint: disable=too-many-instance-attributes
    """Counting fakes of the GitHub collaborators of the source."""

    results: dict[int, PrHealth | Exception] = field(default_factory=dict)
    load_errors: dict[str, Exception] = field(default_factory=dict)
    assess_calls: list[tuple[int, dict[str, Any]]] = field(default_factory=list)
    events: list[tuple[str, str]] = field(default_factory=list)
    bypass: list[tuple[str, frozenset[int]]] = field(default_factory=list)
    trusted_calls: int = 0

    def assessed(self) -> list[int]:
        """Issue numbers passed to ``assess_pr``, in call order."""
        return [number for number, _ in self.assess_calls]

    def count(self, event: str, url: str | None = None) -> int:
        """Number of recorded ``event``s, optionally of one repo URL."""
        return sum(1 for e, u in self.events if e == event and url in (None, u))


class FakeManager:
    """Stand-in for the mcp-workspace managers; keeps the repo URL."""

    def __init__(self, *, repo_url: str) -> None:
        self.repo_url = repo_url


class FakeCache:
    """Stand-in for a run-scoped cache; records its save."""

    def __init__(self, env: Env, kind: str, url: str) -> None:
        self._env = env
        self._kind = kind
        self.url = url

    def save(self) -> None:
        """Record the save."""
        self._env.events.append((f"{self._kind}.save", self.url))

    def open_prs(self) -> list[Any]:
        """Return no open PRs."""
        return []


class FakeCacheClass:
    """Stand-in for ``BranchLookupCache`` / ``PullRequestCache`` (``load`` only)."""

    def __init__(self, env: Env, kind: str) -> None:
        self._env = env
        self._kind = kind

    def load(
        self, manager: FakeManager, *, bypass_prs: frozenset[int] = frozenset()
    ) -> FakeCache:
        """Record the load; raise the scripted error of the PR cache's repo."""
        self._env.events.append((f"{self._kind}.load", manager.repo_url))
        if self._kind == "pr":
            self._env.bypass.append((manager.repo_url, bypass_prs))
        error = self._env.load_errors.get(manager.repo_url)
        if self._kind == "pr" and error is not None:
            raise error
        return FakeCache(self._env, self._kind, manager.repo_url)


@pytest.fixture(name="env")
def fixture_env(monkeypatch: pytest.MonkeyPatch) -> Env:
    """Patch the source's GitHub collaborators with counting fakes."""
    env = Env()

    def fake_assess(issue: IssueData, **kwargs: Any) -> PrHealth:
        env.assess_calls.append((issue["number"], kwargs))
        outcome = env.results.get(issue["number"], FINAL)
        if isinstance(outcome, Exception):
            raise outcome
        return replace(outcome, issue_number=issue["number"])

    def fake_trusted() -> frozenset[str]:
        env.trusted_calls += 1
        return frozenset({"friend"})

    def fake_invalidate(ident: RepoIdentifier, issue_number: int) -> None:
        env.events.append(("branch.invalidate", f"{ident.https_url}#{issue_number}"))

    monkeypatch.setattr(pr_health_module, "assess_pr", fake_assess)
    monkeypatch.setattr(pr_health_module, "get_trusted_commenters", fake_trusted)
    # The real function locks and rewrites the user's branch cache file.
    monkeypatch.setattr(pr_health_module, "invalidate_branch_entry", fake_invalidate)
    monkeypatch.setattr(
        pr_health_module, "BranchLookupCache", FakeCacheClass(env, "branch")
    )
    monkeypatch.setattr(pr_health_module, "PullRequestCache", FakeCacheClass(env, "pr"))
    monkeypatch.setattr(pr_health_module, "IssueBranchManager", FakeManager)
    monkeypatch.setattr(pr_health_module, "PullRequestManager", FakeManager)
    return env


def _ctx(  # pylint: disable=too-many-arguments
    issues: dict[IssueKey, IssueData],
    active: set[IssueKey] | None = None,
    *,
    repos: tuple[str, ...] = ("repo",),
    links: LinkIndex | None = None,
    forced: set[IssueKey] | None = None,
    rows: tuple[RowView, ...] | None = None,
) -> PollContext:
    """Return a poll context; ``active`` (default: all issues) become issue rows.

    ``rows`` replaces the rows built from ``active``.
    """
    keys = frozenset(issues if active is None else active)
    if rows is None:
        rows = tuple(make_row(key=key) for key in sorted(keys))
    return PollContext(
        repos=make_registry(*repos),
        # No unlinked PR rows: these tests count the reads of issue rows only.
        settings=Settings({"prs": {"unlinked": "none"}}),
        snapshot=make_snapshot(
            issues=issues, links=links or LinkIndex(), scope_rows=rows
        ),
        active_keys=keys,
        full=False,
        forced=frozenset(forced or ()),
    )


def _issue(
    number: int,
    *labels: str,
    repo: str = REPO,
    state: str = "open",
) -> tuple[IssueKey, IssueData]:
    return (repo, number), make_issue(
        number, repo=repo, labels=labels or (PR_CREATED,), state=state
    )


def test_source_attributes() -> None:
    source = PrHealthSource()
    assert source.name == "pr_health"
    assert PR.name == "pr_health"
    assert source.cost == "github"
    assert source.interval == RECHECK == timedelta(minutes=2)
    assert source.after == ("issue_cache",)
    assert source.enabled(Settings({})) is True


def test_selects_displayed_open_non_parent_issues(env: Env) -> None:
    issues = dict(
        [
            _issue(1),
            _issue(2, MERGE_CONFLICT, "blocked"),
            _issue(3, CODE_REVIEW),
            _issue(4, state="closed"),
            _issue(5),
            ((REPO, 6), make_issue(6, repo=REPO, labels=())),
            _issue(7),
            _issue(8, CODE_REVIEW),
        ]
    )
    active = set(issues) - {(REPO, 5)}
    links = LinkIndex(is_parent=frozenset({(REPO, 7), (REPO, 8)}))

    result = PrHealthSource(clock=FakeClock()).poll(_ctx(issues, active, links=links))

    assert set(result.facts) == {(REPO, 1), (REPO, 2), (REPO, 3), (REPO, 6)}
    assert sorted(env.assessed()) == [1, 2, 3, 6]
    assert env.trusted_calls == 1


@pytest.mark.parametrize(
    ("context", "selected_by"),
    [(True, ("groups",)), (False, ("favourite",))],
    ids=["context_row", "other_selector"],
)
def test_displayed_row_not_picked_by_active_is_assessed(
    env: Env, context: bool, selected_by: tuple[str, ...]
) -> None:
    key, issue = _issue(1)
    row = make_row(key=key, context=context, selected_by=selected_by)

    result = PrHealthSource(clock=FakeClock()).poll(
        _ctx({key: issue}, set(), rows=(row,))
    )

    assert result.facts[key].value == replace(FINAL, issue_number=1)
    assert env.assessed() == [1]


def test_cached_issue_without_a_row_is_not_assessed(env: Env) -> None:
    issues = dict([_issue(1), _issue(2)])

    result = PrHealthSource(clock=FakeClock()).poll(
        _ctx(issues, rows=(make_row(key=(REPO, 2)),))
    )

    assert set(result.facts) == {(REPO, 2)}
    assert env.assessed() == [2]


def test_pr_row_key_is_not_assessed_as_an_issue(env: Env) -> None:
    key, issue = _issue(1)

    result = PrHealthSource(clock=FakeClock()).poll(
        _ctx({key: issue}, rows=(make_row(key=key, kind="pr"),))
    )

    assert not result.facts
    assert not env.assessed()


def test_displayed_issue_keys_returns_issue_rows_only() -> None:
    rows = (
        make_row(key=(REPO, 1)),
        make_row(key=(REPO, 2), context=True, selected_by=("groups",)),
        make_row(key=(REPO, 3), kind="pr"),
    )

    keys = displayed_issue_keys(make_snapshot(rows=rows))

    assert keys == frozenset({(REPO, 1), (REPO, 2)})


def test_nothing_selected_reads_nothing(env: Env) -> None:
    ctx = _ctx(dict([_issue(3, CODE_REVIEW, state="closed")]))

    result = PrHealthSource(clock=FakeClock()).poll(ctx)

    assert not result.facts
    assert not env.events
    assert env.trusted_calls == 0


def test_caches_loaded_and_saved_once_per_repo(env: Env) -> None:
    issues = dict([_issue(1), _issue(2), _issue(7, repo=OTHER), _issue(8, repo=OTHER)])

    PrHealthSource(clock=FakeClock()).poll(_ctx(issues, repos=("repo", "other")))

    for url in (REPO_URL, OTHER_URL):
        for event in ("branch.load", "pr.load", "branch.save", "pr.save"):
            assert env.count(event, url) == 1, (event, url)
    assert env.trusted_calls == 1
    for _, kwargs in env.assess_calls:
        assert kwargs["first_hit_only"] is False
        assert kwargs["log_level"] == logging.INFO
        assert kwargs["trusted"] == frozenset({"friend"})
        assert kwargs["review_label_name"] == "status-91:pr-review-comments"
        assert kwargs["created_label_name"] == PR_CREATED


def test_fact_carries_the_assessment(env: Env) -> None:
    clock = FakeClock()

    result = PrHealthSource(clock=clock).poll(_ctx(dict([_issue(1)])))

    assert result.facts[(REPO, 1)] == Fact(replace(FINAL, issue_number=1), clock())
    assert env.assessed() == [1]


THROTTLED = {k: v for k, v in NON_FINAL.items() if k != "mergeable_unknown"}
"""Non-final results due after ``RECHECK``; ``unknown`` is re-checked sooner."""


@pytest.mark.parametrize("health", THROTTLED.values(), ids=THROTTLED.keys())
def test_non_final_is_throttled(env: Env, health: PrHealth) -> None:
    env.results[1] = health
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))

    first = source.poll(ctx).facts[(REPO, 1)]
    clock.advance(timedelta(minutes=1))
    second = source.poll(ctx).facts[(REPO, 1)]
    assert env.assessed() == [1]
    assert second == first

    clock.advance(timedelta(minutes=1))
    third = source.poll(ctx).facts[(REPO, 1)]
    assert env.assessed() == [1, 1]
    assert third.fetched_at == clock()


def test_not_due_run_reads_no_caches(env: Env) -> None:
    env.results[1] = NON_FINAL["ci_running"]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    source.poll(ctx)
    env.events.clear()

    clock.advance(timedelta(minutes=1))
    source.poll(ctx)

    assert not env.events
    assert env.trusted_calls == 1


@pytest.mark.parametrize("health", FINAL_VARIANTS.values(), ids=FINAL_VARIANTS.keys())
def test_final_is_assessed_every_run(env: Env, health: PrHealth) -> None:
    env.results[1] = health
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))

    for _ in range(3):
        source.poll(ctx)
        clock.advance(timedelta(seconds=10))

    assert env.assessed() == [1, 1, 1]


def test_run_within_grace_of_next_due_counts_as_due(env: Env) -> None:
    env.results[1] = NON_FINAL["ci_running"]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    source.poll(ctx)

    clock.advance(timedelta(minutes=1))
    source.poll(ctx)
    assert env.assessed() == [1]

    clock.advance(RECHECK - timedelta(minutes=1) - timedelta(seconds=3))
    assert timedelta(seconds=3) < GRACE
    source.poll(ctx)
    assert env.assessed() == [1, 1]


def test_removed_issue_is_dropped(env: Env) -> None:
    env.results[1] = NON_FINAL["ci_running"]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1)])
    source.poll(_ctx(issues))

    clock.advance(timedelta(seconds=10))
    assert not source.poll(_ctx(issues, set())).facts

    clock.advance(timedelta(seconds=10))
    result = source.poll(_ctx(issues))
    assert env.assessed() == [1, 1]
    assert result.facts[(REPO, 1)].fetched_at == clock()


def test_partial_lookup_error_keeps_the_partial_value(env: Env) -> None:
    env.results[1] = NON_FINAL["lookup_error"]

    fact = PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))

    value = fact.facts[(REPO, 1)]
    assert value.value == replace(NON_FINAL["lookup_error"], issue_number=1)
    assert value.error == "PR lookup failed: ci"


def test_issue_error_keeps_previous_value(env: Env) -> None:
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1), _issue(2)]))
    source.poll(ctx)
    env.events.clear()

    env.results[1] = RuntimeError("boom")
    clock.advance(timedelta(minutes=1))
    facts = source.poll(ctx).facts

    assert facts[(REPO, 1)].value == replace(FINAL, issue_number=1)
    assert facts[(REPO, 1)].fetched_at == clock()
    assert "boom" in (facts[(REPO, 1)].error or "")
    assert facts[(REPO, 2)] == Fact(replace(FINAL, issue_number=2), clock())
    assert env.count("pr.save") == 1
    assert env.count("branch.save") == 1


def test_issue_error_without_previous_value(env: Env) -> None:
    env.results[1] = RuntimeError("boom")

    fact = PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))

    assert fact.facts[(REPO, 1)].value is None
    assert fact.facts[(REPO, 1)].error is not None


def test_failed_issue_is_rechecked_after_recheck(env: Env) -> None:
    env.results[1] = RuntimeError("boom")
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    source.poll(ctx)

    clock.advance(timedelta(minutes=1))
    source.poll(ctx)
    assert env.assessed() == [1]

    clock.advance(timedelta(minutes=1))
    source.poll(ctx)
    assert env.assessed() == [1, 1]


def test_cache_load_error_fails_only_that_repo(env: Env) -> None:
    env.load_errors[REPO_URL] = RuntimeError("no cache")
    issues = dict([_issue(1), _issue(2), _issue(7, repo=OTHER)])

    facts = (
        PrHealthSource(clock=FakeClock())
        .poll(_ctx(issues, repos=("repo", "other")))
        .facts
    )

    for key in ((REPO, 1), (REPO, 2)):
        assert facts[key].value is None
        assert "no cache" in (facts[key].error or "")
    assert facts[(OTHER, 7)].error is None
    assert env.assessed() == [7]


def test_unconfigured_repo_is_an_error(env: Env) -> None:
    issues = dict([_issue(1, repo="owner/gone")])

    facts = PrHealthSource(clock=FakeClock()).poll(_ctx(issues)).facts

    assert facts[("owner/gone", 1)].value is None
    assert facts[("owner/gone", 1)].error == "repo not configured"
    assert not env.assessed()


def test_rate_limit_propagates_and_caches_are_saved(env: Env) -> None:
    env.results[1] = GitHubRateLimitError("limited")

    with pytest.raises(GitHubRateLimitError):
        PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))

    assert env.count("pr.save") == 1
    assert env.count("branch.save") == 1


def test_rate_limit_on_cache_load_propagates(env: Env) -> None:
    env.load_errors[REPO_URL] = GitHubRateLimitError("limited")

    with pytest.raises(GitHubRateLimitError):
        PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))


def test_pr_number_is_remembered(env: Env) -> None:
    del env
    result = PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))

    old = RowMemory(busy="x", seen_active_open=True, last_pr_number=7)
    new = result.memory[(REPO, 1)](old)
    assert new.last_pr_number == FINAL.pr_number
    assert replace(new, last_pr_number=7, pr_unchanged_since=None) == old


def test_no_pr_sends_no_memory_update(env: Env) -> None:
    env.results[1] = NON_FINAL["no_pr"]

    result = PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))

    assert result.facts[(REPO, 1)].value is not None
    assert (REPO, 1) not in result.memory


def test_issue_error_without_previous_value_sends_no_memory_update(env: Env) -> None:
    env.results[1] = RuntimeError("boom")

    result = PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))

    assert not result.memory


def test_unconfigured_repo_sends_no_memory_update(env: Env) -> None:
    issues = dict([_issue(1, repo="owner/gone")])

    result = PrHealthSource(clock=FakeClock()).poll(_ctx(issues))

    assert not result.memory
    assert not env.assessed()


def test_cache_load_error_sends_no_memory_update(env: Env) -> None:
    env.load_errors[REPO_URL] = RuntimeError("no cache")

    result = PrHealthSource(clock=FakeClock()).poll(_ctx(dict([_issue(1)])))

    assert result.facts[(REPO, 1)].error is not None
    assert not result.memory


def test_remembered_pr_number_survives_a_later_no_pr_result(env: Env) -> None:
    env.results[1] = replace(FINAL, pr_number=42)
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    state = EngineState(sources=("pr_health",))
    registry = make_registry("repo")

    state.merge("pr_health", source.poll(ctx), registry=registry, replace_globals=False)
    env.results[1] = NON_FINAL["no_pr"]
    clock.advance(RECHECK)
    state.merge("pr_health", source.poll(ctx), registry=registry, replace_globals=False)

    assert env.assessed() == [1, 1]
    assert state.view().memory[(REPO, 1)].last_pr_number == 42


def test_is_assessed_truth_table() -> None:
    key, issue = _issue(1)
    _, closed = _issue(1, state="closed")
    displayed = frozenset({key})
    none: frozenset[IssueKey] = frozenset()

    assert is_assessed(key, issue, displayed, none) is True
    assert is_assessed(key, issue, none, none) is False
    assert is_assessed(key, closed, displayed, none) is False
    assert is_assessed(key, issue, displayed, frozenset({key})) is False


def test_forced_key_is_due_despite_next_due(env: Env) -> None:
    env.results[1] = NON_FINAL["ci_running"]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1)])
    source.poll(_ctx(issues))

    clock.advance(timedelta(seconds=10))
    source.poll(_ctx(issues))
    assert env.assessed() == [1]

    clock.advance(timedelta(seconds=10))
    fact = source.poll(_ctx(issues, forced={(REPO, 1)})).facts[(REPO, 1)]
    assert env.assessed() == [1, 1]
    assert fact.fetched_at == clock()


def test_forced_run_bypasses_known_pr_and_invalidates_branch(env: Env) -> None:
    env.results[1] = NON_FINAL["ci_running"]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1), _issue(2)])
    source.poll(_ctx(issues))
    env.events.clear()
    env.bypass.clear()

    clock.advance(timedelta(seconds=10))
    source.poll(_ctx(issues, forced={(REPO, 1)}))

    assert env.bypass == [(REPO_URL, frozenset({518}))]
    assert env.events.index(("branch.invalidate", f"{REPO_URL}#1")) < env.events.index(
        ("branch.load", REPO_URL)
    )
    assert env.count("branch.invalidate") == 1


@pytest.mark.parametrize("remembered", [False, True], ids=["first_run", "memory_no_pr"])
def test_forced_key_without_known_pr_bypasses_nothing(
    env: Env, remembered: bool
) -> None:
    env.results[1] = NON_FINAL["no_pr"]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1)])
    if remembered:
        source.poll(_ctx(issues))
        env.events.clear()
        env.bypass.clear()
        clock.advance(timedelta(seconds=10))

    source.poll(_ctx(issues, forced={(REPO, 1)}))

    assert env.bypass == [(REPO_URL, frozenset())]
    assert env.events[0] == ("branch.invalidate", f"{REPO_URL}#1")
    assert env.count("branch.invalidate") == 1


def test_forced_key_affects_only_its_repo(env: Env) -> None:
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1), _issue(7, repo=OTHER)])
    ctx = _ctx(issues, repos=("repo", "other"))
    source.poll(ctx)
    env.events.clear()
    env.bypass.clear()

    clock.advance(timedelta(seconds=10))
    source.poll(replace(ctx, forced=frozenset({(OTHER, 7)})))

    assert dict(env.bypass) == {REPO_URL: frozenset(), OTHER_URL: frozenset({518})}
    invalidated = [url for event, url in env.events if event == "branch.invalidate"]
    assert invalidated == [f"{OTHER_URL}#7"]


@pytest.mark.parametrize("reason", ["closed", "not_displayed"])
def test_forced_key_not_selected_is_dropped(env: Env, reason: str) -> None:
    if reason == "closed":
        issues = dict([_issue(1, state="closed"), _issue(2)])
        active = None
    else:
        issues = dict([_issue(1), _issue(2)])
        active = {(REPO, 2)}

    facts = (
        PrHealthSource(clock=FakeClock())
        .poll(_ctx(issues, active, forced={(REPO, 1)}))
        .facts
    )

    assert set(facts) == {(REPO, 2)}
    assert env.assessed() == [2]
    assert env.count("branch.invalidate") == 0
    assert env.bypass == [(REPO_URL, frozenset())]


def test_normal_run_bypasses_nothing(env: Env) -> None:
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1), _issue(7, repo=OTHER)])
    ctx = _ctx(issues, repos=("repo", "other"))

    for _ in range(2):
        source.poll(ctx)
        clock.advance(timedelta(seconds=10))

    assert len(env.bypass) == 4
    assert all(bypass == frozenset() for _, bypass in env.bypass)
    assert env.count("branch.invalidate") == 0
