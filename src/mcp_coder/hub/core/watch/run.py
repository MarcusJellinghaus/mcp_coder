"""The watch loop: engine snapshots in, lines out, an exit code at the end.

``on_snapshot`` runs on the engine's ``hub-publish`` worker and only fills a
latest-wins slot; the loop steps on every snapshot and on a timeout (timers
fire without new snapshots) and prints from the calling thread only.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Protocol, TextIO

from mcp_coder.config.label_config import LabelCatalogue, load_label_catalogue
from mcp_coder.jenkins_operations.log_cache import LogCache, open_log_cache

from ..app import build_watch_engine
from ..engine import RegistryProvider
from ..model import HubSnapshot, IssueKey
from ..rate_budget import utc_now
from ..repos import RegistryLoader, RepoRegistry
from .builds import LogFetch
from .epic_watch import EpicWatch
from .options import WatchOptions
from .step import Watch


class LatestSnapshot:
    """Latest-wins slot between the publish worker and the watch loop."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._snapshot: HubSnapshot | None = None

    def put(self, snapshot: HubSnapshot) -> None:
        """Replace the waiting snapshot (if any) with ``snapshot``."""
        with self._cond:
            self._snapshot = snapshot
            self._cond.notify_all()

    def take(self, timeout: float) -> HubSnapshot | None:
        """Return and clear the waiting snapshot; ``None`` after ``timeout`` seconds."""
        with self._cond:
            if self._snapshot is None:
                self._cond.wait(timeout)
            snapshot, self._snapshot = self._snapshot, None
            return snapshot


class _Engine(Protocol):
    """The part of ``HubEngine`` the loop uses."""

    def start(self) -> None:
        """Start the engine."""

    def stop(self) -> None:
        """Stop the engine."""


class _Scope(Protocol):
    """The part of ``WatchScope`` the loop uses."""

    def set_keys(self, keys: Iterable[IssueKey]) -> frozenset[IssueKey]:
        """Set the watched keys."""


class EngineFactory(Protocol):
    """``build_watch_engine``'s signature as the loop calls it."""

    def __call__(  # pylint: disable=too-many-arguments
        self,
        on_snapshot: Callable[[HubSnapshot], None],
        *,
        registry_provider: RegistryProvider | None = None,
        clock: Callable[[], datetime] = utc_now,
        quiet_after: timedelta = ...,
        log_cache: LogCache | None = None,
    ) -> tuple[_Engine, _Scope]:
        """Return the engine, not started, and its scope."""


def _write(stream: TextIO, lines: tuple[str, ...]) -> None:
    """Write each line with a newline, flushed one by one."""
    for line in lines:
        stream.write(f"{line}\n")
        stream.flush()


def create_watch(  # pylint: disable=too-many-arguments
    options: WatchOptions,
    *,
    log_cache: LogCache,
    labels: LabelCatalogue,
    registry: RepoRegistry,
    fetch_log: LogFetch | None = None,
) -> Watch:
    """Return the watch of the options' mode: ``EpicWatch`` for mode ``epic``.

    ``fetch_log`` downloads logs missing from the cache; ``None`` uses the
    watch's default (a Jenkins client created on first use).
    """
    cls = EpicWatch if options.mode == "epic" else Watch
    return cls(
        options,
        log_cache=log_cache,
        labels=labels,
        registry=registry,
        fetch_log=fetch_log,
    )


def _start_keys(options: WatchOptions) -> list[IssueKey]:
    """Return the keys watched at start; the epic's own key included."""
    keys = [entry.key for entry in options.entries]
    if options.epic is not None:
        keys.append(options.epic)
    return keys


def run_watch(  # pylint: disable=too-many-arguments
    options: WatchOptions,
    *,
    out: TextIO | None = None,
    err: TextIO | None = None,
    clock: Callable[[], datetime] = utc_now,
    engine_factory: EngineFactory = build_watch_engine,
    log_cache: LogCache | None = None,
    registry_provider: RegistryProvider | None = None,
    poll_seconds: float = 1.0,
) -> int:
    """Run a watch until its result; return the exit code.

    ``out`` / ``err`` default to ``sys.stdout`` / ``sys.stderr`` at call time,
    so a ``Tee`` installed before is used. The engine and the watch share
    one registry provider and one log cache. The watched keys are set before
    the engine starts; ``engine.stop()`` runs also when a step raises.

    Returns:
        The exit code of the result (0, 2 or 3).
    """
    stdout = out if out is not None else sys.stdout
    stderr = err if err is not None else sys.stderr
    cache = log_cache if log_cache is not None else open_log_cache()
    labels = load_label_catalogue()
    provider = (
        registry_provider if registry_provider is not None else RegistryLoader().current
    )
    slot = LatestSnapshot()
    engine, scope = engine_factory(
        slot.put,
        registry_provider=provider,
        quiet_after=options.stall,
        log_cache=cache,
        clock=clock,
    )
    watch = create_watch(
        options, log_cache=cache, labels=labels, registry=provider()[0]
    )
    scope.set_keys(_start_keys(options))
    try:
        engine.start()
        last: HubSnapshot | None = None
        while True:
            snapshot = slot.take(poll_seconds) or last
            last = snapshot
            output = watch.step(snapshot, clock())
            _write(stdout, output.lines)
            _write(stderr, output.errors)
            if output.keys is not None:
                scope.set_keys(output.keys)
            if output.exit_code is not None:
                return output.exit_code
    finally:
        engine.stop()
