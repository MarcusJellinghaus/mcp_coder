"""Pure scheduling rules: which sources and cycles run now."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from .cycles.base import Cycle
from .model import HubSnapshot, IssueKey
from .results import RefreshOutcome
from .sources.base import FactSource

DEBOUNCE = timedelta(seconds=15)
"""Wait after the first change before a requested run starts."""


class IntervalPolicy(Protocol):
    """Current interval of a ``github``-cost source or cycle."""

    def interval_for(
        self, item: FactSource | Cycle, snapshot: HubSnapshot
    ) -> timedelta | None:
        """Return the item's interval now; ``None`` pauses it."""


@dataclass
class ItemState:
    """Scheduler bookkeeping of one source or cycle; guarded by the engine's lock.

    ``rerun_full`` is the OR of every queued refresh's ``full`` flag; it is
    passed to the queued re-run, then reset. ``waiters`` resolve when the
    current run ends, ``next_waiters`` when the queued re-run ends.

    Cycles only: ``requested_at`` is the earliest pending run request;
    ``last_timer_run`` is the start of the last interval (fallback) run, so
    requested runs never postpone the timer.

    Sources only: ``forced`` holds the keys the next run gets as
    ``PollContext.forced``.
    """

    running: bool = False
    last_started: datetime | None = None
    rerun: bool = False
    rerun_full: bool = False
    waiters: list[Future[RefreshOutcome]] = field(default_factory=list)
    next_waiters: list[Future[RefreshOutcome]] = field(default_factory=list)
    requested_at: datetime | None = None
    last_timer_run: datetime | None = None
    forced: frozenset[IssueKey] = frozenset()


def next_due(
    state: ItemState, interval: timedelta | None, now: datetime
) -> datetime | None:
    """Return when the item's interval timer is due next.

    The timer counts from ``last_timer_run``, else from ``last_started``
    (sources never set ``last_timer_run``).

    Returns:
        ``None`` without an interval; ``now`` when never started; else
        the base time plus ``interval``.
    """
    if interval is None:
        return None
    base = state.last_timer_run or state.last_started
    if base is None:
        return now
    return base + interval


def timer_due(state: ItemState, interval: timedelta | None, now: datetime) -> bool:
    """Return whether the item's interval timer elapsed (``next_due <= now``)."""
    when = next_due(state, interval, now)
    return when is not None and when <= now


def _gap_passed(state: ItemState, gap: timedelta, now: datetime) -> bool:
    """Return whether ``gap`` has passed since the item last started."""
    return state.last_started is None or now >= state.last_started + gap


def _request_due(state: ItemState, gap: timedelta, now: datetime) -> bool:
    """Return whether the pending request may start: debounced and gapped."""
    if state.requested_at is None or now < state.requested_at + DEBOUNCE:
        return False
    return _gap_passed(state, gap, now)


def wake_time(item: object) -> datetime | None:
    """Return the item's optional ``wake_at()`` time; ``None`` without one.

    ``wake_at()`` is called on the scheduler's tick thread, under the
    scheduler lock or right before it: it must return a stored attribute,
    never compute from state another thread mutates.
    """
    wake_at: Callable[[], datetime | None] | None = getattr(item, "wake_at", None)
    return None if wake_at is None else wake_at()


def _wake_due(
    state: ItemState, wake: datetime | None, gap: timedelta, now: datetime
) -> bool:
    """Return whether the item's wake time has come: reached and gapped, no debounce."""
    return wake is not None and wake <= now and _gap_passed(state, gap, now)


def due(  # pylint: disable=too-many-arguments
    states: Mapping[str, ItemState],
    intervals: Mapping[str, timedelta | None],
    now: datetime,
    *,
    paused: bool = False,
    github: frozenset[str] = frozenset(),
    min_gaps: Mapping[str, timedelta] | None = None,
    wakes: Mapping[str, datetime | None] | None = None,
) -> list[str]:
    """Return the names of the items to start now, in ``states`` order.

    An item without an entry in ``intervals`` (disabled) or with a ``None``
    interval is never due; a running item is never due; while ``paused``
    (rate limit) the items named in ``github`` are never due. Otherwise an
    item is due when its timer elapsed (``next_due``), when its pending
    request is ``DEBOUNCE`` old, or when its wake time (``wakes``) is
    ``<= now`` — the latter two only once the item's minimum gap
    (``min_gaps``, default ``DEBOUNCE``) since ``last_started`` passed.

    Returns:
        The names of the due items.
    """
    gaps = min_gaps or {}
    wake_times = wakes or {}
    names: list[str] = []
    for name, state in states.items():
        if state.running or (paused and name in github):
            continue
        interval = intervals.get(name)
        if interval is None:
            continue
        gap = gaps.get(name, DEBOUNCE)
        if (
            timer_due(state, interval, now)
            or _request_due(state, gap, now)
            or _wake_due(state, wake_times.get(name), gap, now)
        ):
            names.append(name)
    return names


def current_intervals(
    items: Sequence[FactSource | Cycle],
    policy: IntervalPolicy,
    snapshot: HubSnapshot,
) -> dict[str, timedelta | None]:
    """Return each item's current interval.

    Returns:
        ``policy.interval_for`` for ``github``-cost items, the item's own
        ``interval`` for ``local`` ones; keyed by item name.
    """
    return {
        item.name: (
            policy.interval_for(item, snapshot)
            if item.cost == "github"
            else item.interval
        )
        for item in items
    }
