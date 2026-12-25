"""Hub GitHub budget: the ``RATE_LIMIT`` fact and the interval policy.

The budget tiers live in ``mcp_coder.workflow_utils.rate_budget``; the policy,
the rate-limit source and the footer all use them, so the footer always
describes what the scheduler does.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

from mcp_coder.mcp_workspace_github import RateLimitStatus
from mcp_coder.workflow_utils.rate_budget import stretch_factor

from .model import HubSnapshot, PartKey

if TYPE_CHECKING:
    # Runtime imports would be a cycle: ``sources/__init__`` imports the
    # rate-limit source, which imports this module.
    from .cycles.base import Cycle
    from .sources.base import FactSource

RATE_LIMIT: PartKey[Mapping[str, RateLimitStatus]] = PartKey("rate_limit")
"""Global fact: GitHub budget per resource (only ``COUNTED_RESOURCES``)."""


def utc_now() -> datetime:
    """Return the current time, UTC-aware."""
    return datetime.now(UTC)


def snapshot_status(snapshot: HubSnapshot) -> Mapping[str, RateLimitStatus] | None:
    """Return the ``RATE_LIMIT`` value of the snapshot; ``None`` without the fact."""
    fact = snapshot.global_facts.get(RATE_LIMIT)
    if fact is None:
        return None
    return cast("Mapping[str, RateLimitStatus] | None", fact.value)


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
