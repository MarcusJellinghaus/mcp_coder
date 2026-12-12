"""Tests for the requested-run path of the Launch interactive cycle (the reconciler)."""

from __future__ import annotations

import dataclasses
import logging
import threading
from collections.abc import Iterator, Sequence
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import interactive_launch, interactive_ops
from mcp_coder.hub.core.cycles.base import CycleContext
from mcp_coder.hub.core.cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    STATUS_ROWS_KEY,
    InteractiveLaunchCycle,
    LaunchCapacity,
)
from mcp_coder.hub.core.cycles.interactive_ops import NOT_STARTED_REASON
from mcp_coder.hub.core.cycles.interactive_plan import BACKOFF_BASE, Backoff
from mcp_coder.hub.core.cycles.launch_log import LOGGER_NAME
from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.interactive import SESSIONS_LOCK
from mcp_coder.hub.core.model import Fact, HubSnapshot, RepoName, RepoState
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.scheduler import ItemState, due
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.detection import LAUNCH_GRACE_SECONDS
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    LaunchOutcome,
    SessionAction,
    SessionAssessment,
    StatusRow,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    VSCodeClaudeSessionStore,
    record_outcome,
)
from tests.hub.conftest import (
    NOW,
    make_issue,
    make_registry,
    make_snapshot,
)
from tests.hub.session_fixtures import make_assessment, make_session

PREV_CAPACITY = Fact(LaunchCapacity(1, 3), NOW)
Locks = tuple[bool, bool]


def _locks() -> Locks:
    return (SESSIONS_LOCK.locked(), DETECTION_LOCK.locked())


def _assessment(
    folder: str,
    action: SessionAction,
    *,
    active: bool = False,
    within_grace: bool = False,
) -> SessionAssessment:
    base = make_assessment(folder, action=action, reason=str(action))
    return dataclasses.replace(
        base,
        signals=dataclasses.replace(base.signals, within_grace=within_grace),
        verdict=dataclasses.replace(base.verdict, active=active),
    )


def _row(
    number: int, kind: Any, *, repo: str = "owner/a", session: bool = True
) -> StatusRow:
    folder = f"C:/w/{repo.split('/')[-1]}_{number}" if session else None
    return StatusRow(repo, number, folder, kind, "status-04", "Clean", "-", "-")


