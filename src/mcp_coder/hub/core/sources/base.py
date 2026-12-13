"""Fact source protocol and the context a poll receives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from ..model import Cost, HubSnapshot, IssueKey
from ..repos import RepoRegistry
from ..results import SourceResult
from ..settings import Settings


@dataclass(frozen=True)
class PollContext:
    """What one source run gets; expensive sources cover only ``active_keys``.

    Exception: ``pr_health`` covers the issue rows of ``snapshot.scope_rows``
    (``displayed_issue_keys(ctx.snapshot)``) instead.

    ``forced``: keys to re-check now, bypassing cached results.
    """

    repos: RepoRegistry
    settings: Settings
    snapshot: HubSnapshot
    active_keys: frozenset[IssueKey]
    full: bool
    forced: frozenset[IssueKey] = frozenset()


class FactSource(Protocol):
    """Reads one kind of fact; never changes GitHub, Jenkins or sessions."""

    @property
    def name(self) -> str:
        """Source name; its row facts are stored under this part name."""

    @property
    def cost(self) -> Cost:
        """``github`` sources share the rate-limit pause and the interval policy."""

    @property
    def interval(self) -> timedelta:
        """Default poll interval."""

    @property
    def after(self) -> tuple[str, ...]:
        """Sources whose publish also triggers this source."""

    def enabled(self, settings: Settings) -> bool:
        """Return whether the source polls with these settings."""

    def poll(self, ctx: PollContext) -> SourceResult:
        """Run once and return the facts read."""
