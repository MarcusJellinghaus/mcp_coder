"""Tests for hub.core.cycles.interactive_launch: the Launch interactive cycle."""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import CYCLES, interactive_launch
from mcp_coder.hub.core.cycles.base import CycleContext, TriggeredCycle
from mcp_coder.hub.core.cycles.interactive_launch import (
    CYCLE_NAME,
    LAUNCH_CAPACITY,
    LAUNCH_OUTCOMES,
    STATUS_ROWS_KEY,
    InteractiveLaunchCycle,
    LaunchCapacity,
)
from mcp_coder.hub.core.cycles.interactive_plan import BACKOFF_BASE, Backoff
from mcp_coder.hub.core.cycles.launch_log import LOGGER_NAME
from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.interactive import SESSIONS_LOCK
from mcp_coder.hub.core.model import Fact, HubSnapshot, RepoName, RepoState
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import STATUS_ROWS
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.assessment_layers import CONFIRMING_REASON
from mcp_coder.workflows.vscodeclaude.cleanup import DELETE_FAILED_REASON
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    LaunchOutcome,
    SessionAction,
    StatusRow,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    VSCodeClaudeSessionStore,
)
from tests.hub.conftest import (
    NOW,
    make_issue,
    make_registry,
    make_snapshot,
)
from tests.hub.session_fixtures import make_session

CONFIG: VSCodeClaudeConfig = {"workspace_base": "C:/w", "max_sessions": 4}
PREV_CAPACITY = Fact(LaunchCapacity(1, 3), NOW)


def _o(repo: str, issue: int | None, kind: Any = "started", reason: str = "") -> Any:
    return LaunchOutcome(repo, issue, kind, reason, NOW)


class FakeLaunch:
    """``run_launch_cycle`` stand-in: records calls, appends scripted outcomes."""

    def __init__(
        self,
        outcomes: Sequence[LaunchOutcome] = (),
        *,
        current: int = 2,
        raises: Exception | None = None,
        restart_skips: dict[str, str] | None = None,
    ) -> None:
        self.outcomes = list(outcomes)
        self.current = current
        self.raises = raises
        self.restart_skips = dict(restart_skips or {})
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.locks_held: list[tuple[bool, bool]] = []

    def __call__(self, *args: Any, **kwargs: Any) -> LaunchCycleResult:
        self.calls.append((args, kwargs))
        self.locks_held.append((SESSIONS_LOCK.locked(), DETECTION_LOCK.locked()))
        kwargs["outcomes"].extend(self.outcomes)
        kwargs["restart_skip_reasons"].update(self.restart_skips)
        if self.raises is not None:
            raise self.raises
        return LaunchCycleResult(
            restarted=[],
            started=[],
            current_count=self.current,
            max_sessions=kwargs["max_sessions"],
            active_folders=[],
        )


def _store(
    sessions: Sequence[VSCodeClaudeSession] = (),
) -> VSCodeClaudeSessionStore:
    return {"sessions": list(sessions), "last_updated": "2026-01-01T00:00:00Z"}


def _cycle(launch: FakeLaunch, **kwargs: Any) -> InteractiveLaunchCycle:
    return InteractiveLaunchCycle(
        launch=launch, load_config=lambda: CONFIG, load_store=_store, **kwargs
    )


def _snapshot(
    delivered: Sequence[str] = ("a", "b"),
    undelivered: Sequence[str] = (),
    **overrides: Any,
) -> HubSnapshot:
    repos = {RepoName(n): RepoState(last_fetched=NOW) for n in delivered}
    repos.update({RepoName(n): RepoState() for n in undelivered})
    overrides.setdefault("issues", {})
    return make_snapshot(repos=repos, **overrides)


def _ctx(
    snapshot: HubSnapshot,
    repos: Sequence[str] = ("a", "b"),
    registry: RepoRegistry | None = None,
    stop: threading.Event | None = None,
) -> CycleContext:
    return CycleContext(
        repos=tuple(RepoName(r) for r in repos),
        registry=registry or make_registry("a", "b", "c"),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=snapshot,
        stop=stop or threading.Event(),
    )


def _launch_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == LOGGER_NAME]


