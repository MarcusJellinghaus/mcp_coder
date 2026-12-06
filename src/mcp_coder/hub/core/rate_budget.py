"""GitHub rate-limit budget: the ``RATE_LIMIT`` fact and the polling stretch.

Pure rules, no I/O. The interval policy, the rate-limit source and the footer
share them, so the footer always describes what the scheduler does.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from typing import TYPE_CHECKING, cast

from mcp_coder.mcp_workspace_github import RateLimitStatus

from .model import HubSnapshot, PartKey

if TYPE_CHECKING:
    # Runtime imports would be a cycle: ``sources/__init__`` imports the
    # rate-limit source, which imports this module.
    from .cycles.base import Cycle
    from .sources.base import FactSource

RATE_LIMIT: PartKey[Mapping[str, RateLimitStatus]] = PartKey("rate_limit")
"""Global fact: GitHub budget per resource (only ``COUNTED_RESOURCES``)."""

COUNTED_RESOURCES: tuple[str, ...] = ("core", "graphql")
"""GitHub resources whose budget the hub polls against."""


def utc_now() -> datetime:
    """Return the current time, UTC-aware."""
    return datetime.now(UTC)


def snapshot_status(snapshot: HubSnapshot) -> Mapping[str, RateLimitStatus] | None:
    """Return the ``RATE_LIMIT`` value of the snapshot; ``None`` without the fact."""
    fact = snapshot.global_facts.get(RATE_LIMIT)
    if fact is None:
        return None
    return cast("Mapping[str, RateLimitStatus] | None", fact.value)


def _ratio(status: RateLimitStatus, now: datetime) -> Fraction:
    """Return ``remaining / limit``; a record past ``reset_at`` counts as full.

    The record only refreshes with GitHub responses, and no GitHub poll runs
    while polls are paused; without the expiry rule the pause would never end.
    """
    if status.reset_at <= now:
        return Fraction(1)
    return Fraction(status.remaining, status.limit)


def lowest_ratio(
    status: Mapping[str, RateLimitStatus] | None, now: datetime
) -> tuple[str, RateLimitStatus] | None:
    """Return the resource with the lowest remaining budget ratio.

    Resources with ``limit <= 0`` (unknown) are ignored.

    Returns:
        ``(resource_name, status)``; ``None`` when no resource is known.
    """
    known = [(name, s) for name, s in (status or {}).items() if s.limit > 0]
    if not known:
        return None
    return min(known, key=lambda item: _ratio(item[1], now))


def stretch_factor(
    status: Mapping[str, RateLimitStatus] | None, now: datetime
) -> float | None:
    """Return the factor ``github``-cost intervals are multiplied by.

    Tiers of the lowest ratio: ``>= 50 %`` → 1, ``>= 20 %`` → 2, ``>= 5 %``
    → 4, below → paused. An unknown or expired budget keeps the interval.

    Returns:
        ``1.0``, ``2.0`` or ``4.0``; ``None`` to pause until ``reset_at``.
    """
    low = lowest_ratio(status, now)
    if low is None:
        return 1.0
    _, current = low
    if current.reset_at <= now:
        return 1.0
    if current.remaining * 20 < current.limit:
        return None
    if current.remaining * 5 < current.limit:
        return 4.0
    if current.remaining * 2 < current.limit:
        return 2.0
    return 1.0


class BudgetIntervalPolicy:
    """Interval policy stretching ``github``-cost items as the budget runs low.

    The scheduler asks it only for ``github``-cost items, on every tick, so a
    pause ends on the first tick after ``reset_at``.
    """

    def __init__(self, *, clock: Callable[[], datetime] = utc_now) -> None:
        self._clock = clock

    def interval_for(
        self, item: FactSource | Cycle, snapshot: HubSnapshot
    ) -> timedelta | None:
        """Return ``item.interval`` times the stretch factor; ``None`` pauses."""
        factor = stretch_factor(snapshot_status(snapshot), self._clock())
        if factor is None:
            return None
        return item.interval * factor
