"""Cycle protocol and the context a cycle run receives."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal, Protocol, runtime_checkable

from ..model import Cost, HubSnapshot, RepoName
from ..options import HubOptions
from ..repos import RepoRegistry
from ..results import CycleResult
from ..settings import Settings

Toggle = Literal["interactive", "bot"]


@dataclass(frozen=True)
class CycleContext:
    """What one cycle run gets; ``repos`` are the enabled repos in config order.

    ``requested`` is ``True`` for a run started by a run request, ``False``
    for an interval (fallback) run.
    """

    repos: tuple[RepoName, ...]
    registry: RepoRegistry
    options: HubOptions
    settings: Settings
    snapshot: HubSnapshot
    stop: threading.Event
    requested: bool = False


class Cycle(Protocol):
    """A periodic job that may change GitHub, Jenkins or sessions."""

    @property
    def name(self) -> str:
        """Cycle name; its facts are stored under it."""

    @property
    def cost(self) -> Cost:
        """``github`` cycles share the rate-limit pause and the interval policy."""

    @property
    def interval(self) -> timedelta:
        """Default run interval."""

    @property
    def toggle(self) -> Toggle:
        """The launch toggle (global and per repo) that enables the cycle."""

    def run(self, ctx: CycleContext) -> CycleResult:
        """Run once for ``ctx.repos``; return at a checkpoint once ``ctx.stop`` is set."""


@runtime_checkable
class TriggeredCycle(Cycle, Protocol):
    """A cycle the engine also runs when its signature of the published snapshot changes."""

    def signature(
        self,
        snapshot: HubSnapshot,
        repos: tuple[RepoName, ...],
        registry: RepoRegistry,
    ) -> object:
        """Return a comparable projection of what the cycle acts on in ``repos``.

        Never built from the cycle's own facts, so its own runs do not
        trigger it again.
        """


def repo_full_names(
    repos: Sequence[RepoName], registry: RepoRegistry
) -> frozenset[str]:
    """Return the casefolded full names of ``repos`` (config names).

    Returns:
        One ``owner/repo`` per known repo, casefolded; unknown names are left out.
    """
    names: set[str] = set()
    for name in repos:
        ref = registry.by_name(name)
        if ref is not None:
            names.add(ref.full_name.casefold())
    return frozenset(names)


def cycle_repos(
    toggle: Toggle,
    registry: RepoRegistry,
    settings: Settings,
    options: HubOptions,
) -> tuple[RepoName, ...]:
    """Return the repos a cycle with this toggle runs for (D-28).

    For ``bot`` a repo without ``executor_job_path`` is left out unless
    ``repos.<name>.bot`` is saved as ``true``; the executor section is not
    validated here, so an invalid one stays in and is skipped by the cycle.

    Returns:
        Nothing with ``--no-launch`` or the global ``launch.<toggle>`` off;
        else the repos with ``repos.<name>.show`` and ``repos.<name>.<toggle>``
        on, in ``config.toml`` order.
    """
    if options.no_launch or not settings.get(f"launch.{toggle}"):
        return ()
    return tuple(
        ref.name
        for ref in sorted(registry.refs, key=lambda r: r.order)
        if settings.get(f"repos.{ref.name}.show")
        and settings.get(f"repos.{ref.name}.{toggle}")
        and (
            toggle != "bot"
            or ref.executor_job_path
            or settings.saved(f"repos.{ref.name}.bot") is True
        )
    )
