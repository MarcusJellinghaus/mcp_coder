"""Pure rules of the ``pr_health`` source: finality, next due time, change tracking."""

from __future__ import annotations

from datetime import datetime, timedelta

from mcp_coder.workflows.pr_health.assess import PrHealth

__all__ = [
    "GRACE",
    "RECHECK",
    "UNKNOWN_RECHECK",
    "UNKNOWN_RETRIES",
    "is_final",
    "next_due_at",
    "unchanged_since",
    "watermark_changed",
]

RECHECK = timedelta(minutes=2)
GRACE = timedelta(seconds=5)
"""Scheduler jitter: a run this close to ``next_due`` counts as due."""
UNKNOWN_RECHECK = timedelta(seconds=20)
"""Delay of the next assessment while GitHub still computes the mergeable state."""
UNKNOWN_RETRIES = 3
"""Consecutive ``unknown`` assessments re-checked after ``UNKNOWN_RECHECK``."""


def is_final(health: PrHealth) -> bool:
    """Return whether ``health`` will not change until the PR or its CI changes.

    Not final: no PR, a failed lookup, CI running, no CI run yet, GitHub still
    computing the mergeable state, or alerts of a trusted author's PR that are
    not final yet.
    """
    if health.pr_number is None or health.lookup_error:
        return False
    if health.ci_running or health.ci_status == "none":
        return False
    if health.mergeable_state == "unknown":
        return False
    return not (health.author_trusted and health.alerts_final is False)


def next_due_at(
    health: PrHealth, now: datetime, streak: int
) -> tuple[datetime | None, int]:
    """Return ``(next_due, new unknown streak)`` of a fresh assessment.

    Final: never due (``None``). An ``unknown`` mergeable state is due after
    ``UNKNOWN_RECHECK`` for the first ``UNKNOWN_RETRIES`` consecutive
    assessments, then after ``RECHECK``; every other non-final result after
    ``RECHECK``. The streak counts consecutive ``unknown`` assessments.
    """
    if is_final(health):
        return None, 0
    if health.mergeable_state != "unknown":
        return now + RECHECK, 0
    streak += 1
    delay = UNKNOWN_RECHECK if streak <= UNKNOWN_RETRIES else RECHECK
    return now + delay, streak


def unchanged_since(
    old: PrHealth | None,
    old_since: datetime | None,
    new: PrHealth | None,
    now: datetime,
) -> datetime | None:
    """Return ``old_since`` while the health is unchanged, else ``now``; ``None`` without a health."""
    if new is None:
        return None
    if old_since is not None and old == new:
        return old_since
    return now


def watermark_changed(health: PrHealth | None, handled_at: str | None) -> bool:
    """Return whether ``health`` was computed with another handled watermark.

    ``False`` when ``health`` is ``None`` (the first assessment failed): the
    entry waits for its normal ``RECHECK`` instead of re-running every poll.
    """
    return health is not None and health.review_watermark != handled_at
