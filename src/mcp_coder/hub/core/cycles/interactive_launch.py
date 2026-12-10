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

``wake_at()`` is the earliest future back-off expiry: the engine then starts
a requested run, so a retry does not wait for the timer.

Each outcome is logged by ``LaunchLog`` and becomes a row fact; row facts
accumulate per issue across runs and expire after ``OUTCOME_TTL_FACTOR``
intervals. The session count becomes the ``LAUNCH_CAPACITY`` global fact.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.vscodeclaude.assessment import (
    append_assessment_audit,
    build_assessments,
    occupied_count,
    stamp_inactive_since,
)
from mcp_coder.workflows.vscodeclaude.cleanup import (
    DELETE_FAILED_REASON,
    cleanup_session,
)
from mcp_coder.workflows.vscodeclaude.config import load_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.detection import LAUNCH_GRACE_SECONDS
from mcp_coder.workflows.vscodeclaude.eligible_launch import process_eligible_issues
from mcp_coder.workflows.vscodeclaude.session_restart import restart_closed_sessions
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions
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

from ..detection_lock import DETECTION_LOCK
from ..interactive import (
    LOCK_POLL,
    session_change_locks,
    sessions_lock,
    snapshot_cache,
)
from ..model import Fact, HubSnapshot, IssueKey, PartKey, RepoName
from ..repos import RepoRef, RepoRegistry
from ..results import CycleResult
from ..staleness import STATUS_ROWS_NAME
from .base import CycleContext, Toggle, repo_full_names
from .interactive_plan import Backoff, Op, OpKind, next_backoff, plan_ops
from .launch_log import LaunchLog

CYCLE_NAME = "interactive_launch"

STATUS_ROWS_KEY: PartKey[tuple[StatusRow, ...]] = PartKey(STATUS_ROWS_NAME)
"""The engine-derived ``STATUS_ROWS`` global fact (equal to ``publish.STATUS_ROWS``)."""

OUTCOME_TTL_FACTOR = 2
"""Outcome row facts expire after this many intervals (below ``STALE_FACTOR``)."""

NOT_STARTED_REASON = "session not started — see hub.log"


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

OpResult = Literal["done", "failed", "skipped", "capacity"]
"""How one operation of a requested run ended.

``done``: it acted; ``failed``: it tried and did not act (backs the issue
off); ``skipped``: nothing to do any more; ``capacity``: no free slot.
"""

_OP_ACTIONS: dict[OpKind, frozenset[SessionAction]] = {
    "cleanup": frozenset({SessionAction.DELETE, SessionAction.REMOVE_MISSING}),
    "restart": frozenset({SessionAction.RESTART}),
}
"""Fresh decisions a session operation still acts on."""

_SUCCESS_KINDS = frozenset({"started", "restarted", "deleted", "removed_missing"})
"""Outcome kinds that clear an issue's back-off after a timer-run retry."""

_CAPACITY_REASON = "at capacity"
"""Prefix of the reason of a repo-level capacity ``skipped`` outcome."""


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


def _find_session(
    store: Sequence[VSCodeClaudeSession], folder: str | None
) -> VSCodeClaudeSession | None:
    """Return the stored session of ``folder`` (paths compared as given or normalised)."""
    if folder is None:
        return None
    wanted = str(Path(folder))
    for session in store:
        if session["folder"] == folder or str(Path(session["folder"])) == wanted:
            return session
    return None


