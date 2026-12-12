"""``interactive_launch`` cycle: G2's cleanup → restart → launch for the Launch interactive repos.

Runs on its timer and when its signature of the published snapshot changes
(``TriggeredCycle``): the ``STATUS_ROWS`` rows of its repos, projected to
``(repo, number, folder, kind)``. Runs start at least ``LAUNCH_GRACE_SECONDS``
apart.

A timer run is the full fallback: one ``run_launch_cycle`` call under
``session_change_locks``, fed from the snapshot's issues (no re-fetch), with
its housekeeping (``.to_be_deleted`` retry, orphan warnings). Issues in
back-off are neither restarted nor launched (``skip_issues``); an expired
back-off it retries is cleared on success, renewed only when the retried
operation was tried and failed, and kept otherwise.

A requested run acts per issue on the operations ``plan_ops`` derives from
``STATUS_ROWS``. One short ``session_change_locks`` block assesses every
session and stamps ``inactive_since``; then each operation takes
``SESSIONS_LOCK`` alone, re-assesses its one session with ``DETECTION_LOCK``
held only around ``build_assessments``, and acts only if the fresh decision
still calls for it; a launch recounts the occupied slots of all sessions
there instead. A failed operation backs its issue off.

``wake_at()`` is the earliest future back-off expiry or launch-grace end of
a session in grace (inactive ones, on a requested run): the engine then
starts a requested run, so a retry, or the ``inactive_since`` stamp of a
session that went inactive during grace, does not wait for the timer.

Each outcome is logged by ``LaunchLog`` and becomes a row fact; row facts
accumulate per issue across runs and expire after ``OUTCOME_TTL_FACTOR``
intervals. The session count becomes the ``LAUNCH_CAPACITY`` global fact.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.vscodeclaude.assessment import (
    append_assessment_audit,
    build_assessments,
    occupied_count,
    stamp_inactive_since,
)
from mcp_coder.workflows.vscodeclaude.cleanup import cleanup_session
from mcp_coder.workflows.vscodeclaude.config import load_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.detection import LAUNCH_GRACE_SECONDS
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    LaunchOutcome,
    SessionAction,
    StatusRow,
    VSCodeClaudeConfig,
    VSCodeClaudeSessionStore,
)

from ..detection_lock import DETECTION_LOCK
from ..interactive import (
    LOCK_POLL,
    session_change_locks,
    sessions_lock,
    snapshot_cache,
)
from ..model import Fact, HubSnapshot, IssueKey, PartKey, RepoName
from ..repos import RepoRegistry
from ..results import CycleResult
from ..staleness import STATUS_ROWS_NAME
from .base import CycleContext, Toggle, repo_full_names
from .interactive_ops import OpResult, _Batch, _grace_wakes, _launch_op, _restart
from .interactive_plan import (
    Backoff,
    Op,
    OpKind,
    find_session,
    next_backoff,
    plan_ops,
    settle_timer_backoff,
)
from .launch_log import LOGGER_NAME as LAUNCH_LOGGER_NAME
from .launch_log import LaunchLog

CYCLE_NAME = "interactive_launch"

STATUS_ROWS_KEY: PartKey[tuple[StatusRow, ...]] = PartKey(STATUS_ROWS_NAME)
"""The engine-derived ``STATUS_ROWS`` global fact (equal to ``publish.STATUS_ROWS``)."""

OUTCOME_TTL_FACTOR = 2
"""Outcome row facts expire after this many intervals (below ``STALE_FACTOR``)."""


@dataclass(frozen=True)
class LaunchCapacity:
    """Session count of the last launch cycle and the configured maximum."""

    current: int
    max_sessions: int


LAUNCH_OUTCOMES: PartKey[tuple[LaunchOutcome, ...]] = PartKey(CYCLE_NAME)
"""Row facts of the cycle's outcomes; the part name must equal the cycle name."""
LAUNCH_CAPACITY: PartKey[LaunchCapacity] = PartKey("launch_capacity")

LaunchFn = Callable[..., LaunchCycleResult]

RowFactMap = dict[IssueKey, Fact[tuple[LaunchOutcome, ...]]]

_OP_ACTIONS: dict[OpKind, frozenset[SessionAction]] = {
    "cleanup": frozenset({SessionAction.DELETE, SessionAction.REMOVE_MISSING}),
    "restart": frozenset({SessionAction.RESTART}),
}
"""Fresh decisions a session operation still acts on."""


def _now() -> datetime:
    """Return the current time (UTC); one seam for the tests' clock."""
    return datetime.now(UTC)


