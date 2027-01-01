"""Cycle protocol and the context a cycle run receives."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal, Protocol, runtime_checkable

from ..model import ConfigProblem, Cost, HubSnapshot, RepoName
from ..options import HubOptions
from ..repos import RepoRegistry
from ..results import CycleResult
from ..settings import Settings

Toggle = Literal["interactive", "bot"]

TOGGLES: tuple[Toggle, ...] = ("interactive", "bot")
"""Every launch toggle, in toolbar order."""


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


def launch_repo_sets(
    registry: RepoRegistry,
    settings: Settings,
    options: HubOptions,
    config_error: ConfigProblem | None,
) -> dict[str, tuple[RepoName, ...]]:
    """Return the repo set of every launch toggle that is on.

    An unreadable ``config.toml`` empties the registry; no key then, so the
    config error stays the visible cause instead of "no repo enabled".

    Returns:
        ``cycle_repos`` per toggle whose global ``launch.<toggle>`` is on;
        ``{}`` with ``--no-launch`` or ``config_error`` set.
    """
    if config_error is not None or options.no_launch:
        return {}
    return {
        toggle: cycle_repos(toggle, registry, settings, options)
        for toggle in TOGGLES
        if settings.get(f"launch.{toggle}")
    }


def no_executor_repos(
    registry: RepoRegistry, settings: Settings
) -> tuple[RepoName, ...]:
    """Return the shown repos with bot on, left out for a missing ``executor_job_path``.

    Returns:
        Repos with ``repos.<name>.show`` and ``repos.<name>.bot`` on, no
        ``executor_job_path`` and ``bot`` not saved as ``true``, in
        ``config.toml`` order.
    """
    return tuple(
        ref.name
        for ref in sorted(registry.refs, key=lambda r: r.order)
        if settings.get(f"repos.{ref.name}.show")
        and settings.get(f"repos.{ref.name}.bot")
        and not ref.executor_job_path
        and settings.saved(f"repos.{ref.name}.bot") is not True
    )
