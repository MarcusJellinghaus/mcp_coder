"""H1a footer segments: last fetch per repo and the engine state.

Times are shown in local time.
"""

from __future__ import annotations

from datetime import datetime

from ..model import Attention, FooterItem, HubSnapshot
from .base import FooterSegment


def _hhmm(when: datetime) -> str:
    """Return ``when`` as local ``HH:MM``."""
    return f"{when.astimezone():%H:%M}"


def render_last_fetch(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the oldest fetch time; the tooltip lists every repo.

    Returns:
        ``Last fetch HH:MM`` (``never`` when no repo was fetched yet), red when
        a repo has an error, yellow when one is stale; ``None`` without repos.
    """
    if not snapshot.repos:
        return None
    lines: list[str] = []
    for name, state in snapshot.repos.items():
        when = _hhmm(state.last_fetched) if state.last_fetched else "never"
        line = f"{name}: {when}"
        if state.stale:
            line += " (stale)"
        if state.error:
            line += f" — {state.error}"
        lines.append(line)
    states = snapshot.repos.values()
    if any(state.error for state in states):
        attention = Attention.RED
    elif any(state.stale for state in states):
        attention = Attention.YELLOW
    else:
        attention = Attention.NONE
    fetched = [state.last_fetched for state in states if state.last_fetched]
    summary = _hhmm(min(fetched)) if fetched else "never"
    return FooterItem(f"Last fetch {summary}", "\n".join(lines), attention)


def render_engine_state(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the most severe engine problem.

    Returns:
        The config error (dark red), else the rate-limit pause (red), else the
        failing sources (yellow); ``None`` when the engine is healthy.
    """
    if snapshot.config_error is not None:
        return FooterItem("config error", snapshot.config_error, Attention.DARK_RED)
    if snapshot.paused_until is not None:
        until = _hhmm(snapshot.paused_until)
        return FooterItem(
            f"GitHub paused until {until}",
            f"GitHub rate limit: GitHub sources and cycles resume at {until}",
            Attention.RED,
        )
    errors = [
        f"{name}: {state.last_error}"
        for name, state in snapshot.sources.items()
        if state.last_error is not None
    ]
    if errors:
        return FooterItem(
            f"{len(errors)} source error(s)", "\n".join(errors), Attention.YELLOW
        )
    return None


LAST_FETCH = FooterSegment("last_fetch", 10, render_last_fetch)
ENGINE_STATE = FooterSegment("engine_state", 20, render_engine_state)
