"""Footer segment: the GitHub rate-limit budget and the polling stretch.

Text, colour and tooltip come from the same rules as ``BudgetIntervalPolicy``,
so the footer describes what the scheduler does. Times are shown in local time.
"""

from __future__ import annotations

from datetime import datetime

from mcp_coder.mcp_workspace_github import RateLimitStatus
from mcp_coder.workflow_utils.rate_budget import (
    COUNTED_RESOURCES,
    lowest_ratio,
    stretch_factor,
)

from ..model import Attention, FooterItem, HubSnapshot
from ..rate_budget import snapshot_status
from ..sources.issue_cache import IssueCacheSource
from .base import FooterSegment, hhmm


def _num(n: int) -> str:
    """Return ``n`` with a space as thousands separator (``3 120``)."""
    return f"{n:,}".replace(",", " ")


def _resource_line(name: str, status: RateLimitStatus | None, now: datetime) -> str:
    """Return the tooltip line of one resource.

    A record past ``reset_at`` predates the reset, so its values are not shown.
    """
    if status is None or status.limit <= 0:
        return f"{name}: unknown"
    if status.reset_at <= now:
        return f"{name}: budget reset"
    age = max(0, int((now - status.observed_at).total_seconds() // 60))
    return (
        f"{name}: {_num(status.remaining)}/{_num(status.limit)}"
        f" · resets {hhmm(status.reset_at)} · as of {age} min ago"
    )


def _duration(seconds: float) -> str:
    """Return ``seconds`` as ``"<n> min"`` when whole minutes, else ``"<n> s"``."""
    if seconds % 60 == 0:
        return f"{seconds / 60:g} min"
    return f"{seconds:g} s"


def _stretch_line(factor: float | None, until: datetime | None) -> str:
    """Return the tooltip line describing the issue-cache polling interval."""
    base = IssueCacheSource.interval.total_seconds()
    if factor is None and until is not None:
        return f"polls paused until {hhmm(until)}"
    if factor is None or factor == 1.0:
        return f"polls every {_duration(base)}"
    return f"polls every {_duration(base * factor)} instead of {_duration(base)}"


def resource_lines(snapshot: HubSnapshot) -> list[str]:
    """Return the tooltip line of each ``COUNTED_RESOURCES`` entry."""
    status = snapshot_status(snapshot) or {}
    now = snapshot.taken_at
    return [_resource_line(name, status.get(name), now) for name in COUNTED_RESOURCES]


def render_rate_limit(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the lowest GitHub budget; the tooltip lists every resource.

    Returns:
        ``GitHub <remaining>/<limit> · resets HH:MM``, ``GitHub unknown``,
        ``GitHub budget reset`` or ``GitHub budget low — polls paused until
        HH:MM``; yellow at the 4× stretch, red while polls are paused.
        ``None`` during a rate-limit pause without a config error: the
        engine-state segment then shows the pause and lists the resources.
    """
    if snapshot.paused_until is not None and snapshot.config_error is None:
        return None
    status = snapshot_status(snapshot)
    now = snapshot.taken_at
    low = lowest_ratio(status, now)
    factor = stretch_factor(status, now)
    until: datetime | None = None
    if low is None:
        text = "GitHub unknown"
    else:
        _, current = low
        until = current.reset_at
        if current.reset_at <= now:
            text = "GitHub budget reset"
        elif factor is None:
            text = f"GitHub budget low — polls paused until {hhmm(until)}"
        else:
            text = (
                f"GitHub {_num(current.remaining)}/{_num(current.limit)}"
                f" · resets {hhmm(until)}"
            )
    if factor is None:
        attention = Attention.RED
    elif factor == 4.0:
        attention = Attention.YELLOW
    else:
        attention = Attention.NONE
    lines = resource_lines(snapshot)
    lines.append(_stretch_line(factor, until))
    return FooterItem(text, "\n".join(lines), attention)


RATE_LIMIT_SEGMENT = FooterSegment("rate_limit", 30, render_rate_limit, "left")