def _timer_op_failed(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    op: Op,
    outcomes: Sequence[LaunchOutcome],
    restart_skips: Mapping[str, str],
    store: Sequence[VSCodeClaudeSession],
    at_capacity: frozenset[str],
    registry: RepoRegistry,
) -> bool:
    """Tell whether a timer run tried ``op`` and it failed.

    A restart failed when ``restart_closed_sessions`` tried and skipped its
    folder; a cleanup when its delete failed; a launch when it did not start
    although the issue had no session and its repo a free slot (as a
    requested run's ``_start``). A decision the run held (SKIP, HOLD, grace)
    is no failure.

    Args:
        op: The retried operation (planned from the snapshot).
        outcomes: The run's outcomes; a success was already handled.
        restart_skips: ``folder -> reason`` of the run's restart skips.
        store: The sessions before the run.
        at_capacity: Casefolded full names of the repos at capacity.
        registry: Maps an outcome to its canonical key.

    Returns:
        True when the operation was tried and failed.
    """
    if op.kind == "restart":
        wanted = str(Path(op.folder or ""))
        return op.folder is not None and any(
            str(Path(folder)) == wanted for folder in restart_skips
        )
    if op.kind == "cleanup":
        return any(
            o.issue is not None
            and o.kind == "skipped"
            and o.reason == DELETE_FAILED_REASON
            and registry.canonical_key(o.repo, o.issue) == op.key
            for o in outcomes
        )
    return op.key[0].casefold() not in at_capacity and not _has_session(store, op.key)


def _has_session(store: Sequence[VSCodeClaudeSession], key: IssueKey) -> bool:
    """Tell whether the store has any session of ``key``.

    Returns:
        True when a session has the key's number and its repo, compared
        casefolded.
    """
    repo = key[0].casefold()
    return any(
        s["repo"].casefold() == repo and s["issue_number"] == key[1] for s in store
    )


def _restart(
    session: VSCodeClaudeSession,
    assessment: SessionAssessment,
    cache: dict[str, dict[int, IssueData]],
    outcomes: list[LaunchOutcome],
) -> OpResult:
    """Restart one session; a session not restarted records its skip reason.

    Returns:
        ``"done"`` when it restarted, else ``"failed"``.
    """
    restarted: list[VSCodeClaudeSession] = []
    reasons: dict[str, str] = {}
    restart_closed_sessions(
        {session["folder"]: assessment},
        dict(cache),  # restart replaces top-level entries
        restarted=restarted,
        outcomes=outcomes,
        skip_reasons=reasons,
    )
    if restarted:
        return "done"
    record_outcome(
        outcomes,
        session["repo"],
        session["issue_number"],
        "skipped",
        reasons.get(session["folder"], "not restarted"),
    )
    return "failed"


def _start(
    ref: RepoRef,
    issue: IssueData,
    config: VSCodeClaudeConfig,
    occupied: int,
    outcomes: list[LaunchOutcome],
) -> OpResult:
    """Start one issue's session through G2's per-issue launch path.

    Returns:
        ``"done"`` when a session started, else ``"failed"`` (with a
        ``skipped`` outcome).
    """
    started: list[LaunchOutcome] = []
    try:
        process_eligible_issues(
            repo_name=ref.name,
            repo_config={"repo_url": ref.repo_url},
            vscodeclaude_config=config,
            max_sessions=config["max_sessions"],
            current_count=occupied,
            all_cached_issues=[issue],
            skip_github_install=False,
            log_level=logging.DEBUG,
            outcomes=started,
        )
    finally:
        outcomes.extend(started)
    if any(outcome.kind == "started" for outcome in started):
        return "done"
    record_outcome(
        outcomes, ref.full_name, issue["number"], "skipped", NOT_STARTED_REASON
    )
    return "failed"


@dataclass
class _Batch:
    """Running state of a requested run's operations."""

    occupied: int
    acted: bool = False


