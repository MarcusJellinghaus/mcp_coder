"""GitHub rate-limit budget and pause rules, shared by the hub and the coordinator.

Pure rules, no I/O. The hub's interval policy, its footer and its engine pause
use them, and so does the CLI coordinator, so both slow down and pause the
same way.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from fractions import Fraction

from mcp_coder.mcp_workspace_github import RateLimitStatus

COUNTED_RESOURCES: tuple[str, ...] = ("core", "graphql")
"""GitHub resources whose budget the hub polls against."""

RATE_LIMIT_PAUSE = timedelta(minutes=5)
"""Pause length when a rate limit carries no reset time."""


def as_utc(when: datetime) -> datetime:
    """Return ``when`` in UTC; a naive time is taken as UTC."""
    if when.tzinfo is None:
        return when.replace(tzinfo=UTC)
    return when.astimezone(UTC)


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
