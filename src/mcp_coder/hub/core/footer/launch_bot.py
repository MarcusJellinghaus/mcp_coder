"""Footer segment: the last Launch bot cycle run.

Times are shown in local time.
"""

from __future__ import annotations

from datetime import datetime

from ..cycles.launch_bot import BOT_SUMMARY, CYCLE_NAME
from ..model import Attention, FooterItem, HubSnapshot
from .base import FooterSegment


def _hhmm(when: datetime) -> str:
    """Return ``when`` as local ``HH:MM``."""
    return f"{when.astimezone():%H:%M}"


def render_launch_bot(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the last bot cycle run: time and summary, or its error.

    The error branch comes first: when a run raises, the engine keeps the
    previous run's summary, which no longer describes the last run.

    Returns:
        ``Bot HH:MM · <summary>`` (``ran`` without a summary), or
        ``Bot HH:MM · error`` in yellow with the error as tooltip; ``None``
        until the cycle has run.
    """
    state = snapshot.cycles.get(CYCLE_NAME)
    if state is None or state.last_run is None:
        return None
    when = _hhmm(state.last_run)
    if state.last_error:
        return FooterItem(f"Bot {when} · error", state.last_error, Attention.YELLOW)
    fact = snapshot.global_facts.get(BOT_SUMMARY)
    summary = fact.value if fact is not None and fact.value else "ran"
    return FooterItem(f"Bot {when} · {summary}")


LAUNCH_BOT_SEGMENT = FooterSegment("launch_bot", 40, render_launch_bot)