class Fakes:  # pylint: disable=too-many-instance-attributes
    """Monkeypatched vscodeclaude calls of the reconciler; scripted per test."""

    def __init__(self) -> None:
        self.store: list[VSCodeClaudeSession] = []
        self.batch: dict[str, SessionAssessment] = {}
        self.fresh: dict[str, SessionAssessment] = {}
        self.stamped = False
        self.max_sessions = 3
        self.cleanup_kind: str | None = "deleted"
        self.restart_reason: str | None = None  # None: restart succeeds
        self.start_ok = True
        self.raises: dict[str, Exception] = {}
        self.assess_calls: list[tuple[list[str], Locks]] = []
        self.stamp_calls = 0
        self.audit_calls: list[list[str]] = []
        self.cleanup_calls: list[str] = []
        self.restart_calls: list[tuple[list[str], Locks]] = []
        self.start_calls: list[tuple[dict[str, Any], Locks]] = []
        self.launch_calls = 0
        self.clock = NOW

    # --- vscodeclaude stand-ins -------------------------------------------
    def build_assessments(
        self, sessions: list[VSCodeClaudeSession], cache: Any, **kwargs: Any
    ) -> dict[str, SessionAssessment]:
        assert kwargs["fetch_missing"] is False
        assert cache is not None
        first = not self.assess_calls
        self.assess_calls.append(([s["folder"] for s in sessions], _locks()))
        source = self.batch if first else {**self.batch, **self.fresh}
        return {
            s["folder"]: source[s["folder"]] for s in sessions if s["folder"] in source
        }

    def stamp_inactive_since(self, assessments: Any) -> bool:
        self.stamp_calls += 1
        return self.stamped

    def append_assessment_audit(self, assessments: Any, sessions: Any) -> None:
        self.audit_calls.append(list(assessments))

    def cleanup_session(
        self,
        session: VSCodeClaudeSession,
        assessment: SessionAssessment,
        workspace_base: str,
        **kwargs: Any,
    ) -> str | None:
        self.cleanup_calls.append(session["folder"])
        if self.cleanup_kind == "deleted":
            record_outcome(
                kwargs["outcomes"],
                session["repo"],
                session["issue_number"],
                "deleted",
                "closed",
            )
        return self.cleanup_kind

    def restart_closed_sessions(
        self,
        assessments: dict[str, SessionAssessment],
        cache: Any,
        **kwargs: Any,
    ) -> list[VSCodeClaudeSession]:
        self.restart_calls.append((list(assessments), _locks()))
        if "restart" in self.raises:
            raise self.raises["restart"]
        for folder in assessments:
            session = next(s for s in self.store if s["folder"] == folder)
            if self.restart_reason is None:
                kwargs["restarted"].append(session)
                record_outcome(
                    kwargs["outcomes"],
                    session["repo"],
                    session["issue_number"],
                    "restarted",
                    "",
                )
            else:
                kwargs["skip_reasons"][folder] = self.restart_reason
        return list(kwargs["restarted"])

    def process_eligible_issues(self, **kwargs: Any) -> list[VSCodeClaudeSession]:
        self.start_calls.append((kwargs, _locks()))
        if "start" in self.raises:
            raise self.raises["start"]
        issue = kwargs["all_cached_issues"][0]
        if not self.start_ok:
            return []
        repo = issue["url"].removeprefix("https://github.com/").split("/issues/")[0]
        record_outcome(
            kwargs["outcomes"], repo, issue["number"], "started", "status-04"
        )
        return [make_session(issue["number"], repo=repo)]

    def launch(self, *args: Any, **kwargs: Any) -> LaunchCycleResult:
        self.launch_calls += 1
        return LaunchCycleResult([], [], 0, kwargs["max_sessions"], [])

    # --- cycle wiring ------------------------------------------------------
    def load_store(self) -> VSCodeClaudeSessionStore:
        return {"sessions": list(self.store), "last_updated": "2026-01-01T00:00:00Z"}

    def load_config(self) -> VSCodeClaudeConfig:
        return {"workspace_base": "C:/w", "max_sessions": self.max_sessions}

    def cycle(self, **kwargs: Any) -> InteractiveLaunchCycle:
        return InteractiveLaunchCycle(
            launch=self.launch,
            load_config=self.load_config,
            load_store=self.load_store,
            **kwargs,
        )

    def add_session(
        self,
        number: int,
        batch: SessionAction,
        fresh: SessionAction | None = None,
        *,
        active: bool = False,
        within_grace: bool = False,
        fresh_grace: bool = False,
    ) -> VSCodeClaudeSession:
        session = make_session(number, repo="owner/a")
        self.store.append(session)
        folder = session["folder"]
        self.batch[folder] = _assessment(
            folder, batch, active=active, within_grace=within_grace
        )
        if fresh is not None or fresh_grace:
            self.fresh[folder] = _assessment(
                folder, fresh or batch, within_grace=fresh_grace
            )
        return session


@pytest.fixture(name="fakes")
def fixture_fakes(monkeypatch: pytest.MonkeyPatch) -> Iterator[Fakes]:
    """Patch the reconciler's vscodeclaude calls and its clock with one ``Fakes``."""
    fakes = Fakes()
    for name in (
        "build_assessments",
        "stamp_inactive_since",
        "append_assessment_audit",
        "cleanup_session",
    ):
        monkeypatch.setattr(interactive_launch, name, getattr(fakes, name))
    for name in (
        "build_assessments",
        "restart_closed_sessions",
        "process_eligible_issues",
    ):
        monkeypatch.setattr(interactive_ops, name, getattr(fakes, name))
    monkeypatch.setattr(interactive_launch, "_now", lambda: fakes.clock)
    yield fakes
    assert not SESSIONS_LOCK.locked()
    assert not DETECTION_LOCK.locked()


