"""Tests for the launch operations of the Launch interactive cycle's requested run."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import interactive_launch
from mcp_coder.hub.core.cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    LaunchCapacity,
)
from mcp_coder.hub.core.cycles.interactive_ops import NOT_STARTED_REASON
from mcp_coder.hub.core.cycles.interactive_plan import BACKOFF_BASE, Backoff
from mcp_coder.hub.core.cycles.launch_log import LOGGER_NAME
from mcp_coder.hub.core.scheduler import ItemState, due
from mcp_coder.workflows.vscodeclaude.detection import LAUNCH_GRACE_SECONDS
from mcp_coder.workflows.vscodeclaude.types import SessionAction, VSCodeClaudeSession
from tests.hub.builders import NOW
from tests.hub.core.cycles.test_interactive_reconcile import (
    Fakes,
    _assessment,
    _ctx,
    _launch_lines,
    _outcomes,
    _row,
    _snapshot,
)
from tests.hub.core.cycles.test_interactive_reconcile import (
    fixture_fakes as fixture_fakes,
)
from tests.hub.session_fixtures import make_session

# --- launch ----------------------------------------------------------------


def test_launch_runs_under_sessions_lock_only(fakes: Fakes) -> None:
    result = fakes.cycle().run(
        _ctx(_snapshot([_row(5, "create", session=False)], issues=[5]))
    )

    ((kwargs, locks),) = fakes.start_calls
    assert locks == (True, False)
    assert kwargs["repo_name"] == "a"
    assert kwargs["repo_config"] == {"repo_url": "https://github.com/owner/a"}
    assert kwargs["current_count"] == 0
    assert kwargs["max_sessions"] == 3
    assert [i["number"] for i in kwargs["all_cached_issues"]] == [5]
    assert [o.kind for o in _outcomes(result, 5)] == ["started"]
    assert result.global_facts[LAUNCH_CAPACITY].value == LaunchCapacity(1, 3)
    assert result.global_facts[LAUNCH_CAPACITY].fetched_at == NOW


def test_launch_at_capacity_counts_a_within_grace_session(
    fakes: Fakes, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    fakes.max_sessions = 2
    fakes.add_session(1, SessionAction.KEEP_ACTIVE, active=True)
    fakes.add_session(2, SessionAction.SKIP, within_grace=True)
    rows = [
        _row(1, SessionAction.KEEP_ACTIVE),
        _row(2, SessionAction.SKIP),
        _row(5, "create", session=False),
    ]
    result = fakes.cycle().run(_ctx(_snapshot(rows, issues=[5])))

    assert not fakes.start_calls
    assert "owner/a skipped: at capacity (2/2)" in _launch_lines(caplog)
    assert result.global_facts[LAUNCH_CAPACITY].value == LaunchCapacity(2, 2)


def test_launch_skipped_when_the_store_has_a_session_for_the_key(
    fakes: Fakes,
) -> None:
    session = make_session(5, repo="Owner/A", folder="C:/w/other_5")
    fakes.store.append(session)
    fakes.cycle().run(_ctx(_snapshot([_row(5, "create", session=False)], issues=[5])))

    assert not fakes.start_calls


def test_a_start_takes_a_slot_for_the_next_launch(
    fakes: Fakes, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    fakes.max_sessions = 1
    rows = [_row(5, "create", session=False), _row(6, "create", session=False)]
    result = fakes.cycle().run(_ctx(_snapshot(rows, issues=[5, 6])))

    assert len(fakes.start_calls) == 1
    assert "owner/a skipped: at capacity (1/1)" in _launch_lines(caplog)
    assert result.global_facts[LAUNCH_CAPACITY].value == LaunchCapacity(1, 1)


def test_a_session_started_during_the_batch_counts_against_capacity(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    fakes.max_sessions = 2

    def user_starts_a_session(assessments: Any) -> bool:
        # Runs after the batch assessment, before the first operation.
        session = make_session(9, repo="owner/a")
        fakes.store.append(session)
        fakes.fresh[session["folder"]] = _assessment(
            session["folder"], SessionAction.SKIP, within_grace=True
        )
        return False

    monkeypatch.setattr(
        interactive_launch, "stamp_inactive_since", user_starts_a_session
    )
    rows = [_row(5, "create", session=False), _row(6, "create", session=False)]
    result = fakes.cycle().run(_ctx(_snapshot(rows, issues=[5, 6])))

    assert [kwargs["current_count"] for kwargs, _ in fakes.start_calls] == [1]
    assert result.global_facts[LAUNCH_CAPACITY].value == LaunchCapacity(2, 2)
    assert all(locks == (True, True) for _, locks in fakes.assess_calls[1:])


def test_a_restart_takes_a_slot_for_the_next_launch(fakes: Fakes) -> None:
    fakes.max_sessions = 1
    fakes.add_session(1, SessionAction.RESTART)
    rows = [_row(1, SessionAction.RESTART), _row(5, "create", session=False)]
    fakes.cycle().run(_ctx(_snapshot(rows, issues=[5])))

    assert len(fakes.restart_calls) == 1
    assert not fakes.start_calls


def test_launch_not_started_records_skipped_and_backs_off(fakes: Fakes) -> None:
    fakes.start_ok = False
    cycle = fakes.cycle()
    snapshot = _snapshot([_row(5, "create", session=False)], issues=[5])
    result = cycle.run(_ctx(snapshot))

    (outcome,) = _outcomes(result, 5)
    assert (outcome.kind, outcome.reason) == ("skipped", NOT_STARTED_REASON)
    cycle.run(_ctx(snapshot))
    assert len(fakes.start_calls) == 1


def test_backed_off_key_is_not_planned_until_retry_at(fakes: Fakes) -> None:
    cycle = fakes.cycle()
    cycle._backoff[("owner/a", 5)] = Backoff(  # pylint: disable=protected-access
        1, NOW + timedelta(seconds=30)
    )
    snapshot = _snapshot([_row(5, "create", session=False)], issues=[5])
    cycle.run(_ctx(snapshot))
    assert not fakes.start_calls

    fakes.clock = NOW + timedelta(seconds=30)
    cycle.run(_ctx(snapshot))
    assert len(fakes.start_calls) == 1
    assert ("owner/a", 5) not in cycle._backoff  # pylint: disable=protected-access


def test_wake_at_follows_the_back_off(fakes: Fakes) -> None:
    fakes.start_ok = False
    cycle = fakes.cycle()
    assert cycle.wake_at() is None
    snapshot = _snapshot([_row(5, "create", session=False)], issues=[5])
    cycle.run(_ctx(snapshot))
    assert cycle.wake_at() == NOW + BACKOFF_BASE

    fakes.clock = NOW + timedelta(seconds=30)
    cycle._backoff[("owner/a", 6)] = Backoff(  # pylint: disable=protected-access
        1, NOW + timedelta(seconds=40)
    )
    cycle.run(_ctx(_snapshot()))
    assert cycle.wake_at() == NOW + timedelta(seconds=40)

    fakes.clock = NOW + BACKOFF_BASE
    fakes.start_ok = True
    cycle.run(_ctx(snapshot))
    assert cycle.wake_at() is None


def _in_grace(session: VSCodeClaudeSession, seconds: int) -> None:
    session["started_at"] = (NOW - timedelta(seconds=seconds)).isoformat()


def test_inactive_session_in_grace_is_stamped_once_grace_ends(fakes: Fakes) -> None:
    session = fakes.add_session(1, SessionAction.SKIP, within_grace=True)
    _in_grace(session, 20)
    cycle = fakes.cycle()
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.SKIP)])))
    grace_end = NOW + timedelta(seconds=LAUNCH_GRACE_SECONDS - 20)
    assert cycle.wake_at() == grace_end

    # The wake makes the cycle due before its fallback timer.
    name = cycle.name
    start = NOW + cycle.min_gap
    state = {name: ItemState(last_started=NOW, last_timer_run=NOW)}
    assert not due(state, {name: cycle.interval}, start, min_gaps={name: cycle.min_gap})
    assert due(
        state,
        {name: cycle.interval},
        start,
        min_gaps={name: cycle.min_gap},
        wakes={name: cycle.wake_at()},
    ) == [name]

    # That requested run sees the session outside grace and stamps it.
    fakes.clock = start
    fakes.batch[session["folder"]] = _assessment(session["folder"], SessionAction.SKIP)
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.SKIP)])))
    assert fakes.stamp_calls == 2
    assert cycle.wake_at() is None


def test_active_session_in_grace_does_not_wake(fakes: Fakes) -> None:
    session = fakes.add_session(
        1, SessionAction.KEEP_ACTIVE, active=True, within_grace=True
    )
    _in_grace(session, 20)
    cycle = fakes.cycle()
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.KEEP_ACTIVE)])))
    assert cycle.wake_at() is None


def test_timer_run_wakes_at_the_grace_end_of_a_session_in_grace(fakes: Fakes) -> None:
    session = fakes.add_session(1, SessionAction.SKIP)
    _in_grace(session, 50)
    cycle = fakes.cycle()
    cycle.run(_ctx(_snapshot(), requested=False))
    assert cycle.wake_at() == NOW + timedelta(seconds=LAUNCH_GRACE_SECONDS - 50)
