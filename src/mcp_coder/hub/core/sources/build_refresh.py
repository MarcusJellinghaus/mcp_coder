"""``build_refresh`` source: re-reads an issue once after its build finished.

Follows ``jenkins`` (``after=``) and reads its ``FINISHED_BUILDS``. Each
finished build of an active issue triggers one ``refresh_issue_in_cache`` per
issue, which also writes the shared issue cache. A build counts as refreshed
only when ``poll`` returns: a rate limit propagates (the engine pauses) and
the next run refreshes the same builds again. Any other error skips that issue
and backs its builds off: the retry waits ``RETRY_BASE``, doubling per
consecutive failure up to ``RETRY_MAX``, because the source follows every
``jenkins`` poll. Only a build's first failure logs a warning.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal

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
from .jenkins import FINISHED_BUILDS
from .jenkins import SOURCE_NAME as JENKINS_SOURCE

logger = logging.getLogger(__name__)

SOURCE_NAME = "build_refresh"
RETRY_BASE = timedelta(seconds=30)
"""Wait before the first retry of a failed refresh; doubles per failure."""
RETRY_MAX = timedelta(minutes=30)
"""Longest wait between retries of a failed refresh."""

Refresh = Callable[[RepoIdentifier, IssueManager, int], IssueData | None]


def _manager(repo_url: str) -> IssueManager:
    """Return an issue manager for ``repo_url``."""
    return IssueManager(repo_url=repo_url)


def _refreshed_at(now: datetime) -> MemoryUpdate:
    """Return the memory update setting ``refreshed_at`` to ``now``."""

    def update(memory: RowMemory) -> RowMemory:
        return dataclasses.replace(memory, refreshed_at=now)

    return update


class BuildRefreshSource:
    """Re-reads the issue of each newly finished build from GitHub, once."""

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
    ) -> None:
        self._refresh = refresh
        self._manager_factory = manager_factory
        self._clock = clock
        # A source never runs concurrently with itself, so no lock.
        self._managers: dict[str, IssueManager] = {}
        self._done: set[BuildKey] = set()
        """Builds already refreshed; trimmed to those ``FINISHED_BUILDS`` lists."""
        self._failures: dict[BuildKey, tuple[int, datetime]] = {}
        """Failed builds: consecutive failures and the earliest next retry."""

    def enabled(self, settings: Settings) -> bool:
        """Return ``True``; without finished builds the poll does nothing."""
        del settings
        return True

    def _manager_for(self, ref: RepoRef) -> IssueManager:
        """Return the cached issue manager of ``ref``."""
        manager = self._managers.get(ref.full_name)
        if manager is None:
            manager = self._manager_factory(ref.repo_url)
            self._managers[ref.full_name] = manager
        return manager

    def _due(self, build_key: BuildKey, now: datetime) -> bool:
        """Return whether ``build_key`` may be refreshed at ``now``."""
        failure = self._failures.get(build_key)
        return failure is None or now >= failure[1]

    def _record_failure(self, build_key: BuildKey, now: datetime) -> None:
        """Count one more failure of ``build_key`` and push its next retry out."""
        count = self._failures.get(build_key, (0, now))[0] + 1
        wait = min(RETRY_BASE * 2 ** (count - 1), RETRY_MAX)
        self._failures[build_key] = (count, now + wait)

    def poll(self, ctx: PollContext) -> SourceResult:
        """Refresh each active issue with a finished build not refreshed yet.

        Returns:
            The refreshed issues, read now; ``removed_issues`` for issues
            that are gone; per refreshed key a memory update setting
            ``refreshed_at``.

        Raises:
            GitHubRateLimitError: A refresh hit a rate limit; no build of
                this run is marked refreshed.
        """
        fact = ctx.snapshot.global_facts.get(FINISHED_BUILDS)
        entries = fact.value if fact is not None and fact.value is not None else ()
        listed = {(e.build.job_path, e.build.number) for e in entries}
        self._done &= listed
        self._failures = {k: v for k, v in self._failures.items() if k in listed}
        now = self._clock()
        todo: dict[IssueKey, list[BuildKey]] = {}
        for entry in entries:
            build_key = (entry.build.job_path, entry.build.number)
            if build_key not in self._done and entry.key in ctx.active_keys:
                todo.setdefault(entry.key, []).append(build_key)
        todo = {
            key: build_keys
            for key, build_keys in todo.items()
            if any(self._due(b, now) for b in build_keys)
        }
        if not todo:
            return SourceResult()

        marked: set[BuildKey] = set()
        issues: dict[IssueKey, Fact[IssueData]] = {}
        removed: set[IssueKey] = set()
        memory: dict[IssueKey, MemoryUpdate] = {}
        for key, build_keys in todo.items():
            ref = ctx.repos.by_full_name(key[0])
            if ref is None:
                continue
            try:
                data = self._refresh(
                    RepoIdentifier.from_full_name(ref.full_name),
                    self._manager_for(ref),
                    key[1],
                )
            except GitHubRateLimitError:
                raise
            except Exception as exc:  # pylint: disable=broad-exception-caught
                first = any(b not in self._failures for b in build_keys)
                logger.log(
                    logging.WARNING if first else logging.DEBUG,
                    "Quick refresh of %s#%d failed: %s",
                    key[0],
                    key[1],
                    exc,
                )
                for build_key in build_keys:
                    self._record_failure(build_key, now)
                continue
            marked.update(build_keys)
            for build_key in build_keys:
                self._failures.pop(build_key, None)
            if data is None:
                removed.add(key)
            else:
                issues[key] = Fact(data, now)
            memory[key] = _refreshed_at(now)
        self._done |= marked
        return SourceResult(
            issues=issues, removed_issues=frozenset(removed), memory=memory
        )
