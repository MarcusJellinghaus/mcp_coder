"""``build_refresh`` source: re-reads an issue once after its build finished.

Follows ``jenkins`` (``after=``) and reads its ``FINISHED_BUILDS``. Each
finished build of an active issue triggers one ``refresh_issue_in_cache`` per
issue, which also writes the shared issue cache. A build counts as refreshed
only when ``poll`` returns: a rate limit propagates (the engine pauses) and
the next run refreshes the same builds again. Any other error skips that issue
until the next run.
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
        self._done &= {(e.build.job_path, e.build.number) for e in entries}
        todo: dict[IssueKey, list[BuildKey]] = {}
        for entry in entries:
            build_key = (entry.build.job_path, entry.build.number)
            if build_key not in self._done and entry.key in ctx.active_keys:
                todo.setdefault(entry.key, []).append(build_key)
        if not todo:
            return SourceResult()

        now = self._clock()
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
                logger.warning("Quick refresh of %s#%d failed: %s", key[0], key[1], exc)
                continue
            marked.update(build_keys)
            if data is None:
                removed.add(key)
            else:
                issues[key] = Fact(data, now)
            memory[key] = _refreshed_at(now)
        self._done |= marked
        return SourceResult(
            issues=issues, removed_issues=frozenset(removed), memory=memory
        )
