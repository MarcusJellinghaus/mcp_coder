"""``build_refresh`` source: re-reads an issue when its build starts or finishes.

Follows ``jenkins`` (``after=``) and reads its ``STARTED_BUILDS`` and
``FINISHED_BUILDS``. Each finished build of a covered issue (``keys()`` when
given, else the active keys), and each started build of a covered issue whose
step's busy label the cached issue lacks, triggers one
``refresh_issue_in_cache`` per issue, which also writes the shared issue cache.
A started build is re-read on later ``jenkins`` polls, at most
``START_RETRIES`` times, while the issue still holds the step's dispatch label
or no status label. Started builds are skipped while the Launch bot cycle runs:
it patches its own dispatch into the cache.

A build counts as refreshed only when ``poll`` returns: a rate limit
propagates (the engine pauses) and the next run refreshes the same builds
again. Any other error skips that issue and backs its builds off: the retry
waits ``RETRY_BASE``, doubling per consecutive failure up to ``RETRY_MAX``,
because the source follows every ``jenkins`` poll. Only a build's first failure
logs a warning.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal

from mcp_coder.config.workflow_mapping import BUSY_OF_STEP, DISPATCH_OF_STEP
from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    IssueData,
    IssueManager,
    RepoIdentifier,
    refresh_issue_in_cache,
)

from ..memory import BuildKey, RowMemory
from ..model import Fact, IssueKey
from ..rate_budget import utc_now
from ..repos import RepoRef
from ..results import MemoryUpdate, SourceResult
from ..settings import Settings
from .base import PollContext
from .jenkins import FINISHED_BUILDS, STARTED_BUILDS, FinishedBuild, StartKey
from .jenkins import SOURCE_NAME as JENKINS_SOURCE

logger = logging.getLogger(__name__)

SOURCE_NAME = "build_refresh"
RETRY_BASE = timedelta(seconds=30)
"""Wait before the first retry of a failed refresh; doubles per failure."""
RETRY_MAX = timedelta(minutes=30)
"""Longest wait between retries of a failed refresh."""
LAUNCH_BOT_CYCLE = "launch_bot"
"""Name of the Launch bot cycle; must equal ``cycles.launch_bot.CYCLE_NAME``
(source of truth, checked by a test)."""
START_RETRIES = 3
"""Re-reads after the first read of a started build while its busy label is absent."""

Refresh = Callable[[RepoIdentifier, IssueManager, int], IssueData | None]


def _manager(repo_url: str) -> IssueManager:
    """Return an issue manager for ``repo_url``."""
    return IssueManager(repo_url=repo_url)


def _refreshed_at(now: datetime) -> MemoryUpdate:
    """Return the memory update setting ``refreshed_at`` to ``now``."""

    def update(memory: RowMemory) -> RowMemory:
        return dataclasses.replace(memory, refreshed_at=now)

    return update


def _labels(issue: IssueData | None) -> list[str]:
    """Return the labels of ``issue``; none for a missing issue."""
    if issue is None:
        return []
    return list(issue.get("labels") or [])


def _start_settled(step: str, data: IssueData | None, reads: int) -> bool:
    """Return whether a started build needs no further read.

    Settled when the issue is gone, holds the busy label, holds another status
    label than the step's dispatch label, or ``reads`` exceeds ``START_RETRIES``.
    """
    labels = _labels(data)
    if data is None or BUSY_OF_STEP[step] in labels:
        return True
    statuses = [label for label in labels if label.startswith("status-")]
    if any(status != DISPATCH_OF_STEP[step] for status in statuses):
        return True
    return reads > START_RETRIES


def _finished_entries(ctx: PollContext) -> tuple[FinishedBuild, ...]:
    """Return the builds ``FINISHED_BUILDS`` lists; none when unpublished."""
    fact = ctx.snapshot.global_facts.get(FINISHED_BUILDS)
    return fact.value if fact is not None and fact.value is not None else ()


def _started_pairs(ctx: PollContext) -> tuple[frozenset[StartKey], datetime | None]:
    """Return the pairs ``STARTED_BUILDS`` lists and the fact's time."""
    fact = ctx.snapshot.global_facts.get(STARTED_BUILDS)
    if fact is None:
        return frozenset(), None
    return fact.value or frozenset(), fact.fetched_at


