"""Tests for hub.core.sources.pr_health: the handled watermark of PR rows."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources import pr_health as pr_health_module
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.pr_health import OPEN_PRS, OpenPrs, PrHealthSource
from mcp_coder.hub.core.sources.pr_health_rules import (
    RECHECK,
    watermark_changed,
)
from mcp_coder.mcp_workspace_github import OpenPullRequest
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.core.sources.test_pr_health import FINAL, Env, FakeCache
from tests.hub.core.sources.test_pr_health import fixture_env as fixture_env
from tests.hub.core.sources.test_pr_health_open_prs import _ctx as _pr_ctx
from tests.hub.core.sources.test_pr_health_open_prs import _pr
from tests.hub.fakes import FakeClock

T1 = "2026-12-18T10:00:00+00:00"
T2 = "2026-12-18T11:00:00+00:00"
CI_RUNNING = replace(FINAL, ci_status="in_progress", ci_conclusion=None)
"""Not final: the PR row is next due after ``RECHECK``."""


@dataclass
class Script:
    """Scripted open PRs and ``assess_open_pr`` outcomes; records ``handled_at``."""

    prs: list[OpenPullRequest] = field(default_factory=list)
    results: dict[int, PrHealth | Exception] = field(default_factory=dict)
    calls: list[tuple[int, str | None]] = field(default_factory=list)


@pytest.fixture(name="script")
def fixture_script(env: Env, monkeypatch: pytest.MonkeyPatch) -> Script:
    """Serve scripted open PRs; the fake keeps ``handled_at`` as ``review_watermark``."""
    del env
    script = Script()

    def fake_open_prs(self: FakeCache) -> list[OpenPullRequest]:
        del self
        return list(script.prs)

    def fake_assess_open_pr(pr: OpenPullRequest, **kwargs: Any) -> PrHealth:
        handled = kwargs.get("handled_at")
        script.calls.append((pr["number"], handled))
        outcome = script.results.get(pr["number"], CI_RUNNING)
        if isinstance(outcome, Exception):
            raise outcome
        return replace(
            outcome,
            issue_number=None,
            pr_number=pr["number"],
            review_watermark=handled,
        )

    monkeypatch.setattr(FakeCache, "open_prs", fake_open_prs)
    monkeypatch.setattr(pr_health_module, "assess_open_pr", fake_assess_open_pr)
    monkeypatch.setattr(pr_health_module, "closing_issue_numbers", lambda *a: ())
    return script


def _ctx(handled: dict[str, str] | None = None) -> PollContext:
    settings: dict[str, Any] = {"prs": {"unlinked": "all"}}
    if handled is not None:
        settings["prs"]["comments_handled"] = handled
    return replace(_pr_ctx(), settings=Settings(settings))


def _rows(source: PrHealthSource, ctx: PollContext) -> OpenPrs:
    fact = source.poll(ctx).global_facts[OPEN_PRS]
    assert isinstance(fact.value, OpenPrs)
    return fact.value


@pytest.mark.parametrize(
    ("health", "handled_at", "expected"),
    [
        (replace(FINAL, review_watermark=T1), T1, False),
        (replace(FINAL, review_watermark=None), None, False),
        (replace(FINAL, review_watermark=T1), T2, True),
        (replace(FINAL, review_watermark=None), T1, True),
        (replace(FINAL, review_watermark=T1), None, True),
        (None, T1, False),
        (None, None, False),
    ],
)
def test_watermark_changed(
    health: PrHealth | None, handled_at: str | None, expected: bool
) -> None:
    assert watermark_changed(health, handled_at) is expected


def test_assess_open_pr_gets_the_stored_watermark(script: Script) -> None:
    script.prs = [_pr(7), _pr(8)]
    source = PrHealthSource(clock=FakeClock())
    rows = _rows(source, _ctx({"Owner/Repo#7": T1})).rows
    assert sorted(script.calls) == [(7, T1), (8, None)]
    assert [row.health.review_watermark for row in rows if row.health] == [T1, None]


def test_equal_watermark_serves_from_memory(script: Script) -> None:
    script.prs = [_pr(7)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx({"owner/repo#7": T1})
    _rows(source, ctx)
    clock.advance(timedelta(seconds=30))
    _rows(source, ctx)
    assert script.calls == [(7, T1)]


def test_changed_watermark_reassesses_before_due(script: Script) -> None:
    script.prs = [_pr(7)]
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    _rows(source, _ctx())
    clock.advance(timedelta(seconds=30))
    rows = _rows(source, _ctx({"owner/repo#7": T2})).rows
    assert script.calls == [(7, None), (7, T2)]
    assert rows[0].health is not None
    assert rows[0].health.review_watermark == T2


def test_failed_first_assessment_waits_for_recheck(script: Script) -> None:
    script.prs = [_pr(7)]
    script.results[7] = RuntimeError("boom")
    clock = FakeClock()
    source = PrHealthSource(clock=clock)
    ctx = _ctx({"owner/repo#7": T1})
    rows = _rows(source, ctx).rows
    assert rows[0].health is None
    assert script.calls == [(7, T1)]

    clock.advance(timedelta(seconds=30))
    _rows(source, ctx)
    assert script.calls == [(7, T1)]

    clock.advance(RECHECK)
    _rows(source, ctx)
    assert script.calls == [(7, T1), (7, T1)]
