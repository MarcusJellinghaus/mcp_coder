"""Tests for the timer-path back-off of the Launch interactive cycle."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import interactive_launch
from mcp_coder.hub.core.cycles.interactive_launch import (
    STATUS_ROWS_KEY,
    InteractiveLaunchCycle,
)
from mcp_coder.hub.core.cycles.interactive_plan import BACKOFF_BASE, Backoff
from mcp_coder.hub.core.model import Fact, HubSnapshot
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.assessment_layers import CONFIRMING_REASON
from mcp_coder.workflows.vscodeclaude.cleanup import DELETE_FAILED_REASON
from mcp_coder.workflows.vscodeclaude.types import SessionAction, StatusRow
from tests.hub.builders import NOW, make_issue
from tests.hub.core.cycles.test_interactive_launch import (
    FakeLaunch,
    _ctx,
    _cycle,
    _o,
    _row,
    _snapshot,
    _store,
)
from tests.hub.session_fixtures import make_session

# --- back-off on the timer path ---------------------------------------------

KEY5 = ("owner/a", 5)
LAUNCH_ROW5 = _row("owner/a", 5, "create", folder=None)
RESTART_ROW5 = _row("owner/a", 5, SessionAction.RESTART)
DELETE_ROW5 = _row("owner/a", 5, SessionAction.DELETE)


def _backoff_snapshot(rows: Sequence[StatusRow] = (LAUNCH_ROW5,)) -> HubSnapshot:
    return _snapshot(
        issues={KEY5: make_issue(5, repo="owner/a")},
        global_facts={STATUS_ROWS_KEY: Fact(tuple(rows), NOW)},
    )


def _backoff_cycle(
    launch: FakeLaunch, monkeypatch: pytest.MonkeyPatch, retry_at: Any
) -> InteractiveLaunchCycle:
    monkeypatch.setattr(interactive_launch, "_now", lambda: NOW)
    cycle = _cycle(launch)
    if retry_at is not None:
        cycle._backoff[KEY5] = Backoff(1, retry_at)  # pylint: disable=protected-access
    return cycle


def _backoff_of(cycle: InteractiveLaunchCycle) -> dict[Any, Backoff]:
    return dict(cycle._backoff)  # pylint: disable=protected-access


def test_timer_run_without_back_off_skips_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = FakeLaunch()
    _backoff_cycle(launch, monkeypatch, None).run(_ctx(_backoff_snapshot()))

    assert launch.calls[0][1]["skip_issues"] == frozenset()


def test_timer_run_skips_an_issue_until_its_back_off_expires(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [NOW]
    launch = FakeLaunch()
    cycle = _backoff_cycle(launch, monkeypatch, NOW + timedelta(seconds=30))
    monkeypatch.setattr(interactive_launch, "_now", lambda: clock[0])
    held = _backoff_of(cycle)[KEY5]

    cycle.run(_ctx(_backoff_snapshot()))
    assert launch.calls[-1][1]["skip_issues"] == frozenset({("owner/a", 5)})
    assert _backoff_of(cycle) == {KEY5: held}  # not retried: untouched
    assert cycle.wake_at() == NOW + timedelta(seconds=30)

    clock[0] = NOW + timedelta(seconds=30)
    cycle.run(_ctx(_backoff_snapshot()))
    assert launch.calls[-1][1]["skip_issues"] == frozenset()


def test_skip_issues_are_casefolded(monkeypatch: pytest.MonkeyPatch) -> None:
    launch = FakeLaunch()
    cycle = _backoff_cycle(launch, monkeypatch, None)
    cycle._backoff[("Owner/A", 7)] = Backoff(  # pylint: disable=protected-access
        1, NOW + timedelta(minutes=1)
    )
    cycle.run(_ctx(_backoff_snapshot()))

    assert launch.calls[0][1]["skip_issues"] == frozenset({("owner/a", 7)})


@pytest.mark.parametrize(
    "row",
    [LAUNCH_ROW5, RESTART_ROW5, DELETE_ROW5],
    ids=["launch", "restart", "cleanup"],
)
def test_failed_retry_on_the_timer_path_renews_the_back_off(
    monkeypatch: pytest.MonkeyPatch, row: StatusRow
) -> None:
    launch = FakeLaunch(
        [_o("owner/a", 5, "skipped", DELETE_FAILED_REASON)],
        restart_skips={"C:/w/a_5": "branch check: no branch"},
    )
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    cycle.run(_ctx(_backoff_snapshot([row])))

    renewed = _backoff_of(cycle)[KEY5]
    assert renewed.failures == 2
    assert renewed.retry_at == NOW + 2 * BACKOFF_BASE
    assert cycle.wake_at() == renewed.retry_at


@pytest.mark.parametrize("row", [RESTART_ROW5, DELETE_ROW5], ids=["restart", "cleanup"])
def test_retry_held_as_skip_by_the_fresh_decision_keeps_the_back_off(
    monkeypatch: pytest.MonkeyPatch, row: StatusRow
) -> None:
    launch = FakeLaunch([_o("owner/a", 5, "skipped", CONFIRMING_REASON)])
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    before = _backoff_of(cycle)
    cycle.run(_ctx(_backoff_snapshot([row])))

    assert _backoff_of(cycle) == before


def test_launch_retry_of_an_issue_with_a_session_keeps_the_back_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = FakeLaunch()
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    cycle._load_store = lambda: _store(  # pylint: disable=protected-access
        [make_session(5, repo="owner/a")]
    )
    before = _backoff_of(cycle)
    cycle.run(_ctx(_backoff_snapshot()))

    assert _backoff_of(cycle) == before


@pytest.mark.parametrize(
    ("row", "kind"),
    [(LAUNCH_ROW5, "started"), (RESTART_ROW5, "restarted")],
    ids=["started", "restarted"],
)
def test_successful_retry_on_the_timer_path_clears_the_back_off(
    monkeypatch: pytest.MonkeyPatch, row: StatusRow, kind: str
) -> None:
    launch = FakeLaunch([_o("Owner/A", 5, kind)])
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    cycle.run(_ctx(_backoff_snapshot([row])))

    assert not _backoff_of(cycle)
    assert cycle.wake_at() is None


def test_launch_retry_at_capacity_keeps_the_back_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = FakeLaunch([_o("owner/a", None, "skipped", "at capacity (4/4)")])
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    before = _backoff_of(cycle)
    cycle.run(_ctx(_backoff_snapshot()))

    assert _backoff_of(cycle) == before


def test_capacity_of_another_repo_does_not_keep_the_back_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = FakeLaunch([_o("owner/b", None, "skipped", "at capacity (4/4)")])
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    cycle.run(_ctx(_backoff_snapshot()))

    assert _backoff_of(cycle)[KEY5].failures == 2


def test_expired_key_no_longer_planned_is_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = FakeLaunch()
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    cycle.run(_ctx(_backoff_snapshot([])))

    assert not _backoff_of(cycle)


def test_rate_limited_timer_run_leaves_the_back_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = FakeLaunch(raises=GitHubRateLimitError("limit", reset_at=None))
    cycle = _backoff_cycle(launch, monkeypatch, NOW - timedelta(seconds=1))
    before = _backoff_of(cycle)
    cycle.run(_ctx(_backoff_snapshot([])))

    assert _backoff_of(cycle) == before