def _delivered(ctx: CycleContext) -> list[RepoName]:
    """Return the repos of ``ctx.repos`` that ``issue_cache`` has delivered, in order."""
    delivered: list[RepoName] = []
    for name in ctx.repos:
        state = ctx.snapshot.repos.get(name)
        if state is not None and state.last_fetched is not None:
            delivered.append(name)
    return delivered


def _row_facts(
    outcomes: Sequence[LaunchOutcome], registry: RepoRegistry, now: datetime
) -> RowFactMap:
    """Group the issue outcomes by canonical key.

    Returns:
        One ``LAUNCH_OUTCOMES`` fact per issue, read at ``now``; repo-level
        outcomes and unknown repos give no fact.
    """
    grouped: dict[IssueKey, list[LaunchOutcome]] = {}
    for outcome in outcomes:
        if outcome.issue is None:
            continue
        key = registry.canonical_key(outcome.repo, outcome.issue)
        if key is None:
            continue
        grouped.setdefault(key, []).append(outcome)
    return {key: Fact(tuple(items), now) for key, items in grouped.items()}


def _status_rows(ctx: CycleContext) -> tuple[StatusRow, ...]:
    """Return the snapshot's ``STATUS_ROWS``; empty without a value."""
    fact = ctx.snapshot.global_facts.get(STATUS_ROWS_KEY)
    return () if fact is None or fact.value is None else fact.value


def _prev_capacity(ctx: CycleContext) -> dict[PartKey[Any], Fact[Any]]:
    """Return the snapshot's ``LAUNCH_CAPACITY`` fact, if any."""
    fact = ctx.snapshot.global_facts.get(LAUNCH_CAPACITY)
    return {} if fact is None else {LAUNCH_CAPACITY: fact}


def _repo_order(ctx: CycleContext, delivered: Sequence[RepoName]) -> dict[str, int]:
    """Return casefolded full name -> config order of the delivered repos."""
    order: dict[str, int] = {}
    for name in delivered:
        ref = ctx.registry.by_name(name)
        if ref is not None:
            order[ref.full_name.casefold()] = ref.order
    return order


