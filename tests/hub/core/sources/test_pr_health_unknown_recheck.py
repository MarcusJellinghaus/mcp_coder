"""Tests for hub.core.sources.pr_health: fast re-check of an ``unknown`` mergeable state."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.scheduler import DEBOUNCE, ItemState, due
from mcp_coder.hub.core.sources import pr_health as pr_health_module
from mcp_coder.hub.core.sources.pr_health import (
    OPEN_PRS,
    SOURCE_NAME,
    OpenPrs,
    PrHealthSource,
)
from mcp_coder.hub.core.sources.pr_health_rules import (
    GRACE,
    RECHECK,
    UNKNOWN_RECHECK,
    UNKNOWN_RETRIES,
)
from mcp_coder.mcp_workspace_github import OpenPullRequest
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.core.sources.test_pr_health import (
    FINAL,
    REPO,
    Env,
    FakeCache,
    _ctx,
    _issue,
)
from tests.hub.core.sources.test_pr_health import fixture_env as fixture_env
from tests.hub.core.sources.test_pr_health_open_prs import _ctx as _pr_ctx
from tests.hub.core.sources.test_pr_health_open_prs import _pr
from tests.hub.fakes import FakeClock

UNKNOWN = replace(FINAL, mergeable_state="unknown")
DIRTY = replace(FINAL, mergeable_state="dirty")
KEY = (REPO, 1)


@dataclass
class OpenPrScript:
    """Scripted open PRs of the repo and their ``assess_open_pr`` results."""

    prs: list[OpenPullRequest] = field(default_factory=list)
    results: dict[int, PrHealth] = field(default_factory=dict)
    assessed: list[int] = field(default_factory=list)
    list_error: Exception | None = None


@pytest.fixture(name="open_prs")
def fixture_open_prs(env: Env, monkeypatch: pytest.MonkeyPatch) -> OpenPrScript:
    """Serve scripted open PRs through the ``env`` fakes."""
    del env
    script = OpenPrScript()

    def fake_open_prs(self: FakeCache) -> list[OpenPullRequest]:
        del self
        if script.list_error is not None:
            raise script.list_error
        return list(script.prs)

    def fake_assess_open_pr(pr: OpenPullRequest, **kwargs: Any) -> PrHealth:
        del kwargs
        script.assessed.append(pr["number"])
        return replace(
            script.results.get(pr["number"], FINAL),
            issue_number=None,
            pr_number=pr["number"],
        )

    monkeypatch.setattr(FakeCache, "open_prs", fake_open_prs)
    monkeypatch.setattr(pr_health_module, "assess_open_pr", fake_assess_open_pr)
    monkeypatch.setattr(pr_health_module, "closing_issue_numbers", lambda *a: ())
    return script


def test_constants() -> None:
    assert timedelta(seconds=20) == UNKNOWN_RECHECK
    assert UNKNOWN_RETRIES == 3
    assert PrHealthSource.interval == RECHECK == timedelta(minutes=2)


def test_wake_at_is_none_before_the_first_poll() -> None:
    assert PrHealthSource(clock=FakeClock()).wake_at() is None


def test_unknown_issue_is_rechecked_fast_then_after_recheck(env: Env) -> None:
    env.results[1] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))

    for attempt in range(1, UNKNOWN_RETRIES + 1):
        source.poll(ctx)
        assert env.assessed() == [1] * attempt
        assert source.wake_at() == clock() + UNKNOWN_RECHECK
        clock.advance(UNKNOWN_RECHECK)

    source.poll(ctx)
    assert env.assessed() == [1] * (UNKNOWN_RETRIES + 1)
    assert source.wake_at() is None

    clock.advance(UNKNOWN_RECHECK)
    source.poll(ctx)
    assert env.assessed() == [1] * (UNKNOWN_RETRIES + 1)

    clock.advance(RECHECK - UNKNOWN_RECHECK)
    source.poll(ctx)
    assert env.assessed() == [1] * (UNKNOWN_RETRIES + 2)


def test_unknown_then_clean_resets_the_streak(env: Env) -> None:
    env.results[1] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    source.poll(ctx)
    clock.advance(UNKNOWN_RECHECK)
    source.poll(ctx)

    env.results[1] = FINAL
    clock.advance(UNKNOWN_RECHECK)
    source.poll(ctx)
    assert source.wake_at() is None

    env.results[1] = UNKNOWN
    clock.advance(UNKNOWN_RECHECK)
    source.poll(ctx)
    assert source.wake_at() == clock() + UNKNOWN_RECHECK


def test_other_non_final_is_not_rechecked_fast(env: Env) -> None:
    env.results[1] = replace(FINAL, ci_status="in_progress", ci_conclusion=None)
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))

    source.poll(ctx)
    assert source.wake_at() is None

    clock.advance(UNKNOWN_RECHECK)
    source.poll(ctx)
    assert env.assessed() == [1]


def test_poll_before_the_unknown_due_serves_memory(env: Env) -> None:
    env.results[1] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    first = source.poll(ctx).facts[KEY]

    clock.advance(UNKNOWN_RECHECK - GRACE - timedelta(seconds=1))
    second = source.poll(ctx).facts[KEY]

    assert env.assessed() == [1]
    assert second == first
    assert first.fetched_at is not None
    assert source.wake_at() == first.fetched_at + UNKNOWN_RECHECK


def test_failure_resets_the_streak(env: Env) -> None:
    env.results[1] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    source.poll(ctx)

    env.results[1] = RuntimeError("boom")
    clock.advance(UNKNOWN_RECHECK)
    source.poll(ctx)
    assert source.wake_at() is None

    env.results[1] = UNKNOWN
    clock.advance(RECHECK)
    source.poll(ctx)
    assert source.wake_at() == clock() + UNKNOWN_RECHECK


def test_dropped_issue_no_longer_wakes(env: Env) -> None:
    env.results[1] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1)])
    source.poll(_ctx(issues))
    assert source.wake_at() is not None

    clock.advance(timedelta(seconds=5))
    source.poll(_ctx(issues, set()))
    assert source.wake_at() is None


def _open_prs(source: PrHealthSource, ctx: Any) -> OpenPrs:
    fact = source.poll(ctx).global_facts[OPEN_PRS]
    assert isinstance(fact.value, OpenPrs)
    return fact.value


def test_unknown_pr_row_follows_the_same_rule(open_prs: OpenPrScript) -> None:
    open_prs.prs = [_pr(7)]
    open_prs.results[7] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _pr_ctx()

    for attempt in range(1, UNKNOWN_RETRIES + 1):
        rows = _open_prs(source, ctx).rows
        assert [row.key[1] for row in rows] == [7]
        assert open_prs.assessed == [7] * attempt
        assert source.wake_at() == clock() + UNKNOWN_RECHECK
        clock.advance(UNKNOWN_RECHECK)

    _open_prs(source, ctx)
    assert open_prs.assessed == [7] * (UNKNOWN_RETRIES + 1)
    assert source.wake_at() is None

    clock.advance(UNKNOWN_RECHECK)
    _open_prs(source, ctx)
    assert open_prs.assessed == [7] * (UNKNOWN_RETRIES + 1)


def test_failed_pr_list_after_unknown_does_not_keep_waking(
    open_prs: OpenPrScript,
) -> None:
    open_prs.prs = [_pr(7)]
    open_prs.results[7] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _pr_ctx()
    _open_prs(source, ctx)
    assert source.wake_at() == clock() + UNKNOWN_RECHECK

    open_prs.list_error = RuntimeError("list down")
    clock.advance(UNKNOWN_RECHECK)
    rows = _open_prs(source, ctx).rows
    assert [(row.key[1], row.error) for row in rows] == [
        (7, "PR list failed: list down")
    ]
    assert source.wake_at() is None

    state = ItemState(last_started=clock())
    clock.advance(DEBOUNCE)
    _open_prs(source, ctx)
    assert source.wake_at() is None
    assert not due(
        {SOURCE_NAME: state},
        {SOURCE_NAME: RECHECK},
        clock(),
        wakes={SOURCE_NAME: source.wake_at()},
    )
    assert open_prs.assessed == [7]


def test_pr_row_unknown_then_clean_resets_the_streak(open_prs: OpenPrScript) -> None:
    open_prs.prs = [_pr(7)]
    open_prs.results[7] = UNKNOWN
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _pr_ctx()
    _open_prs(source, ctx)

    clock.advance(UNKNOWN_RECHECK - GRACE - timedelta(seconds=1))
    _open_prs(source, ctx)
    assert open_prs.assessed == [7]

    open_prs.results[7] = FINAL
    clock.advance(GRACE + timedelta(seconds=1))
    _open_prs(source, ctx)
    assert open_prs.assessed == [7, 7]
    assert source.wake_at() is None


def test_wake_at_is_the_earliest_unknown_due(env: Env, open_prs: OpenPrScript) -> None:
    env.results[1] = UNKNOWN
    open_prs.prs = [_pr(7)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _pr_ctx(dict([_issue(1)]))
    _open_prs(source, ctx)
    issue_due = clock() + UNKNOWN_RECHECK

    open_prs.results[7] = UNKNOWN
    clock.advance(timedelta(seconds=10))
    _open_prs(source, ctx)

    assert open_prs.assessed == [7, 7]
    assert source.wake_at() == issue_due


def test_forced_unknown_after_merge_shows_the_conflict_within_30_s(env: Env) -> None:
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    issues = dict([_issue(1)])
    source.poll(_ctx(issues))
    assert source.wake_at() is None

    env.results[1] = UNKNOWN
    clock.advance(timedelta(seconds=30))
    forced_at = clock()
    fact = source.poll(_ctx(issues, forced={KEY})).facts[KEY]
    assert fact.value is not None and fact.value.mergeable_state == "unknown"
    wake = source.wake_at()
    assert wake is not None and wake <= forced_at + timedelta(seconds=30)

    env.results[1] = DIRTY
    clock.advance(wake - forced_at)
    fact = source.poll(_ctx(issues)).facts[KEY]

    assert env.assessed() == [1, 1, 1]
    assert fact.value is not None and fact.value.merge_conflict is True
    assert source.wake_at() is None
