"""Cycle runner: one dedicated worker and one stop event per cycle run."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta

from .cycles.base import Cycle, CycleContext
from .model import RepoName
from .results import CycleResult
from .scheduler import ItemState, due
from .workers import DaemonWorkers

CycleDone = Callable[[Cycle, CycleResult | None, BaseException | None], None]
MakeContext = Callable[[Cycle, threading.Event], CycleContext | None]


class CycleRunner:
    """Starts due cycles, never one cycle twice at once, and stops them."""

    def __init__(self, cycles: Sequence[Cycle], on_done: CycleDone) -> None:
        self._cycles = {cycle.name: cycle for cycle in cycles}
        self._on_done = on_done
        self._lock = threading.Lock()
        self._items = {name: ItemState() for name in self._cycles}
        self._stops: dict[str, threading.Event] = {}
        self._workers = {
            name: DaemonWorkers(f"hub-cycle-{name}", 1) for name in self._cycles
        }

    def start_due(
        self,
        now: datetime,
        intervals: Mapping[str, timedelta | None],
        make_ctx: MakeContext,
        *,
        paused: bool = False,
    ) -> None:
        """Start every due cycle with a fresh stop event.

        ``make_ctx`` returns ``None`` for an empty repo set: the run is skipped.
        While ``paused`` (rate limit) no cycle is due.
        """
        with self._lock:
            names = due(
                self._items,
                intervals,
                now,
                paused=paused,
                github=frozenset(self._cycles),
            )
        for name in names:
            cycle = self._cycles[name]
            stop = threading.Event()
            ctx = make_ctx(cycle, stop)
            if ctx is None:
                continue
            with self._lock:
                item = self._items[name]
                if item.running:
                    continue
                item.running = True
                item.last_started = now
                self._stops[name] = stop
            self._workers[name].submit(self._run, cycle, ctx)

    def _run(self, cycle: Cycle, ctx: CycleContext) -> None:
        try:
            result = cycle.run(ctx)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            self._on_done(cycle, None, exc)
            return
        self._on_done(cycle, result, None)

    def stop_empty(self, repo_sets: Mapping[str, tuple[RepoName, ...]]) -> None:
        """Set the stop event of each running cycle whose repo set became empty."""
        with self._lock:
            for name, repos in repo_sets.items():
                stop = self._stops.get(name)
                if not repos and stop is not None:
                    stop.set()

    def mark_done(self, name: str) -> None:
        """Record that the cycle's run ended."""
        with self._lock:
            self._items[name].running = False
            self._stops.pop(name, None)

    def stop_all(self) -> None:
        """Set every stop event and join every cycle worker (no timeout)."""
        with self._lock:
            for stop in self._stops.values():
                stop.set()
        for workers in self._workers.values():
            workers.shutdown(None)

    def states(self) -> Mapping[str, ItemState]:
        """Return the scheduler bookkeeping per cycle."""
        with self._lock:
            return dict(self._items)