def test_cycle_properties_and_registration() -> None:
    cycle = InteractiveLaunchCycle()
    assert cycle.name == CYCLE_NAME == "interactive_launch"
    assert LAUNCH_OUTCOMES.name == CYCLE_NAME
    assert cycle.cost == "github"
    assert cycle.interval == timedelta(minutes=3)
    assert cycle.toggle == "interactive"
    assert any(isinstance(c, InteractiveLaunchCycle) for c in CYCLES)


def test_cycle_is_triggered_with_a_grace_long_min_gap() -> None:
    cycle = InteractiveLaunchCycle()
    assert isinstance(cycle, TriggeredCycle)
    assert cycle.min_gap == timedelta(seconds=60)
    assert STATUS_ROWS_KEY == STATUS_ROWS


SIG_REPOS = (RepoName("a"), RepoName("b"))


def _row(
    repo: str,
    number: int,
    kind: Any = SessionAction.KEEP_ACTIVE,
    *,
    folder: str | None = "auto",
) -> StatusRow:
    if folder == "auto":
        folder = f"C:/w/{repo.split('/')[-1]}_{number}"
    return StatusRow(repo, number, folder, kind, "status-04", "Clean", "active", "-")


BASE_ROWS = (
    _row("owner/a", 1),
    _row("owner/b", 2, "create", folder=None),
    _row("owner/c", 3),
)


def _signature(
    rows: Sequence[StatusRow] | None = BASE_ROWS, **global_facts: Any
) -> object:
    facts: dict[Any, Any] = {}
    if rows is not None:
        facts[STATUS_ROWS_KEY] = Fact(tuple(rows), NOW)
    if "outcomes" in global_facts:
        facts[LAUNCH_OUTCOMES] = Fact(global_facts["outcomes"], NOW)
    if "capacity" in global_facts:
        facts[LAUNCH_CAPACITY] = Fact(global_facts["capacity"], NOW)
    snapshot = _snapshot(global_facts=facts)
    return InteractiveLaunchCycle().signature(
        snapshot, SIG_REPOS, make_registry("a", "b", "c")
    )


def test_signature_projects_the_rows_of_its_repos() -> None:
    assert _signature() == frozenset(
        {
            ("owner/a", 1, "C:/w/a_1", str(SessionAction.KEEP_ACTIVE)),
            ("owner/b", 2, None, "create"),
        }
    )


def test_signature_without_status_rows_is_empty() -> None:
    assert _signature(rows=None) == frozenset()


def test_signature_ignores_own_facts_and_row_texts() -> None:
    texts = tuple(
        row._replace(status="x", git="Dirty", vscode="?", action="launch")
        for row in BASE_ROWS
    )
    base = _signature()
    assert _signature(texts) == base
    assert (
        _signature(
            BASE_ROWS,
            outcomes=(LaunchOutcome("owner/a", 1, "started", "", NOW),),
            capacity=LaunchCapacity(3, 4),
        )
        == base
    )


def test_signature_matches_repos_casefolded() -> None:
    upper = (BASE_ROWS[0]._replace(repo_full_name="Owner/A"),) + BASE_ROWS[1:]
    assert ("Owner/A", 1, "C:/w/a_1", str(SessionAction.KEEP_ACTIVE)) in _as_set(
        _signature(upper)
    )


def _as_set(sig: object) -> frozenset[Any]:
    assert isinstance(sig, frozenset)
    return sig


def test_signature_changes_with_kind_and_rows() -> None:
    base = _signature()
    assert _signature((_row("owner/a", 1, SessionAction.SKIP),) + BASE_ROWS[1:]) != base
    assert _signature(BASE_ROWS[1:]) != base
    assert _signature(BASE_ROWS + (_row("owner/b", 4),)) != base


def test_signature_ignores_rows_of_other_repos() -> None:
    changed = BASE_ROWS[:2] + (_row("owner/c", 3, SessionAction.DELETE),)
    assert _signature(changed) == _signature()
    assert _signature(BASE_ROWS + (_row("owner/c", 9),)) == _signature()


def test_launch_parameters_with_every_enabled_repo_delivered() -> None:
    launch = FakeLaunch()
    _cycle(launch).run(_ctx(_snapshot()))

    (args, kwargs) = launch.calls[0]
    assert args == (["a", "b", "c"], CONFIG)
    assert kwargs["enabled_repos"] == ["a", "b"]
    assert kwargs["cleanup"] is True
    assert kwargs["repo_filter"] is None
    assert kwargs["skip_github_install"] is False
    assert kwargs["log_level"] == logging.DEBUG
    assert kwargs["max_sessions"] == 4


