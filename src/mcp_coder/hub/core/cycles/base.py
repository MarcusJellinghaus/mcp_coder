"""Cycle protocol and the context a cycle run receives."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal, Protocol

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


def cycle_repos(
    toggle: Toggle,
    registry: RepoRegistry,
    settings: Settings,
    options: HubOptions,
) -> tuple[RepoName, ...]:
    """Return the repos a cycle with this toggle runs for (D-28).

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
    )
