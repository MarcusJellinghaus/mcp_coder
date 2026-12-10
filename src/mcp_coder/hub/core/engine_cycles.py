"""Cycle runner: one dedicated worker and one stop event per cycle run."""

from __future__ import annotations

import dataclasses
import threading
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta

from .cycles.base import Cycle, CycleContext
from .model import RepoName
from .results import CycleResult
from .scheduler import DEBOUNCE, ItemState, due, timer_due
from .workers import DaemonWorkers

CycleDone = Callable[[Cycle, CycleResult | None, BaseException | None], None]
MakeContext = Callable[[Cycle, threading.Event], CycleContext | None]


def _wake_at(cycle: Cycle) -> datetime | None:
    """Return the cycle's ``wake_at()`` time; ``None`` for a cycle without one."""
    wake_at: Callable[[], datetime | None] | None = getattr(cycle, "wake_at", None)
    return None if wake_at is None else wake_at()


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

        ``make_ctx`` returns ``None`` for an empty repo set: the run is skipped
        and a pending request stays pending. While ``paused`` (rate limit) no
        cycle is due. A cycle's optional ``wake_at()`` time, once reached,
        makes it due like a request (without the debounce). A run whose
        interval elapsed is a timer run (it sets ``last_timer_run``); any
        other due run is a requested run (``ctx.requested``). Either clears
        the pending request.
        """
        min_gaps = {
            name: getattr(cycle, "min_gap", DEBOUNCE)
            for name, cycle in self._cycles.items()
        }
        wakes = {name: _wake_at(cycle) for name, cycle in self._cycles.items()}
        with self._lock:
            names = due(
                self._items,
                intervals,
                now,
                paused=paused,
                github=frozenset(self._cycles),
                min_gaps=min_gaps,
                wakes=wakes,
            )
            timers = {
                name: timer_due(self._items[name], intervals.get(name), now)
                for name in names
            }
            pending = {name: self._items[name].requested_at for name in names}
        for name in names:
            cycle = self._cycles[name]
            stop = threading.Event()
            ctx = make_ctx(cycle, stop)
            if ctx is None:
                continue
            timer = timers[name]
            ctx = dataclasses.replace(ctx, requested=not timer)
            with self._lock:
                item = self._items[name]
                if item.running:
                    continue
                item.running = True
                item.last_started = now
                # A request made after the context was built stays pending.
                if item.requested_at == pending[name]:
                    item.requested_at = None
                if timer:
                    item.last_timer_run = now
                self._stops[name] = stop
            self._workers[name].submit(self._run, cycle, ctx)

    def request(self, name: str, now: datetime) -> None:
        """Ask for a run of cycle ``name``; the earliest pending request is kept.

        A request while the cycle runs stays pending and yields one follow-up
        run; ``tick()`` (``start_due``) is the only start path.
        """
        with self._lock:
            item = self._items.get(name)
            if item is not None and item.requested_at is None:
                item.requested_at = now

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