def test_undelivered_enabled_repo_is_left_out_of_enabled_repos() -> None:
    launch = FakeLaunch()
    _cycle(launch).run(_ctx(_snapshot(delivered=("a",), undelivered=("b",))))

    (args, kwargs) = launch.calls[0]
    assert args[0] == ["a", "b", "c"]
    assert kwargs["enabled_repos"] == ["a"]


def test_cached_issues_come_from_the_snapshot() -> None:
    launch = FakeLaunch()
    issue = make_issue(5, repo="owner/a")
    _cycle(launch).run(_ctx(_snapshot(issues={("owner/a", 5): issue})))

    assert launch.calls[0][1]["cached_issues_by_repo"] == {
        "owner/a": {5: issue},
        "owner/b": {},
    }


@pytest.mark.parametrize("missing", [True, False], ids=["not-in-repos", "unfetched"])
def test_no_delivered_repo_does_not_launch_and_carries_over(missing: bool) -> None:
    launch = FakeLaunch([_o("owner/a", 1)])
    cycle = _cycle(launch)
    first = cycle.run(_ctx(_snapshot()))

    snapshot = _snapshot(
        delivered=(),
        undelivered=() if missing else ("a", "b"),
        global_facts={LAUNCH_CAPACITY: PREV_CAPACITY},
    )
    result = cycle.run(_ctx(snapshot))

    assert len(launch.calls) == 1
    assert result.facts == first.facts
    assert result.global_facts == {LAUNCH_CAPACITY: PREV_CAPACITY}


def test_no_delivered_repo_on_first_run_gives_empty_result() -> None:
    launch = FakeLaunch()
    result = _cycle(launch).run(_ctx(_snapshot(delivered=())))

    assert not launch.calls
    assert not result.facts
    assert not result.global_facts


