"""Pure scheduling rules: which sources and cycles run now."""

from __future__ import annotations

from collections.abc import Mapping
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .results import RefreshOutcome


@dataclass
class ItemState:
    """Scheduler bookkeeping of one source or cycle; guarded by the engine's lock.

    ``rerun_full`` is the OR of every queued refresh's ``full`` flag; it is
    passed to the queued re-run, then reset. ``waiters`` resolve when the
    current run ends, ``next_waiters`` when the queued re-run ends.
    """

    running: bool = False
    last_started: datetime | None = None
    rerun: bool = False
    rerun_full: bool = False
    waiters: list[Future[RefreshOutcome]] = field(default_factory=list)
    next_waiters: list[Future[RefreshOutcome]] = field(default_factory=list)


def next_due(
    state: ItemState, interval: timedelta | None, now: datetime
) -> datetime | None:
    """Return when the item is due next.

    Returns:
        ``None`` without an interval; ``now`` when never started; else
        ``last_started + interval``.
    """
    if interval is None:
        return None
    if state.last_started is None:
        return now
    return state.last_started + interval


def due(
    states: Mapping[str, ItemState],
    intervals: Mapping[str, timedelta | None],
    now: datetime,
) -> list[str]:
    """Return the names of the items to start now, in ``states`` order.

    An item without an entry in ``intervals`` (disabled) or with a ``None``
    interval is never due; a running item is never due.

    Returns:
        The names of the due items.
    """
    names: list[str] = []
    for name, state in states.items():
        if state.running:
            continue
        when = next_due(state, intervals.get(name), now)
        if when is not None and when <= now:
            names.append(name)
    return names
