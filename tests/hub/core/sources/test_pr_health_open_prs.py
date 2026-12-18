"""Tests for hub.core.sources.pr_health: open PRs without an issue row (``OPEN_PRS``)."""

from __future__ import annotations

# pr_health is imported before anything from ``rows`` or ``assess``: a cycle
# through the ``rows`` package then fails this module's import.
# isort: off
from mcp_coder.hub.core.sources import pr_health as pr_health_module

# isort: on

import functools
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Any, cast

import pytest

from mcp_coder.hub.core.model import Fact, IssueKey, RowView
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.issue_cache import ME
from mcp_coder.hub.core.sources.open_prs import (
    branch_issue_numbers,
    closing_issue_numbers,
    is_mine,
    is_same_repo,
)
from mcp_coder.hub.core.sources.pr_health import (
    OPEN_PRS,
    UNLINKED_PRS,
    OpenPrs,
    PrHealthSource,
    open_pr_numbers,
)
from mcp_coder.hub.core.sources.pr_health_rules import RECHECK
from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    IssueData,
    OpenPullRequest,
)
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import NOW, make_issue, make_registry, make_row, make_snapshot
from tests.hub.fakes import FakeClock

REPO = "owner/repo"
OTHER = "owner/other"
REPO_URL = "https://github.com/owner/repo"
OTHER_URL = "https://github.com/owner/other"
UPDATED = "2026-01-01T00:00:00Z"
_MISSING: Any = object()

