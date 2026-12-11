"""Footer segment: interactive sessions N / max and the last launch cycle run.

Times are shown in local time.
"""

from __future__ import annotations

from datetime import datetime

from ..cycles.interactive_launch import CYCLE_NAME, LAUNCH_CAPACITY
from ..model import Attention, FooterItem, HubSnapshot
from .base import NO_REPO_TEXT, FooterSegment

NO_REPO_TOOLTIP = (
    "Launch interactive is on, but no shown repo is enabled for it:"
    " tick repos in Settings → Repos…."
)


def _hhmm(when: datetime) -> str:
    """Return ``when`` as local ``HH:MM``."""
    return f"{when.astimezone():%H:%M}"


def render_sessions(snapshot: HubSnapshot) -> FooterItem | None:
    """Render sessions N / max of the last good cycle run, or the pause.

    Returns:
        ``sessions · no repo enabled`` (yellow) while Launch interactive is on
        without a repo; else ``sessions N / max`` (``sessions –`` without a
        capacity), or ``sessions paused until HH:MM`` (yellow) during a
        rate-limit pause; the tooltip gives the last cycle run and its result
        (ok, rate-limited or the error). ``None`` before the first run without
        a capacity fact.
    """
    if snapshot.launch_repos.get("interactive") == ():
        return FooterItem(
            f"sessions · {NO_REPO_TEXT}", NO_REPO_TOOLTIP, Attention.YELLOW
        )
    state = snapshot.cycles.get(CYCLE_NAME)
    fact = snapshot.global_facts.get(LAUNCH_CAPACITY)
    last_run = None if state is None else state.last_run
    if fact is None and last_run is None:
        return None
    if snapshot.paused_until is not None:
        text = f"sessions paused until {_hhmm(snapshot.paused_until)}"
        attention = Attention.YELLOW
    elif fact is not None and fact.value is not None:
        text = f"sessions {fact.value.current} / {fact.value.max_sessions}"
        attention = Attention.NONE
    else:
        text = "sessions –"
        attention = Attention.NONE
    if state is None or last_run is None:
        tooltip = "Last cycle run: never"
    else:
        if state.last_error:
            result = state.last_error
        elif state.rate_limited:
            result = "rate-limited"
        else:
            result = "ok"
        tooltip = f"Last cycle run: {_hhmm(last_run)} — {result}"
        if state.running:
            tooltip += " (running)"
    return FooterItem(text, tooltip, attention)


SESSIONS_SEGMENT = FooterSegment("sessions", 35, render_sessions, "centre")
