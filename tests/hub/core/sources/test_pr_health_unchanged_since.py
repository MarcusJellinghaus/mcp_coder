"""Tests for hub.core.sources.pr_health: ``RowMemory.pr_unchanged_since``."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import IssueKey
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.sources.pr_health import PrHealthSource
from tests.hub.core.sources.test_pr_health import FINAL, REPO, Env, _ctx, _issue
from tests.hub.core.sources.test_pr_health import fixture_env as fixture_env
from tests.hub.core.sources.test_pr_health_open_prs import _ctx as _pr_ctx
from tests.hub.core.sources.test_pr_health_open_prs import _pr
from tests.hub.core.sources.test_pr_health_unknown_recheck import OpenPrScript
from tests.hub.core.sources.test_pr_health_unknown_recheck import (
    fixture_open_prs as fixture_open_prs,
)
from tests.hub.fakes import FakeClock

KEY = (REPO, 1)
PR_KEY = (REPO, 8)
CI_FAILED = replace(FINAL, ci_conclusion="failure")


def _unchanged_since(result: SourceResult, key: IssueKey) -> datetime | None:
    return result.memory[key](RowMemory()).pr_unchanged_since


def test_same_health_keeps_the_unchanged_since_time(env: Env) -> None:
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    started = clock()

    first = source.poll(ctx)
    clock.advance(timedelta(minutes=1))
    second = source.poll(ctx)

    assert env.assessed() == [1, 1]
    assert _unchanged_since(first, KEY) == started
    assert _unchanged_since(second, KEY) == started


def test_changed_health_restarts_the_unchanged_since_time(env: Env) -> None:
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    source.poll(ctx)

    env.results[1] = CI_FAILED
    clock.advance(timedelta(minutes=1))
    second = source.poll(ctx)

    assert _unchanged_since(second, KEY) == clock()


def test_failed_run_keeps_the_unchanged_since_time(env: Env) -> None:
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx(dict([_issue(1)]))
    started = clock()
    source.poll(ctx)

    env.results[1] = RuntimeError("boom")
    clock.advance(timedelta(minutes=1))
    second = source.poll(ctx)

    assert second.facts[KEY].error is not None
    assert _unchanged_since(second, KEY) == started


def test_update_also_sets_the_pr_number(env: Env) -> None:
    del env
    clock = FakeClock()

    result = PrHealthSource(clock=clock).poll(_ctx(dict([_issue(1)])))

    new = result.memory[KEY](RowMemory())
    assert new == RowMemory(last_pr_number=FINAL.pr_number, pr_unchanged_since=clock())


def test_pr_row_same_health_keeps_the_unchanged_since_time(
    open_prs: OpenPrScript,
) -> None:
    open_prs.prs = [_pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    started = clock()

    first = source.poll(_pr_ctx())
    clock.advance(timedelta(seconds=10))
    second = source.poll(_pr_ctx())

    assert open_prs.assessed == [8, 8]
    assert _unchanged_since(first, PR_KEY) == started
    assert _unchanged_since(second, PR_KEY) == started
    assert second.memory[PR_KEY](RowMemory()).last_pr_number is None


def test_pr_row_changed_health_restarts_the_unchanged_since_time(
    open_prs: OpenPrScript,
) -> None:
    open_prs.prs = [_pr(8)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    source.poll(_pr_ctx())

    open_prs.results[8] = CI_FAILED
    clock.advance(timedelta(seconds=10))
    second = source.poll(_pr_ctx())

    assert _unchanged_since(second, PR_KEY) == clock()