FINAL = PrHealth(
    issue_number=None,
    branch="x",
    pr_number=1,
    pr_author="someone",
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
RUNNING = replace(FINAL, ci_status="in_progress", ci_conclusion=None)


@dataclass
class Env:  # pylint: disable=too-many-instance-attributes
    """Scripted GitHub data and counting fakes of the source's collaborators."""

    prs: dict[str, list[OpenPullRequest]] = field(default_factory=dict)
    list_errors: dict[str, Exception] = field(default_factory=dict)
    issue_prs: dict[int, PrHealth] = field(default_factory=dict)
    pr_results: dict[int, PrHealth | Exception] = field(default_factory=dict)
    closing: dict[int, list[int]] = field(default_factory=dict)
    closing_errors: dict[int, Exception] = field(default_factory=dict)
    events: list[tuple[str, str]] = field(default_factory=list)
    assessed_prs: list[int] = field(default_factory=list)
    closing_calls: list[int] = field(default_factory=list)
    bypass: list[frozenset[int]] = field(default_factory=list)
    """``bypass_prs`` of every ``PullRequestCache.load``."""

    def count(self, event: str, url: str | None = None) -> int:
        """Number of recorded ``event``s, optionally of one repo URL."""
        return sum(1 for e, u in self.events if e == event and url in (None, u))


class FakeCache:
    """Stand-in for a run-scoped cache: scripted open PRs, recorded saves."""

    def __init__(self, env: Env, kind: str, url: str) -> None:
        self._env = env
        self._kind = kind
        self.url = url

    def save(self) -> None:
        """Record the save."""
        self._env.events.append((f"{self._kind}.save", self.url))

    def open_prs(self) -> list[OpenPullRequest]:
        """Record the call; return the repo's scripted PRs or raise its error."""
        self._env.events.append(("pr.open_prs", self.url))
        error = self._env.list_errors.get(self.url)
        if error is not None:
            raise error
        return list(self._env.prs.get(self.url, []))


class FakeCacheClass:
    """Stand-in for ``BranchLookupCache`` / ``PullRequestCache`` (``load`` only)."""

    def __init__(self, env: Env, kind: str) -> None:
        self._env = env
        self._kind = kind

    def load(self, manager: Any, *, bypass_prs: frozenset[int] = frozenset()) -> Any:
        """Record the load and, for the PR cache, its ``bypass_prs``."""
        if self._kind == "pr":
            self._env.bypass.append(bypass_prs)
        self._env.events.append((f"{self._kind}.load", manager.repo_url))
        return FakeCache(self._env, self._kind, manager.repo_url)


@pytest.fixture(name="env")
def fixture_env(monkeypatch: pytest.MonkeyPatch) -> Env:
    """Patch the source's GitHub collaborators with counting fakes."""
    env = Env()

    class FakeManager:
        """Stand-in for the mcp-workspace managers; serves closing references."""

        def __init__(self, *, repo_url: str) -> None:
            self.repo_url = repo_url

        def get_closing_issue_numbers(self, pr_number: int) -> list[int]:
            """Record the call; raise the scripted error once, else the references."""
            env.closing_calls.append(pr_number)
            error = env.closing_errors.pop(pr_number, None)
            if error is not None:
                raise error
            return env.closing.get(pr_number, [])

    def fake_assess(issue: IssueData, **kwargs: Any) -> PrHealth:
        del kwargs
        health = env.issue_prs.get(issue["number"], PrHealth(issue["number"]))
        return replace(health, issue_number=issue["number"])

    def fake_assess_open_pr(pr: OpenPullRequest, **kwargs: Any) -> PrHealth:
        del kwargs
        env.assessed_prs.append(pr["number"])
        outcome = env.pr_results.get(pr["number"], FINAL)
        if isinstance(outcome, Exception):
            raise outcome
        return replace(outcome, pr_number=pr["number"])

    monkeypatch.setattr(pr_health_module, "assess_pr", fake_assess)
    monkeypatch.setattr(pr_health_module, "assess_open_pr", fake_assess_open_pr)
    monkeypatch.setattr(
        pr_health_module, "get_trusted_commenters", lambda: frozenset({"friend"})
    )
    monkeypatch.setattr(pr_health_module, "invalidate_branch_entry", lambda *a: None)
    monkeypatch.setattr(
        pr_health_module, "BranchLookupCache", FakeCacheClass(env, "branch")
    )
    monkeypatch.setattr(pr_health_module, "PullRequestCache", FakeCacheClass(env, "pr"))
    monkeypatch.setattr(pr_health_module, "IssueBranchManager", FakeManager)
    monkeypatch.setattr(pr_health_module, "PullRequestManager", FakeManager)
    return env


def _pr(  # pylint: disable=too-many-arguments
    number: int,
    *,
    user: str | None = "someone",
    branch: str | None = None,
    assignees: tuple[str, ...] = (),
    reviewers: tuple[str, ...] = (),
    updated_at: str | None = UPDATED,
    repo: str = REPO,
) -> OpenPullRequest:
    head = branch if branch is not None else f"topic-{number}"
    return {
        "number": number,
        "head_branch": head,
        "head_sha": f"sha{number}",
        "head_label": f"{repo.split('/')[0]}:{head}",
        "base_branch": "main",
        "updated_at": updated_at,
        "user": user,
        "author_association": "MEMBER",
        "draft": False,
        "title": f"PR {number}",
        "html_url": f"https://github.com/{repo}/pull/{number}",
        "assignees": list(assignees),
        "requested_reviewers": list(reviewers),
    }


def _ctx(  # pylint: disable=too-many-arguments
    issues: dict[IssueKey, IssueData] | None = None,
    *,
    active: set[IssueKey] | None = None,
    mode: str = "all",
    me: str | None = "me",
    favourites: tuple[str, ...] = (),
    repos: tuple[str, ...] = ("repo",),
    rows: tuple[RowView, ...] | None = None,
) -> PollContext:
    """Return a poll context; ``rows`` default to one issue row per ``active`` key."""
    issues = issues or {}
    keys = frozenset(issues if active is None else active)
    if rows is None:
        rows = tuple(make_row(key=key) for key in sorted(keys))
    global_facts: dict[Any, Fact[Any]] = {ME: Fact(me, NOW)} if me else {}
    return PollContext(
        repos=make_registry(*repos),
        settings=Settings(
            {"prs": {"unlinked": mode}, "favourites": {"local": list(favourites)}}
        ),
        snapshot=make_snapshot(
            issues=issues, global_facts=global_facts, scope_rows=rows
        ),
        active_keys=keys,
        full=False,
    )


def _issue(number: int, repo: str = REPO) -> tuple[IssueKey, IssueData]:
    return (repo, number), make_issue(number, repo=repo)


def _open_prs(source: PrHealthSource, ctx: PollContext) -> OpenPrs:
    fact = source.poll(ctx).global_facts[OPEN_PRS]
    assert isinstance(fact.value, OpenPrs)
    return fact.value


def _numbers(open_prs: OpenPrs) -> list[int]:
    return [row.key[1] for row in open_prs.rows]


# ------------------------------------------------------------------ helpers


@pytest.mark.parametrize(
    ("branch", "expected"),
    [
        ("1631-fix", {1631}),
        ("feature/12-x/34_y", {12, 34}),
        ("fix-1631", set()),
        ("v2", set()),
        ("12", set()),
    ],
)
def test_branch_issue_numbers(branch: str, expected: set[int]) -> None:
    assert branch_issue_numbers(branch) == expected


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("owner:topic", True),
        ("OWNER:topic", True),
        ("fork:topic", False),
        ("owner", False),
        ("", False),
        (None, False),
        (_MISSING, False),
    ],
)
def test_is_same_repo(label: Any, expected: bool) -> None:
    pr: dict[str, Any] = dict(_pr(1))
    if label is _MISSING:
        del pr["head_label"]
    else:
        pr["head_label"] = label
    assert is_same_repo(cast(OpenPullRequest, pr), "Owner") is expected