@dataclasses.dataclass
class _Run:
    """What one ``poll`` read; applied to the source state only on return."""

    marked: set[BuildKey] = dataclasses.field(default_factory=set)
    start_done: set[StartKey] = dataclasses.field(default_factory=set)
    start_reads: dict[StartKey, tuple[int, datetime | None]] = dataclasses.field(
        default_factory=dict
    )
    issues: dict[IssueKey, Fact[IssueData]] = dataclasses.field(default_factory=dict)
    removed: set[IssueKey] = dataclasses.field(default_factory=set)
    memory: dict[IssueKey, MemoryUpdate] = dataclasses.field(default_factory=dict)


class BuildRefreshSource:  # pylint: disable=too-many-instance-attributes
    """Re-reads the issue of each newly started or finished build from GitHub.

    Covers the issues ``keys()`` returns when given, else the active keys;
    ``keys`` is called on every poll, so the covered set may change between polls.
    """

    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    interval = timedelta(seconds=60)
    after: tuple[str, ...] = (JENKINS_SOURCE,)

    def __init__(
        self,
        *,
        refresh: Refresh = refresh_issue_in_cache,
        manager_factory: Callable[[str], IssueManager] = _manager,
        clock: Callable[[], datetime] = utc_now,
        keys: Callable[[], frozenset[IssueKey]] | None = None,
    ) -> None:
        self._refresh = refresh
        self._keys = keys
        self._manager_factory = manager_factory
        self._clock = clock
        # A source never runs concurrently with itself, so no lock.
        self._managers: dict[str, IssueManager] = {}
        self._done: set[BuildKey] = set()
        """Builds already refreshed; trimmed to those ``FINISHED_BUILDS`` lists."""
        self._failures: dict[BuildKey | StartKey, tuple[int, datetime]] = {}
        """Failed builds: consecutive failures and the earliest next retry."""
        self._start_done: set[StartKey] = set()
        """Started builds needing no further read; trimmed to ``STARTED_BUILDS``."""
        self._start_reads: dict[StartKey, tuple[int, datetime | None]] = {}
        """Reads done per started build and the ``STARTED_BUILDS`` time of the last read."""

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; without started or finished builds the poll does nothing."""
        del settings
        return True

    def _manager_for(self, ref: RepoRef) -> IssueManager:
        """Return the cached issue manager of ``ref``."""
        manager = self._managers.get(ref.full_name)
        if manager is None:
            manager = self._manager_factory(ref.repo_url)
            self._managers[ref.full_name] = manager
        return manager

    def _due(self, build_key: BuildKey | StartKey, now: datetime) -> bool:
        """Return whether ``build_key`` may be refreshed at ``now``."""
        failure = self._failures.get(build_key)
        return failure is None or now >= failure[1]

    def _record_failure(self, build_key: BuildKey | StartKey, now: datetime) -> None:
        """Count one more failure of ``build_key`` and push its next retry out."""
        count = self._failures.get(build_key, (0, now))[0] + 1
        wait = min(RETRY_BASE * 2 ** (count - 1), RETRY_MAX)
        self._failures[build_key] = (count, now + wait)

    def _finished_todo(
        self, ctx: PollContext, keys: frozenset[IssueKey], now: datetime
    ) -> dict[IssueKey, list[BuildKey]]:
        """Return per covered key in ``keys`` its finished builds not refreshed yet.

        Keys whose builds all wait in back-off are left out. Trims ``_done``
        to the listed builds.
        """
        entries = _finished_entries(ctx)
        self._done &= {(e.build.job_path, e.build.number) for e in entries}
        todo: dict[IssueKey, list[BuildKey]] = {}
        for entry in entries:
            build_key = (entry.build.job_path, entry.build.number)
            if build_key not in self._done and entry.key in keys:
                todo.setdefault(entry.key, []).append(build_key)
        return {
            key: build_keys
            for key, build_keys in todo.items()
            if any(self._due(b, now) for b in build_keys)
        }

    def _started_todo(
        self, ctx: PollContext, keys: frozenset[IssueKey], now: datetime
    ) -> tuple[dict[IssueKey, list[StartKey]], datetime | None]:
        """Return per covered key in ``keys`` its started builds due for a read.

        Also returns the time of the ``STARTED_BUILDS`` fact. A pair whose busy
        label the cached issue already holds is settled without a read. A pair
        read before waits for a newer ``STARTED_BUILDS``. Trims the
        started-build state to the listed pairs.
        """
        listed, at = _started_pairs(ctx)
        self._start_done &= listed
        self._start_reads = {k: v for k, v in self._start_reads.items() if k in listed}
        cycle = ctx.snapshot.cycles.get(LAUNCH_BOT_CYCLE)
        if cycle is not None and cycle.running:
            return {}, at
        todo: dict[IssueKey, list[StartKey]] = {}
        for pair in listed:
            key, step = pair
            if pair in self._start_done or key not in keys or step not in BUSY_OF_STEP:
                continue
            if BUSY_OF_STEP[step] in _labels(ctx.snapshot.issues.get(key)):
                self._start_done.add(pair)
                continue
            last = self._start_reads.get(pair, (0, None))[1]
            waiting_for_poll = last is not None and (at is None or at <= last)
            if waiting_for_poll or not self._due(pair, now):
                continue
            todo.setdefault(key, []).append(pair)
        return todo, at

    def _settle_starts(
        self,
        run: _Run,
        pairs: list[StartKey],
        data: IssueData | None,
        at: datetime | None,
    ) -> None:
        """Record a successful read of ``pairs``: settled or one more read."""
        for pair in pairs:
            self._failures.pop(pair, None)
            reads = self._start_reads.get(pair, (0, None))[0] + 1
            if _start_settled(pair[1], data, reads):
                run.start_done.add(pair)
            else:
                run.start_reads[pair] = (reads, at)

    def _fail(
        self,
        key: IssueKey,
        triggers: list[BuildKey | StartKey],
        exc: Exception,
        now: datetime,
    ) -> None:
        """Log a failed read of ``key`` and back its triggers off."""
        first = any(t not in self._failures for t in triggers)
        logger.log(
            logging.WARNING if first else logging.DEBUG,
            "Quick refresh of %s#%d failed: %s",
            key[0],
            key[1],
            exc,
        )
        for trigger in triggers:
            self._record_failure(trigger, now)

    def poll(self, ctx: PollContext) -> SourceResult:
        """Refresh each covered issue with a started or finished build to read.

        Covered: the keys ``keys()`` returns when given, else the active keys.

        Returns:
            The refreshed issues, read now; ``removed_issues`` for issues
            that are gone; per refreshed key a memory update setting
            ``refreshed_at``.

        Raises:
            GitHubRateLimitError: A refresh hit a rate limit; no started or
                finished build of this run is marked read.
        """
        now = self._clock()
        listed: set[BuildKey | StartKey] = {
            (e.build.job_path, e.build.number) for e in _finished_entries(ctx)
        }
        listed |= _started_pairs(ctx)[0]
        self._failures = {k: v for k, v in self._failures.items() if k in listed}
        keys = self._keys() if self._keys is not None else ctx.active_keys
        finished = self._finished_todo(ctx, keys, now)
        started, at = self._started_todo(ctx, keys, now)
        if not finished and not started:
            return SourceResult()

        run = _Run()
        for key in dict.fromkeys([*finished, *started]):
            ref = ctx.repos.by_full_name(key[0])
            if ref is None:
                continue
            build_keys = finished.get(key, [])
            pairs = started.get(key, [])
            try:
                data = self._refresh(
                    RepoIdentifier.from_full_name(ref.full_name),
                    self._manager_for(ref),
                    key[1],
                )
            except GitHubRateLimitError:
                raise
            except Exception as exc:  # pylint: disable=broad-exception-caught
                self._fail(key, [*build_keys, *pairs], exc, now)
                continue
            run.marked.update(build_keys)
            for build_key in build_keys:
                self._failures.pop(build_key, None)
            self._settle_starts(run, pairs, data, at)
            if data is None:
                run.removed.add(key)
            else:
                run.issues[key] = Fact(data, now)
            run.memory[key] = _refreshed_at(now)
        self._done |= run.marked
        self._start_done |= run.start_done
        for pair in run.start_done:
            self._start_reads.pop(pair, None)
        self._start_reads.update(run.start_reads)
        return SourceResult(
            issues=run.issues, removed_issues=frozenset(run.removed), memory=run.memory
        )