def test_stop_set_does_not_launch_and_carries_over(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    launch = FakeLaunch([_o("owner/a", 1)])
    cycle = _cycle(launch)
    first = cycle.run(_ctx(_snapshot()))
    caplog.clear()

    stop = threading.Event()
    stop.set()
    snapshot = _snapshot(global_facts={LAUNCH_CAPACITY: PREV_CAPACITY})
    result = cycle.run(_ctx(snapshot, stop=stop))

    assert len(launch.calls) == 1
    assert result.facts == first.facts
    assert result.global_facts == {LAUNCH_CAPACITY: PREV_CAPACITY}
    assert not _launch_lines(caplog)


def test_stop_set_on_first_run_gives_no_facts() -> None:
    launch = FakeLaunch()
    stop = threading.Event()
    stop.set()
    result = _cycle(launch).run(_ctx(_snapshot(), stop=stop))

    assert not launch.calls
    assert not result.facts
    assert not result.global_facts


def test_stop_while_sessions_lock_is_held_returns_without_waiting() -> None:
    held = threading.Event()
    release = threading.Event()

    def holder() -> None:
        with SESSIONS_LOCK:
            held.set()
            release.wait(5)

    thread = threading.Thread(target=holder, daemon=True)
    thread.start()
    assert held.wait(5)
    launch = FakeLaunch()
    stop = threading.Event()
    stop.set()
    try:
        snapshot = _snapshot(global_facts={LAUNCH_CAPACITY: PREV_CAPACITY})
        result = _cycle(launch, lock_poll=0.01).run(_ctx(snapshot, stop=stop))
        assert SESSIONS_LOCK.locked()  # still held by the test thread
    finally:
        release.set()
        thread.join(5)

    assert not launch.calls
    assert result.global_facts == {LAUNCH_CAPACITY: PREV_CAPACITY}


def test_outcomes_become_canonical_row_facts() -> None:
    launch = FakeLaunch(
        [
            _o("Owner/A", 1, "started"),
            _o("owner/a", 1, "skipped", "HOLD"),
            _o("owner/b", 2, "deleted"),
            _o("owner/a", None, "skipped", "at capacity (2/2)"),
            _o("other/x", 3, "started"),
        ]
    )
    result = _cycle(launch).run(_ctx(_snapshot()))

    assert set(result.facts) == {("owner/a", 1), ("owner/b", 2)}
    fact_a = result.facts[("owner/a", 1)]
    assert fact_a.value == (
        launch.outcomes[0],
        launch.outcomes[1],
    )
    assert fact_a.fetched_at is not None
    assert result.facts[("owner/b", 2)].value == (launch.outcomes[2],)
    assert result.log_lines == ()
    assert result.rate_limit is None


def test_outcomes_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    launch = FakeLaunch([_o("owner/a", 1), _o("other/x", 3, "deleted")])
    _cycle(launch).run(_ctx(_snapshot()))

    assert _launch_lines(caplog) == ["owner/a#1 started", "other/x#3 deleted"]


def test_launch_capacity_from_cycle_result() -> None:
    launch = FakeLaunch(current=3)
    result = _cycle(launch).run(_ctx(_snapshot()))

    fact = result.global_facts[LAUNCH_CAPACITY]
    assert fact.value == LaunchCapacity(current=3, max_sessions=4)
    assert fact.fetched_at is not None


def test_timer_runs_accumulate_outcomes_until_they_expire(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [NOW]
    monkeypatch.setattr(interactive_launch, "_now", lambda: clock[0])
    launch = FakeLaunch([_o("owner/a", 1), _o("owner/b", 2)])
    cycle = _cycle(launch)
    cycle.run(_ctx(_snapshot()))

    clock[0] = NOW + timedelta(minutes=1)
    launch.outcomes = [_o("owner/b", 2, "deleted")]
    second = cycle.run(_ctx(_snapshot()))

    assert set(second.facts) == {("owner/a", 1), ("owner/b", 2)}
    assert second.facts[("owner/a", 1)].fetched_at == NOW
    assert second.facts[("owner/b", 2)].value == (launch.outcomes[0],)
    assert second.facts[("owner/b", 2)].fetched_at == clock[0]

    clock[0] = NOW + timedelta(minutes=6)  # 2 × interval after the first run
    launch.outcomes = []
    third = cycle.run(_ctx(_snapshot()))

    assert set(third.facts) == {("owner/b", 2)}


def test_rate_limit_returns_partial_facts_and_previous_capacity(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    exc = GitHubRateLimitError("limit", reset_at=None)
    launch = FakeLaunch([_o("owner/a", 1)], raises=exc)
    snapshot = _snapshot(global_facts={LAUNCH_CAPACITY: PREV_CAPACITY})

    result = _cycle(launch).run(_ctx(snapshot))

    assert result.rate_limit is exc
    assert set(result.facts) == {("owner/a", 1)}
    assert result.global_facts == {LAUNCH_CAPACITY: PREV_CAPACITY}
    assert _launch_lines(caplog) == ["owner/a#1 started"]


def test_unchanged_capacity_skip_is_not_relogged_after_a_rate_limited_run(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    hold = _o("owner/a", 1, "skipped", "HOLD")
    launch = FakeLaunch([hold, _o("owner/a", None, "skipped", "at capacity (2/2)")])
    cycle = _cycle(launch)
    cycle.run(_ctx(_snapshot()))
    assert _launch_lines(caplog) == [
        "owner/a#1 skipped: HOLD",
        "owner/a skipped: at capacity (2/2)",
    ]

    caplog.clear()
    launch.outcomes = [hold]
    launch.raises = GitHubRateLimitError("limit", reset_at=None)
    cycle.run(_ctx(_snapshot()))

    launch.outcomes = [hold, _o("owner/a", None, "skipped", "at capacity (3/3)")]
    launch.raises = None
    cycle.run(_ctx(_snapshot()))

    assert not _launch_lines(caplog)


def test_other_errors_propagate_after_logging(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    launch = FakeLaunch([_o("owner/a", 1)], raises=OSError("disk"))

    with pytest.raises(OSError, match="disk"):
        _cycle(launch).run(_ctx(_snapshot()))

    assert _launch_lines(caplog) == ["owner/a#1 started"]
    assert not SESSIONS_LOCK.locked()
    assert not DETECTION_LOCK.locked()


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


def test_both_locks_are_held_while_launch_runs() -> None:
    launch = FakeLaunch()
    _cycle(launch).run(_ctx(_snapshot()))

    assert launch.locks_held == [(True, True)]
    assert not SESSIONS_LOCK.locked()
    assert not DETECTION_LOCK.locked()