@pytest.mark.parametrize(
    ("label", "expected"),
    [("owner:topic-8", True), ("OWNER:topic-8", True), ("fork:topic-8", False)],
)
def test_row_same_repo_from_head_label(env: Env, label: str, expected: bool) -> None:
    pr = _pr(8)
    pr["head_label"] = label
    env.prs[REPO_URL] = [pr]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert row.same_repo is expected


def test_row_without_head_label_is_a_fork(env: Env) -> None:
    pr = _pr(8)
    del pr["head_label"]  # type: ignore[misc]
    env.prs[REPO_URL] = [pr]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert row.same_repo is False


def test_is_mine_compares_casefolded() -> None:
    assert is_mine(_pr(1, user="ME"), "me")
    assert is_mine(_pr(1, assignees=("Me",)), "me")
    assert is_mine(_pr(1, reviewers=("mE",)), "me")
    assert not is_mine(_pr(1), "me")
    assert not is_mine(_pr(1, user="me"), None)


# ----------------------------------------------------------- inverse lookup


def test_pr_of_an_issue_row_gets_no_row(env: Env) -> None:
    env.issue_prs[1] = replace(FINAL, pr_number=7)
    env.prs[REPO_URL] = [_pr(7), _pr(8)]

    open_prs = _open_prs(PrHealthSource(clock=FakeClock()), _ctx(dict([_issue(1)])))

    assert _numbers(open_prs) == [8]
    assert open_prs.rows[0].key == (REPO, 8)


def test_pr_of_a_context_row_gets_no_row(env: Env) -> None:
    env.issue_prs[1] = replace(FINAL, pr_number=7)
    env.prs[REPO_URL] = [_pr(7), _pr(8)]
    key, issue = _issue(1)
    row = make_row(key=key, context=True, selected_by=("groups",))
    source = PrHealthSource(clock=FakeClock())
    ctx = _ctx({key: issue}, active=set(), rows=(row,))
    source.poll(ctx)

    assert _numbers(_open_prs(source, ctx)) == [8]