class InteractiveLaunchCycle:
    """Runs G2's launch cycle for the delivered Launch interactive repos."""

    name = CYCLE_NAME
    cost: Literal["github"] = "github"
    interval = timedelta(minutes=3)
    toggle: Toggle = "interactive"
    min_gap = timedelta(seconds=LAUNCH_GRACE_SECONDS)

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
        self._next_wake: datetime | None = None
        """Earliest future ``retry_at``, recomputed at the end of every run."""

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
        """Return the earliest future back-off ``retry_at`` of the last run.

        The engine starts a requested run once it is reached, so an expired
        back-off is retried without waiting for the timer.
        """
        return self._next_wake

    def run(self, ctx: CycleContext) -> CycleResult:
        """Run once: a requested run reconciles per issue, a timer run is the full cycle.

        Returns:
            The accumulated ``LAUNCH_OUTCOMES`` row facts and the
            ``LAUNCH_CAPACITY`` global fact; a stopped or undelivered run
            keeps the facts.
        """
        try:
            if ctx.requested:
                return self._reconcile(ctx)
            return self._run_full(ctx)
        finally:
            now = _now()
            self._next_wake = min(
                (b.retry_at for b in self._backoff.values() if b.retry_at > now),
                default=None,
            )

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
        self._settle_timer_backoff(
            retried, outcomes, restart_skips, store, ctx.registry, start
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

    def _settle_timer_backoff(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        retried: Mapping[IssueKey, Op],
        outcomes: Sequence[LaunchOutcome],
        restart_skips: Mapping[str, str],
        store: Sequence[VSCodeClaudeSession],
        registry: RepoRegistry,
        now: datetime,
    ) -> None:
        """Update the back-off of the keys expired at ``now`` from a timer run.

        A retried key with a success outcome is cleared; one whose operation
        the run tried and that failed (``_timer_op_failed``) is renewed; any
        other retried key keeps its entry, as a requested run's ``skipped``
        operation does. An expired key the run did not retry (no longer
        planned) is dropped, so it stops waking the cycle.
        """
        succeeded = {
            registry.canonical_key(o.repo, o.issue)
            for o in outcomes
            if o.issue is not None and o.kind in _SUCCESS_KINDS
        }
        at_capacity = frozenset(
            o.repo.casefold()
            for o in outcomes
            if o.issue is None
            and o.kind == "skipped"
            and o.reason.startswith(_CAPACITY_REASON)
        )
        expired = [key for key, b in self._backoff.items() if b.retry_at <= now]
        for key in expired:
            op = retried.get(key)
            if op is None or key in succeeded:
                del self._backoff[key]
            elif _timer_op_failed(
                op, outcomes, restart_skips, store, at_capacity, registry
            ):
                self._backoff[key] = next_backoff(self._backoff[key], now)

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
                return self._launch_op(op, ctx, config, cache, store, batch, outcomes)
            session = _find_session(store, op.folder)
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

    def _launch_op(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        op: Op,
        ctx: CycleContext,
        config: VSCodeClaudeConfig,
        cache: dict[str, dict[int, IssueData]],
        store: list[VSCodeClaudeSession],
        batch: _Batch,
        outcomes: list[LaunchOutcome],
    ) -> OpResult:
        """Launch the op's issue unless it has a session or no slot is free.

        The caller holds ``SESSIONS_LOCK``. The occupied slots are recounted
        over a fresh assessment of every stored session (``DETECTION_LOCK``
        held only for that), so a session started since the batch began, by
        an Open-session action or the CLI, takes a slot; ``batch.occupied``
        never drops below the batch's own count.

        Returns:
            ``"capacity"`` at capacity (with one repo-level ``skipped``
            outcome), ``"skipped"`` with a session or without the issue,
            else the start's result.
        """
        if _has_session(store, op.key):
            return "skipped"
        with DETECTION_LOCK:
            fresh = build_assessments(
                store, cache, fetch_missing=False, decision_log_level=logging.DEBUG
            )
        batch.occupied = max(batch.occupied, occupied_count(fresh))
        occupied = batch.occupied
        max_sessions = config["max_sessions"]
        if occupied >= max_sessions:
            record_outcome(
                outcomes,
                op.key[0],
                None,
                "skipped",
                f"at capacity ({occupied}/{max_sessions})",
            )
            return "capacity"
        ref = ctx.registry.by_full_name(op.key[0])
        issue = ctx.snapshot.issues.get(op.key)
        if ref is None or issue is None:
            return "skipped"
        return _start(ref, issue, config, occupied, outcomes)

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