class InteractiveLaunchCycle:
    """Runs G2's launch cycle for the delivered Launch interactive repos."""

    name = CYCLE_NAME
    cost: Literal["github"] = "github"
    interval = timedelta(minutes=3)
    toggle: Toggle = "interactive"
    min_gap = timedelta(seconds=LAUNCH_GRACE_SECONDS)
    log_name = LAUNCH_LOGGER_NAME
    """Logger of the engine's "cycle failed" line, so it reaches ``hub-launch.log``."""

    def __init__(
        self,
        launch: LaunchFn = run_launch_cycle,
        load_config: Callable[[], VSCodeClaudeConfig] = load_vscodeclaude_config,
        load_store: Callable[[], VSCodeClaudeSessionStore] = load_sessions,
        lock_poll: float = LOCK_POLL,
    ) -> None:
        self._launch = launch
        self._load_config = load_config
        self._load_store = load_store
        self._lock_poll = lock_poll
        self._log = LaunchLog()
        self._outcome_facts: RowFactMap = {}
        """Outcome row facts accumulated per issue across runs (both paths)."""
        self._backoff: dict[IssueKey, Backoff] = {}
        """Per-issue back-off after failed operations or retries (both paths)."""
        self._grace_wakes: list[datetime] = []
        """Launch-grace ends of sessions in grace seen by the current run."""
        self._next_wake: datetime | None = None
        """Earliest future ``retry_at`` or grace end, recomputed after every run."""

    def signature(
        self,
        snapshot: HubSnapshot,
        repos: tuple[RepoName, ...],
        registry: RepoRegistry,
    ) -> object:
        """Return the ``(repo, number, folder, kind)`` of the status rows of ``repos``.

        Only the decided kind enters: no row texts, activity timestamps or
        pids, and none of this cycle's own facts.

        Returns:
            A frozenset of tuples; empty without a ``STATUS_ROWS`` value.
        """
        fact = snapshot.global_facts.get(STATUS_ROWS_KEY)
        if fact is None or fact.value is None:
            return frozenset()
        wanted = repo_full_names(repos, registry)
        return frozenset(
            (row.repo_full_name, row.number, row.folder, str(row.kind))
            for row in fact.value
            if row.repo_full_name.casefold() in wanted
        )

    def wake_at(self) -> datetime | None:
        """Return the earliest future back-off ``retry_at`` or grace end of the last run.

        The engine starts a requested run once it is reached, so an expired
        back-off is retried, and a session that went inactive during launch
        grace is stamped, without waiting for the timer.
        """
        return self._next_wake

    def run(self, ctx: CycleContext) -> CycleResult:
        """Run once: a requested run reconciles per issue, a timer run is the full cycle.

        Returns:
            The accumulated ``LAUNCH_OUTCOMES`` row facts and the
            ``LAUNCH_CAPACITY`` global fact; a stopped or undelivered run
            keeps the facts.
        """
        self._grace_wakes = []
        try:
            if ctx.requested:
                return self._reconcile(ctx)
            return self._run_full(ctx)
        finally:
            now = _now()
            wakes = [b.retry_at for b in self._backoff.values()] + self._grace_wakes
            self._next_wake = min((at for at in wakes if at > now), default=None)

    def _run_full(self, ctx: CycleContext) -> CycleResult:
        """Run G2's launch cycle once (the timer fallback, with its housekeeping).

        Issues whose back-off has not expired are neither restarted nor
        launched; the expired ones this run retries settle their back-off
        from its outcomes.

        Returns:
            Row facts and the ``LAUNCH_CAPACITY`` global fact; on a rate limit
            the row facts so far, the previous capacity fact and the rate limit.
        """  # noqa: DOC502 - other errors propagate from G2 (engine keeps facts)
        delivered = _delivered(ctx)
        if not delivered:
            return self._carry_over(ctx)
        start = _now()
        skip = frozenset(
            (repo.casefold(), number)
            for (repo, number), held in self._backoff.items()
            if held.retry_at > start
        )
        retried = {
            op.key: op
            for op in plan_ops(
                _status_rows(ctx),
                ctx.snapshot.issues,
                _repo_order(ctx, delivered),
                ctx.registry.canonical_key,
                {},
                start,
            )
            if op.key in self._backoff and self._backoff[op.key].retry_at <= start
        }
        outcomes: list[LaunchOutcome] = []
        restart_skips: dict[str, str] = {}
        completed = False
        with session_change_locks(ctx.stop, self._lock_poll) as held:
            if not held or ctx.stop.is_set():
                return self._carry_over(ctx)
            config = self._load_config()
            store = self._load_store()["sessions"]
            # No assessments here: every session in grace wakes the cycle.
            self._grace_wakes = _grace_wakes(store, start)
            cache = snapshot_cache(ctx.snapshot, ctx.registry, store)
            try:
                result = self._launch(
                    [ref.name for ref in ctx.registry.refs],
                    config,
                    max_sessions=config["max_sessions"],
                    cleanup=True,
                    repo_filter=None,
                    skip_github_install=False,
                    cached_issues_by_repo=cache,
                    enabled_repos=delivered,
                    log_level=logging.DEBUG,
                    outcomes=outcomes,
                    skip_issues=skip,
                    restart_skip_reasons=restart_skips,
                )
                completed = True
            except GitHubRateLimitError as exc:
                return CycleResult(
                    facts=self._merge_outcomes(outcomes, ctx.registry, _now()),
                    global_facts=_prev_capacity(ctx),
                    rate_limit=exc,
                )
            finally:
                self._log.emit(outcomes, partial=not completed)
        settle_timer_backoff(
            self._backoff, retried, outcomes, restart_skips, store, ctx.registry, start
        )
        now = _now()
        return CycleResult(
            facts=self._merge_outcomes(outcomes, ctx.registry, now),
            global_facts={
                LAUNCH_CAPACITY: Fact(
                    LaunchCapacity(result.current_count, result.max_sessions), now
                )
            },
        )

    def _reconcile(self, ctx: CycleContext) -> CycleResult:
        """Run the planned per-issue operations of a requested run.

        Returns:
            Row facts and ``LAUNCH_CAPACITY`` (occupied sessions after the
            run); on a rate limit also the rate limit, with the facts so far.
        """
        delivered = _delivered(ctx)
        if not delivered:
            return self._carry_over(ctx)
        ops = plan_ops(
            _status_rows(ctx),
            ctx.snapshot.issues,
            _repo_order(ctx, delivered),
            ctx.registry.canonical_key,
            self._backoff,
            _now(),
        )
        with session_change_locks(ctx.stop, self._lock_poll) as held:
            if not held or ctx.stop.is_set():
                return self._carry_over(ctx)
            config = self._load_config()
            store = self._load_store()["sessions"]
            cache = snapshot_cache(ctx.snapshot, ctx.registry, store)
            try:
                assessments = build_assessments(
                    store, cache, fetch_missing=False, decision_log_level=logging.DEBUG
                )
            except GitHubRateLimitError as exc:
                return CycleResult(
                    facts=self._live_facts(_now()),
                    global_facts=_prev_capacity(ctx),
                    rate_limit=exc,
                )
            stamped = stamp_inactive_since(assessments)
        self._grace_wakes = _grace_wakes(store, _now(), assessments)
        batch = _Batch(occupied_count(assessments))
        outcomes: list[LaunchOutcome] = []
        rate_limit: GitHubRateLimitError | None = None
        try:
            self._run_ops(ops, ctx, config, cache, batch, outcomes)
        except GitHubRateLimitError as exc:
            rate_limit = exc
        finally:
            # A requested run covers only its planned issues: skips of other
            # issues stay in the log's memory.
            self._log.emit(outcomes, partial=True)
            if stamped or batch.acted:
                append_assessment_audit(assessments, store)
        now = _now()
        return CycleResult(
            facts=self._merge_outcomes(outcomes, ctx.registry, now),
            global_facts={
                LAUNCH_CAPACITY: Fact(
                    LaunchCapacity(batch.occupied, config["max_sessions"]), now
                )
            },
            rate_limit=rate_limit,
        )

    def _run_ops(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        ops: Sequence[Op],
        ctx: CycleContext,
        config: VSCodeClaudeConfig,
        cache: dict[str, dict[int, IssueData]],
        batch: _Batch,
        outcomes: list[LaunchOutcome],
    ) -> None:
        """Run ``ops`` in order, updating back-off and ``batch``; stop on ``ctx.stop``.

        The first ``capacity`` result ends the batch (launches come last).
        A rate limit propagates and ends the batch.
        """
        for op in ops:
            if ctx.stop.is_set():
                return
            result = self._run_op(op, ctx, config, cache, batch, outcomes)
            if result == "capacity":
                return
            if result == "done":
                self._backoff.pop(op.key, None)
                batch.acted = True
                if op.kind != "cleanup":
                    batch.occupied += 1
            elif result == "failed":
                self._backoff[op.key] = next_backoff(self._backoff.get(op.key), _now())

    def _run_op(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        op: Op,
        ctx: CycleContext,
        config: VSCodeClaudeConfig,
        cache: dict[str, dict[int, IssueData]],
        batch: _Batch,
        outcomes: list[LaunchOutcome],
    ) -> OpResult:
        """Run one operation under ``SESSIONS_LOCK``, re-checked against the store.

        A session operation re-assesses its session (``DETECTION_LOCK`` held
        only for that) and acts only outside launch grace and while the fresh
        decision still calls for it. A launch needs no session of its issue
        in the store and a free slot, recounted from the store.

        Returns:
            How the operation ended (see ``OpResult``).
        """
        with sessions_lock(ctx.stop, self._lock_poll) as held:
            if not held:
                return "skipped"
            store = self._load_store()["sessions"]
            if op.kind == "launch":
                return _launch_op(op, ctx, config, cache, store, batch, outcomes)
            session = find_session(store, op.folder)
            if session is None:
                return "skipped"
            with DETECTION_LOCK:
                assessment = build_assessments(
                    [session],
                    cache,
                    fetch_missing=False,
                    decision_log_level=logging.DEBUG,
                ).get(session["folder"])
            if (
                assessment is None
                or assessment.signals.within_grace
                or assessment.decision.action not in _OP_ACTIONS[op.kind]
            ):
                return "skipped"
            if op.kind == "restart":
                return _restart(session, assessment, cache, outcomes)
            kind = cleanup_session(
                session,
                assessment,
                config["workspace_base"],
                log_level=logging.DEBUG,
                outcomes=outcomes,
            )
            if kind == "deleted":
                return "done"
            return "failed" if kind == "skipped" else "skipped"

    def _live_facts(self, now: datetime) -> RowFactMap:
        """Drop the outcome facts older than ``OUTCOME_TTL_FACTOR`` intervals.

        Returns:
            A copy of the remaining accumulated facts.
        """
        ttl = self.interval * OUTCOME_TTL_FACTOR
        self._outcome_facts = {
            key: fact
            for key, fact in self._outcome_facts.items()
            if fact.fetched_at is not None and now - fact.fetched_at < ttl
        }
        return dict(self._outcome_facts)

    def _merge_outcomes(
        self,
        outcomes: Sequence[LaunchOutcome],
        registry: RepoRegistry,
        now: datetime,
    ) -> RowFactMap:
        """Merge a run's outcomes into the accumulated facts.

        Returns:
            The accumulated facts: expired ones dropped, each issue with new
            outcomes replaced by a fact of them stamped ``now``.
        """
        self._live_facts(now)
        self._outcome_facts.update(_row_facts(outcomes, registry, now))
        return dict(self._outcome_facts)

    def _carry_over(self, ctx: CycleContext) -> CycleResult:
        """Return the result of a stopped run: the live row and previous capacity facts."""
        return CycleResult(
            facts=self._live_facts(_now()), global_facts=_prev_capacity(ctx)
        )