@pytest.mark.parametrize(
    ("lookup_error", "row_numbers"),
    [(("pr",), [8]), (("branch",), [8]), ((), [7, 8])],
    ids=["pr_lookup_failed", "branch_lookup_failed", "no_pr_any_more"],
)
def test_last_pr_survives_a_failed_lookup(
    env: Env, lookup_error: tuple[str, ...], row_numbers: list[int]
) -> None:
    env.issue_prs[1] = replace(FINAL, pr_number=7)
    env.prs[REPO_URL] = [_pr(7), _pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    source.poll(ctx)

    env.issue_prs[1] = PrHealth(1, lookup_error=lookup_error)
    clock.advance(RECHECK)

    assert _numbers(_open_prs(source, ctx)) == row_numbers


# -------------------------------------------------------------------- modes


def test_mode_none_fetches_no_list_and_lists_nothing(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(7)]
    source = PrHealthSource(clock=FakeClock())

    empty = _open_prs(source, _ctx(mode="none"))
    with_issue = _open_prs(source, _ctx(dict([_issue(1)]), mode="none"))

    assert empty == OpenPrs((), {})
    assert with_issue == OpenPrs((), {})
    assert env.count("pr.open_prs") == 0
    assert env.count("pr.load") == 1


def test_mode_mine_lists_my_prs(env: Env) -> None:
    env.prs[REPO_URL] = [
        _pr(1, user="ME"),
        _pr(2, assignees=("Me",)),
        _pr(3, reviewers=("mE",)),
        _pr(4, user="other", assignees=("x",), reviewers=("y",)),
    ]

    open_prs = _open_prs(PrHealthSource(clock=FakeClock()), _ctx(mode="mine"))

    assert _numbers(open_prs) == [1, 2, 3]
    assert all(row.selected_by == (UNLINKED_PRS,) for row in open_prs.rows)


def test_mode_mine_without_me_lists_and_fetches_nothing(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(1, user="me")]

    open_prs = _open_prs(PrHealthSource(clock=FakeClock()), _ctx(mode="mine", me=None))

    assert not open_prs.rows
    assert env.count("pr.open_prs") == 0


def test_mode_all_lists_every_pr_not_in_an_issue_row(env: Env) -> None:
    env.issue_prs[1] = replace(FINAL, pr_number=2)
    env.prs[REPO_URL] = [_pr(3, user=None), _pr(1), _pr(2)]

    open_prs = _open_prs(PrHealthSource(clock=FakeClock()), _ctx(dict([_issue(1)])))

    assert _numbers(open_prs) == [1, 3]
    assert all(row.selected_by == (UNLINKED_PRS,) for row in open_prs.rows)


def test_unshown_repo_is_not_listed(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(1)]
    ctx = _ctx()
    ctx = replace(
        ctx,
        settings=Settings(
            {"prs": {"unlinked": "all"}, "repos": {"repo": {"show": False}}}
        ),
    )

    assert not _open_prs(PrHealthSource(clock=FakeClock()), ctx).rows
    assert env.count("pr.open_prs") == 0


@pytest.mark.parametrize("mode", ["all", "mine", "none"])
def test_pr_on_an_issue_branch_that_is_not_its_pr(env: Env, mode: str) -> None:
    env.issue_prs[1631] = replace(FINAL, pr_number=900)
    env.prs[REPO_URL] = [_pr(50, user="me", branch="1631-fix")]

    open_prs = _open_prs(
        PrHealthSource(clock=FakeClock()), _ctx(dict([_issue(1631)]), mode=mode)
    )

    if mode == "none":
        assert not open_prs.rows
    else:
        assert _numbers(open_prs) == [50]
        assert open_prs.rows[0].for_issues == (1631,)


# ----------------------------------------------------------- for #N hint


@pytest.mark.parametrize(
    ("branch", "closing", "expected"),
    [
        ("topic", [42], (42,)),
        ("topic", [43], ()),
        ("feature/12-x/34_y", [], (12, 34)),
        ("topic", [], ()),
    ],
    ids=["closing_cached", "closing_uncached", "two_branch_numbers", "no_match"],
)
def test_for_issues(
    env: Env, branch: str, closing: list[int], expected: tuple[int, ...]
) -> None:
    env.prs[REPO_URL] = [_pr(8, branch=branch)]
    env.closing[8] = closing
    issues = dict([_issue(12), _issue(34), _issue(42)])

    open_prs = _open_prs(PrHealthSource(clock=FakeClock()), _ctx(issues, active=set()))

    assert open_prs.rows[0].for_issues == expected


def test_closing_refs_are_memoised_by_updated_at(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx()

    source.poll(ctx)
    clock.advance(timedelta(seconds=10))
    source.poll(ctx)
    assert env.closing_calls == [8]

    env.prs[REPO_URL] = [_pr(8, updated_at="2026-02-01T00:00:00Z")]
    clock.advance(timedelta(seconds=10))
    source.poll(ctx)
    assert env.closing_calls == [8, 8]


def test_failed_closing_refs_are_retried_not_memoised(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(8)]
    env.closing[8] = [42]
    env.closing_errors[8] = RuntimeError("GraphQL down")
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(42)]), active=set())

    assert _open_prs(source, ctx).rows[0].for_issues == ()
    clock.advance(timedelta(seconds=10))
    assert _open_prs(source, ctx).rows[0].for_issues == (42,)
    assert env.closing_calls == [8, 8]


