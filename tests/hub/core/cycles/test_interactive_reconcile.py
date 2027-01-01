"""Tests for the requested-run path of the Launch interactive cycle (the reconciler)."""

from __future__ import annotations

import dataclasses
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
from mcp_coder.hub.core.cycles.interactive_plan import BACKOFF_BASE
from mcp_coder.hub.core.cycles.launch_log import LOGGER_NAME
from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.interactive import SESSIONS_LOCK
from mcp_coder.hub.core.model import Fact, HubSnapshot, RepoName, RepoState
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.assessment import WindowAsker
from mcp_coder.workflows.vscodeclaude.session_restart import RestartResult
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
from tests.hub.builders import (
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
        self.restart_empty = False  # True: restart returns no result
        self.start_ok = True
        self.raises: dict[str, Exception] = {}
        self.assess_calls: list[tuple[list[str], Locks]] = []
        self.askers: list[Any] = []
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
        assert cache is not None
        first = not self.assess_calls
        self.assess_calls.append(([s["folder"] for s in sessions], _locks()))
        self.askers.append(kwargs.get("window_asker"))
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
    ) -> list[RestartResult]:
        self.restart_calls.append((list(assessments), _locks()))
        if "restart" in self.raises:
            raise self.raises["restart"]
        if self.restart_empty:
            return []
        results: list[RestartResult] = []
        for folder in assessments:
            session = next(s for s in self.store if s["folder"] == folder)
            if self.restart_reason is None:
                results.append(RestartResult(folder, session=session))
            else:
                results.append(RestartResult(folder, skip_reason=self.restart_reason))
        return results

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
        return LaunchCycleResult([], [], 0, args[1]["max_sessions"], [])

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


def test_one_window_asker_for_the_operations_only(fakes: Fakes) -> None:
    rows = []
    for number in (1, 2):
        fakes.add_session(number, SessionAction.DELETE)
        rows.append(_row(number, SessionAction.DELETE))

    fakes.cycle().run(_ctx(_snapshot(rows)))

    batch, first, second = fakes.askers
    assert batch is None
    assert isinstance(first, WindowAsker)
    assert first is second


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


def test_restart_success_records_one_restarted_outcome(fakes: Fakes) -> None:
    fakes.add_session(1, SessionAction.RESTART)

    result = fakes.cycle().run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))

    (outcome,) = _outcomes(result, 1)
    assert (outcome.kind, outcome.reason) == ("restarted", fakes.store[0]["status"])


def test_restart_without_result_records_not_restarted_and_backs_off(
    fakes: Fakes,
) -> None:
    fakes.restart_empty = True
    fakes.add_session(1, SessionAction.RESTART)
    cycle = fakes.cycle()
    result = cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))

    (outcome,) = _outcomes(result, 1)
    assert (outcome.kind, outcome.reason) == ("skipped", "not restarted")

    fakes.clock = NOW + BACKOFF_BASE - timedelta(seconds=1)
    cycle.run(_ctx(_snapshot([_row(1, SessionAction.RESTART)])))
    assert len(fakes.restart_calls) == 1  # failed: backed off until retry_at


def test_rate_limit_in_an_operation_stops_the_batch(fakes: Fakes) -> None:
    exc = GitHubRateLimitError("limit", reset_at=None)
    fakes.raises["restart"] = exc
    fakes.add_session(1, SessionAction.RESTART)
    fakes.add_session(2, SessionAction.RESTART)
    rows = [_row(1, SessionAction.RESTART), _row(2, SessionAction.RESTART)]
    result = fakes.cycle().run(_ctx(_snapshot(rows)))

    assert result.rate_limit is exc
    assert len(fakes.restart_calls) == 1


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
