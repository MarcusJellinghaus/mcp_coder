"""``interactive_launch`` cycle: G2's cleanup → restart → launch for the Launch interactive repos.

Runs on its timer and when its signature of the published snapshot changes
(``TriggeredCycle``): the ``STATUS_ROWS`` rows of its repos, projected to
``(repo, number, folder, kind)``. Runs start at least ``LAUNCH_GRACE_SECONDS``
apart.

One ``run_launch_cycle`` call per run, under ``session_change_locks``, fed from
the snapshot's issues (no re-fetch). Each outcome is logged by ``LaunchLog``
and becomes a row fact; the session count becomes the ``LAUNCH_CAPACITY``
global fact.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.config import load_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.detection import LAUNCH_GRACE_SECONDS
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    LaunchOutcome,
    StatusRow,
    VSCodeClaudeConfig,
    VSCodeClaudeSessionStore,
)

from ..interactive import LOCK_POLL, session_change_locks, snapshot_cache
from ..model import Fact, HubSnapshot, IssueKey, PartKey, RepoName
from ..repos import RepoRegistry
from ..results import CycleResult
from ..staleness import STATUS_ROWS_NAME
from .base import CycleContext, Toggle, repo_full_names
from .launch_log import LaunchLog

CYCLE_NAME = "interactive_launch"

STATUS_ROWS_KEY: PartKey[tuple[StatusRow, ...]] = PartKey(STATUS_ROWS_NAME)
"""The engine-derived ``STATUS_ROWS`` global fact (equal to ``publish.STATUS_ROWS``)."""


@dataclass(frozen=True)
class LaunchCapacity:
    """Session count of the last launch cycle and the configured maximum."""

    current: int
    max_sessions: int


LAUNCH_OUTCOMES: PartKey[tuple[LaunchOutcome, ...]] = PartKey(CYCLE_NAME)
"""Row facts of the last run; the part name must equal the cycle name."""
LAUNCH_CAPACITY: PartKey[LaunchCapacity] = PartKey("launch_capacity")

LaunchFn = Callable[..., LaunchCycleResult]

RowFactMap = dict[IssueKey, Fact[tuple[LaunchOutcome, ...]]]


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


def _prev_capacity(ctx: CycleContext) -> dict[PartKey[Any], Fact[Any]]:
    """Return the snapshot's ``LAUNCH_CAPACITY`` fact, if any."""
    fact = ctx.snapshot.global_facts.get(LAUNCH_CAPACITY)
    return {} if fact is None else {LAUNCH_CAPACITY: fact}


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
        self._last_facts: RowFactMap = {}
        """Row facts of the last result this instance returned (for a stopped run)."""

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

    def run(self, ctx: CycleContext) -> CycleResult:
        """Run G2's launch cycle once; a stopped or undelivered run keeps the facts.

        Returns:
            ``LAUNCH_OUTCOMES`` row facts and the ``LAUNCH_CAPACITY`` global
            fact; on a rate limit the partial row facts, the previous capacity
            fact and the rate limit.
        """  # noqa: DOC502 - other errors propagate from G2 (engine keeps facts)
        delivered = _delivered(ctx)
        if not delivered:
            return self._carry_over(ctx)
        outcomes: list[LaunchOutcome] = []
        completed = False
        with session_change_locks(ctx.stop, self._lock_poll) as held:
            if not held or ctx.stop.is_set():
                return self._carry_over(ctx)
            config = self._load_config()
            cache = snapshot_cache(
                ctx.snapshot, ctx.registry, self._load_store()["sessions"]
            )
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
                )
                completed = True
            except GitHubRateLimitError as exc:
                self._last_facts = _row_facts(outcomes, ctx.registry, datetime.now(UTC))
                return CycleResult(
                    facts=self._last_facts,
                    global_facts=_prev_capacity(ctx),
                    rate_limit=exc,
                )
            finally:
                self._log.emit(outcomes, partial=not completed)
        now = datetime.now(UTC)
        self._last_facts = _row_facts(outcomes, ctx.registry, now)
        return CycleResult(
            facts=self._last_facts,
            global_facts={
                LAUNCH_CAPACITY: Fact(
                    LaunchCapacity(result.current_count, result.max_sessions), now
                )
            },
        )

    def _carry_over(self, ctx: CycleContext) -> CycleResult:
        """Return the result of a stopped run: the previous row and capacity facts."""
        return CycleResult(facts=self._last_facts, global_facts=_prev_capacity(ctx))