def test_closing_issue_numbers_raises_where_the_manager_method_swallows() -> None:
    def swallow(func: Any) -> Any:
        @functools.wraps(func)
        def wrapper(*args: Any) -> Any:
            try:
                return func(*args)
            except RuntimeError:
                return []

        return wrapper

    class Manager:
        """A manager whose decorated method answers ``[]`` on errors."""

        @swallow
        def get_closing_issue_numbers(self, pr_number: int) -> list[int]:
            raise RuntimeError(f"GraphQL down for #{pr_number}")

    manager: Any = Manager()
    assert not manager.get_closing_issue_numbers(8)
    with pytest.raises(RuntimeError, match="GraphQL down for #8"):
        closing_issue_numbers(manager, 8)


# ------------------------------------------------------------- favourites


@pytest.mark.parametrize(
    ("mode", "selected_by"), [("none", ()), ("all", (UNLINKED_PRS,))]
)
def test_favourite_pr_is_a_candidate(
    env: Env, mode: str, selected_by: tuple[str, ...]
) -> None:
    env.prs[REPO_URL] = [_pr(8), _pr(9)]

    open_prs = _open_prs(
        PrHealthSource(clock=FakeClock()),
        _ctx(mode=mode, favourites=("Owner/Repo#8",)),
    )

    rows = {row.key[1]: row for row in open_prs.rows}
    assert rows[8].selected_by == selected_by
    assert (9 in rows) is (mode == "all")
    assert all("starred" not in row.selected_by for row in open_prs.rows)


def test_favourite_that_is_an_open_issue_fetches_no_list(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(8)]

    ctx = _ctx(dict([_issue(5)]), mode="none", favourites=("owner/repo#5",))
    open_prs = _open_prs(PrHealthSource(clock=FakeClock()), ctx)

    assert not open_prs.rows
    assert env.count("pr.open_prs") == 0


# ----------------------------------------------------------- open numbers


