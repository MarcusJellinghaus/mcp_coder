"""Footer segments: Jenkins executors / queue, offline agents, the CPU load.

Times are shown in local time. The CPU load is the hub machine's, not Jenkins'.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from statistics import median

from ..model import Attention, FooterItem, HubSnapshot
from ..sources.cpu import CPU
from ..sources.jenkins import EXECUTORS
from ..sources.jenkins import SOURCE_NAME as JENKINS_SOURCE
from .base import FooterSegment, hhmm

CPU_TOOLTIP = "CPU load of this machine (the one the hub runs on)"


def _cpu_text(snapshot: HubSnapshot) -> str | None:
    """Return ``CPU <n> %``; ``None`` without a ``CPU`` reading."""
    fact = snapshot.global_facts.get(CPU)
    if fact is None or fact.value is None:
        return None
    return f"CPU {fact.value:.0f} %"


def _timing_lines(
    poll_ms: Sequence[float | None], last_ok: datetime | None
) -> list[str]:
    """Return the response-time, failed-polls and last-success tooltip lines.

    Median and maximum are over the successful polls (``None`` = failed poll).
    """
    ok = [ms for ms in poll_ms if ms is not None]
    failed = len(poll_ms) - len(ok)
    lines = []
    if ok:
        lines.append(
            f"Response time: median {median(ok):.0f} ms, max {max(ok):.0f} ms"
            f" over the last {len(poll_ms)} polls"
        )
    if poll_ms:
        lines.append(f"Failed polls: {failed} of {len(poll_ms)}")
    if last_ok is not None:
        lines.append(f"Last success: {hhmm(last_ok)}")
    return lines


def render_executors(snapshot: HubSnapshot) -> FooterItem | None:
    """Render busy executors (against the capacity when set) and the queue.

    Returns:
        ``Jenkins unreachable`` (yellow) while the ``jenkins`` source fails,
        its tooltip the error and, with a value published before, the timing
        lines of the source's live poll history (failed polls of the outage
        included); ``Jenkins: not configured`` without credentials, else
        ``Jenkins: <busy> busy · queue <n>``, or
        ``Jenkins: <busy>/<capacity> busy · queue <n>`` with capacity
        configured, plus `` · <ms> ms`` when the latest poll has a response
        time; the tooltip gives the server's busy / total executors (online
        nodes, built-in node included), the queue, the capacity, the waiting
        build and the timing lines; ``None`` before the first poll.
    """
    state = snapshot.sources.get(JENKINS_SOURCE)
    last_ok = state.last_ok if state is not None else None
    fact = snapshot.global_facts.get(EXECUTORS)
    polls = fact.value.polls if fact is not None and fact.value is not None else None
    # Read once: the source swaps ``values`` on its own thread.
    poll_ms = polls.values if polls is not None else ()
    timing = _timing_lines(poll_ms, last_ok) if polls is not None else []
    if state is not None and state.last_error is not None:
        text = "Jenkins unreachable"
        if last_ok is not None:
            text += f" (last OK {hhmm(last_ok)})"
        return FooterItem(
            text, "\n".join([state.last_error, *timing]), Attention.YELLOW
        )
    if fact is None:
        return None
    if fact.value is None:
        return FooterItem("Jenkins: not configured")
    summary = fact.value.summary
    capacity = fact.value.capacity
    count = f"{summary.busy}/{capacity}" if capacity is not None else f"{summary.busy}"
    lines = [
        f"Server: {summary.busy}/{summary.total} executors on online nodes,"
        " built-in node included.",
        f"Queue: {summary.queued} items with build parameters (other queue"
        " items are not counted).",
    ]
    if capacity is not None:
        lines.append(
            f"Capacity: {capacity} builds at once"
            " (coordinator.executor_capacity in config.toml)."
        )
    if fact.value.waiting is not None:
        lines.append(
            f"executor job busy: build #{fact.value.waiting.number}"
            " waiting for an agent"
        )
    lines.extend(timing)
    text = f"Jenkins: {count} busy · queue {summary.queued}"
    latest = poll_ms[-1] if poll_ms else None
    if latest is not None:
        text += f" · {latest:.0f} ms"
    return FooterItem(text, "\n".join(lines), Attention.NONE)


def render_cpu(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the CPU load of the machine the hub runs on.

    Returns:
        ``CPU <n> %`` with ``CPU_TOOLTIP``; ``None`` without a ``CPU`` reading.
    """
    text = _cpu_text(snapshot)
    return FooterItem(text, CPU_TOOLTIP) if text is not None else None


def render_agents_offline(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the offline Jenkins agents (the built-in node is not counted).

    Returns:
        ``1 agent offline`` / ``<n> agents offline``, one tooltip line per
        agent with its reason; red when at least one agent is not marked
        temporarily offline by a user. ``None`` without an ``EXECUTORS``
        fact, while it carries an error, when Jenkins is not configured or
        no agent is offline.
    """
    fact = snapshot.global_facts.get(EXECUTORS)
    if fact is None or fact.error is not None or fact.value is None:
        return None
    nodes = fact.value.summary.offline_nodes
    if not nodes:
        return None
    text = "1 agent offline" if len(nodes) == 1 else f"{len(nodes)} agents offline"
    lines = []
    for node in nodes:
        line = f"{node.name}: {node.reason or 'no reason given'}"
        if node.temporarily:
            line += " (temporarily offline)"
        lines.append(line)
    attention = (
        Attention.RED if any(not n.temporarily for n in nodes) else Attention.NONE
    )
    return FooterItem(text, "\n".join(lines), attention)


EXECUTORS_SEGMENT = FooterSegment("executors", 45, render_executors, "centre")
AGENTS_OFFLINE_SEGMENT = FooterSegment(
    "agents_offline", 46, render_agents_offline, "centre"
)
CPU_SEGMENT = FooterSegment("cpu", 50, render_cpu, "right")