def _snapshot(
    rows: Sequence[StatusRow] = (),
    *,
    issues: Sequence[int] = (),
    delivered: bool = True,
) -> HubSnapshot:
    state = RepoState(last_fetched=NOW) if delivered else RepoState()
    return make_snapshot(
        issues={("owner/a", n): make_issue(n, repo="owner/a") for n in issues},
        repos={RepoName("a"): state},
        global_facts={
            STATUS_ROWS_KEY: Fact(tuple(rows), NOW),
            LAUNCH_CAPACITY: PREV_CAPACITY,
        },
    )


def _ctx(
    snapshot: HubSnapshot,
    *,
    requested: bool = True,
    stop: threading.Event | None = None,
) -> CycleContext:
    return CycleContext(
        repos=(RepoName("a"),),
        registry=make_registry("a"),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=snapshot,
        stop=stop or threading.Event(),
        requested=requested,
    )


def _outcomes(result: Any, number: int) -> tuple[LaunchOutcome, ...]:
    value: tuple[LaunchOutcome, ...] = result.facts[("owner/a", number)].value
    return value


def _launch_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == LOGGER_NAME]


# --- carry-over -------------------------------------------------------------


def test_no_delivered_repo_carries_over(fakes: Fakes) -> None:
    result = fakes.cycle().run(_ctx(_snapshot(delivered=False)))

    assert not fakes.assess_calls
    assert not result.facts
    assert result.global_facts == {LAUNCH_CAPACITY: PREV_CAPACITY}


def test_locks_not_taken_carries_over(fakes: Fakes) -> None:
    held = threading.Event()
    release = threading.Event()

    def holder() -> None:
        with SESSIONS_LOCK:
            held.set()
            release.wait(5)

    thread = threading.Thread(target=holder, daemon=True)
    thread.start()
    assert held.wait(5)
    stop = threading.Event()
    stop.set()
    try:
        result = fakes.cycle(lock_poll=0.01).run(_ctx(_snapshot(), stop=stop))
    finally:
        release.set()
        thread.join(5)

    assert not fakes.assess_calls
    assert result.global_facts == {LAUNCH_CAPACITY: PREV_CAPACITY}


def test_timer_run_still_runs_the_full_cycle(fakes: Fakes) -> None:
    fakes.cycle().run(_ctx(_snapshot(), requested=False))

    assert fakes.launch_calls == 1
    assert not fakes.assess_calls


# --- assessment, stamping and audit ------------------------------------------


def test_one_batch_assessment_under_both_locks_then_stamping(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.KEEP_ACTIVE, active=True)
    fakes.cycle().run(_ctx(_snapshot([_row(1, SessionAction.KEEP_ACTIVE)])))

    assert fakes.assess_calls == [(["C:/w/a_1"], (True, True))]
    assert fakes.stamp_calls == 1


@pytest.mark.parametrize("stamped", [True, False])
def test_audit_only_when_stamped_without_acting(fakes: Fakes, stamped: bool) -> None:
    fakes.stamped = stamped
    fakes.add_session(1, SessionAction.KEEP_ACTIVE, active=True)
    fakes.cycle().run(_ctx(_snapshot([_row(1, SessionAction.KEEP_ACTIVE)])))

    assert fakes.audit_calls == ([["C:/w/a_1"]] if stamped else [])


def test_audit_when_an_operation_acted(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.DELETE)
    fakes.cycle().run(_ctx(_snapshot([_row(1, SessionAction.DELETE)])))

    assert fakes.audit_calls == [["C:/w/a_1"]]


# --- cleanup ---------------------------------------------------------------