def test_open_numbers_and_failed_list_keeps_previous_rows(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(7), _pr(8)]
    env.prs[OTHER_URL] = [_pr(3, repo=OTHER)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(repos=("repo", "other"))

    first = _open_prs(source, ctx)
    assert first.open_numbers == {
        "owner/repo": frozenset({7, 8}),
        "owner/other": frozenset({3}),
    }
    assert [row.key for row in first.rows] == [(REPO, 7), (REPO, 8), (OTHER, 3)]

    env.list_errors[OTHER_URL] = RuntimeError("down")
    clock.advance(timedelta(seconds=10))
    second = _open_prs(source, ctx)

    assert second.open_numbers == {"owner/repo": frozenset({7, 8})}
    failed = [row for row in second.rows if row.key[0] == OTHER]
    assert [row.key for row in failed] == [(OTHER, 3)]
    assert "down" in (failed[0].error or "")
    assert env.count("pr.save", OTHER_URL) == 2


def test_failed_list_drops_a_previous_row_an_issue_row_now_holds(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(7), _pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    assert _numbers(_open_prs(source, ctx)) == [7, 8]

    env.issue_prs[1] = replace(FINAL, pr_number=7)
    env.list_errors[REPO_URL] = RuntimeError("down")
    clock.advance(RECHECK)
    rows = _open_prs(source, ctx).rows

    assert [row.key[1] for row in rows] == [8]
    assert "down" in (rows[0].error or "")


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("none", {8: ()}),
        ("mine", {7: (UNLINKED_PRS,), 8: ()}),
        ("all", {7: (UNLINKED_PRS,), 8: (UNLINKED_PRS,), 9: (UNLINKED_PRS,)}),
    ],
)
def test_failed_list_applies_the_current_mode_to_previous_rows(
    env: Env, mode: str, expected: dict[int, tuple[str, ...]]
) -> None:
    env.prs[REPO_URL] = [_pr(7, user="me"), _pr(8), _pr(9)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    favourites = ("owner/repo#8",)
    assert _numbers(_open_prs(source, _ctx(favourites=favourites))) == [7, 8, 9]

    env.list_errors[REPO_URL] = RuntimeError("down")
    clock.advance(timedelta(seconds=10))
    rows = _open_prs(source, _ctx(mode=mode, favourites=favourites)).rows

    assert {row.key[1]: row.selected_by for row in rows} == expected
    assert all("down" in (row.error or "") for row in rows)


# ------------------------------------------------------------------- health


def test_non_final_pr_health_is_rechecked_after_recheck(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(8)]
    env.pr_results[8] = RUNNING
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx()

    first = _open_prs(source, ctx)
    clock.advance(timedelta(minutes=1))
    second = _open_prs(source, ctx)
    assert env.assessed_prs == [8]
    assert (
        second.rows[0].health == first.rows[0].health == replace(RUNNING, pr_number=8)
    )

    clock.advance(timedelta(minutes=1))
    source.poll(ctx)
    assert env.assessed_prs == [8, 8]


def test_final_pr_health_is_assessed_every_run(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)

    for _ in range(3):
        source.poll(_ctx())
        clock.advance(timedelta(seconds=10))

    assert env.assessed_prs == [8, 8, 8]


def test_failed_pr_health_keeps_the_previous_health(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    source.poll(_ctx())

    env.pr_results[8] = RuntimeError("boom")
    clock.advance(timedelta(seconds=10))
    row = _open_prs(source, _ctx()).rows[0]

    assert row.health == replace(FINAL, pr_number=8)
    assert "boom" in (row.error or "")


def test_rate_limit_in_open_prs_propagates_after_saving(env: Env) -> None:
    env.list_errors[REPO_URL] = GitHubRateLimitError("limited")

    with pytest.raises(GitHubRateLimitError):
        PrHealthSource(clock=FakeClock()).poll(_ctx())

    assert env.count("pr.save") == 1


def test_old_shaped_pr_gets_defaults(env: Env) -> None:
    pr = _pr(8)
    for name in ("title", "html_url", "assignees", "requested_reviewers"):
        del pr[name]  # type: ignore[misc]
    env.prs[REPO_URL] = [pr]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert row.title == ""
    assert row.url == "https://github.com/owner/repo/pull/8"
    assert row.assignees == ()
    assert row.requested_reviewers == ()


def test_row_carries_the_pr_fields(env: Env) -> None:
    env.prs[REPO_URL] = [
        _pr(8, user="dev", branch="b", assignees=("a",), reviewers=("r",))
    ]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert (row.title, row.url, row.author) == ("PR 8", f"{REPO_URL}/pull/8", "dev")
    assert (row.assignees, row.draft, row.head_branch) == (("a",), False, "b")
    assert row.requested_reviewers == ("r",)
    assert row.health == replace(FINAL, pr_number=8)
    assert row.error is None


# ------------------------------------------------------------ forced PR rows


def test_forced_pr_row_key_is_bypassed(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(7), _pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    source.poll(_ctx())
    assert env.bypass == [frozenset()]

    clock.advance(timedelta(seconds=10))
    source.poll(replace(_ctx(), forced=frozenset({(REPO, 8)})))

    assert env.bypass[-1] == frozenset({8})


def test_forced_key_without_a_pr_row_adds_nothing(env: Env) -> None:
    env.prs[REPO_URL] = [_pr(7)]
    env.prs[OTHER_URL] = [_pr(3, repo=OTHER)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(repos=("repo", "other"))
    source.poll(ctx)

    clock.advance(timedelta(seconds=10))
    env.bypass.clear()
    source.poll(replace(ctx, forced=frozenset({(REPO, 99), (OTHER, 7)})))

    assert env.bypass == [frozenset(), frozenset()]


# ------------------------------------------------------------ open_pr_numbers


def test_open_pr_numbers_reads_the_fact() -> None:
    numbers = {"owner/repo": frozenset({7})}
    snapshot = make_snapshot(global_facts={OPEN_PRS: Fact(OpenPrs((), numbers), NOW)})
    assert open_pr_numbers(snapshot) == numbers


@pytest.mark.parametrize("facts", [{}, {OPEN_PRS: Fact(None, NOW)}])
def test_open_pr_numbers_is_empty_without_a_value(facts: dict[Any, Any]) -> None:
    assert open_pr_numbers(make_snapshot(global_facts=facts)) == {}