def test_cleanup_acts_on_a_fresh_delete(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.DELETE)
    result = fakes.cycle().run(_ctx(_snapshot([_row(1, SessionAction.DELETE)])))

    assert fakes.cleanup_calls == ["C:/w/a_1"]
    assert fakes.assess_calls[1] == (["C:/w/a_1"], (True, True))
    assert [o.kind for o in _outcomes(result, 1)] == ["deleted"]


def test_cleanup_not_called_when_the_fresh_decision_changed(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.DELETE, SessionAction.SKIP)
    result = fakes.cycle().run(_ctx(_snapshot([_row(1, SessionAction.DELETE)])))

    assert not fakes.cleanup_calls
    assert not result.facts
    assert not fakes.audit_calls


def test_failed_cleanup_backs_off(fakes: Fakes) -> None:
    fakes.cleanup_kind = "skipped"
    fakes.add_session(1, SessionAction.DELETE)
    cycle = fakes.cycle()
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.DELETE)])))
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.DELETE)])))

    assert fakes.cleanup_calls == ["C:/w/a_1"]


# --- restart ---------------------------------------------------------------


def test_restart_within_grace_is_skipped_without_back_off(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.RESTART, fresh_grace=True)
    cycle = fakes.cycle()
    result = cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))

    assert not fakes.restart_calls
    assert not result.facts
    fakes.fresh.clear()
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))
    assert len(fakes.restart_calls) == 1  # no back-off held it


def test_restart_runs_without_the_detection_lock(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.RESTART)
    fakes.cycle().run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))

    assert fakes.restart_calls == [(["C:/w/a_1"], (True, False))]


def test_restart_success_clears_the_back_off(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.RESTART)
    cycle = fakes.cycle()
    fakes.restart_reason = "issue closed"
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))
    assert len(fakes.restart_calls) == 1

    fakes.clock = NOW + BACKOFF_BASE
    fakes.restart_reason = None
    result = cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))
    assert len(fakes.restart_calls) == 2
    assert [o.kind for o in _outcomes(result, 1)] == ["restarted"]

    fakes.restart_reason = "issue closed"
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))
    assert len(fakes.restart_calls) == 3  # cleared: retried at once


def test_restart_skip_reason_records_skipped_and_backs_off(fakes: Fakes) -> None:
    fakes.restart_reason = "workspace file missing"
    fakes.add_session(1, SessionAction.RESTART)
    cycle = fakes.cycle()
    result = cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))

    (outcome,) = _outcomes(result, 1)
    assert (outcome.kind, outcome.reason) == ("skipped", "workspace file missing")

    fakes.clock = NOW + BACKOFF_BASE - timedelta(seconds=1)
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))
    assert len(fakes.restart_calls) == 1  # backed off until retry_at

    fakes.clock = NOW + BACKOFF_BASE
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))
    assert len(fakes.restart_calls) == 2


def test_rate_limit_in_an_operation_stops_the_batch(fakes: Fakes) -> None:
    exc = GitHubRateLimitError("limit", reset_at=None)
    fakes.raises["restart"] = exc
    fakes.add_session(1, SessionAction.RESTART)
    fakes.add_session(2, SessionAction.RESTART)
    rows = [_row(1, SessionAction.RESTART), _row(2, SessionAction.RESTART)]
    result = fakes.cycle().run(_ctx(_snapshot(rows)))

    assert result.rate_limit is exc
    assert len(fakes.restart_calls) == 1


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


# --- outcome accumulation -----------------------------------------------------


def test_outcomes_accumulate_across_runs_and_expire(fakes: Fakes) -> None:
    cycle = fakes.cycle()
    cycle.run(_ctx(_snapshot([_row(5, "create", session=False)], issues=[5])))

    fakes.clock = NOW + timedelta(minutes=2)
    second = cycle.run(_ctx(_snapshot([_row(6, "create", session=False)], issues=[6])))
    assert set(second.facts) == {("owner/a", 5), ("owner/a", 6)}

    fakes.clock = NOW + 2 * cycle.interval
    third = cycle.run(_ctx(_snapshot()))
    assert set(third.facts) == {("owner/a", 6)}
