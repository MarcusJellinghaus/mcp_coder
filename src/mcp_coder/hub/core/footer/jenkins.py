"""Footer segments: Jenkins executors / queue and the machine's CPU load.

Times are shown in local time.
"""

from __future__ import annotations

from ..model import Attention, FooterItem, HubSnapshot
from ..sources.cpu import CPU
from ..sources.jenkins import EXECUTORS
from ..sources.jenkins import SOURCE_NAME as JENKINS_SOURCE
from .base import FooterSegment, hhmm


def _cpu_text(snapshot: HubSnapshot) -> str | None:
    """Return ``CPU <n> %``; ``None`` without a ``CPU`` reading."""
    fact = snapshot.global_facts.get(CPU)
    if fact is None or fact.value is None:
        return None
    return f"CPU {fact.value:.0f} %"


def render_executors(snapshot: HubSnapshot) -> FooterItem | None:
    """Render busy executors (against the capacity when set) and the queue.

    Returns:
        ``Jenkins unreachable`` (yellow, the error as tooltip) while the
        ``jenkins`` source fails, ``Jenkins: not configured`` without
        credentials, else ``Jenkins: <busy> busy · queue <n>``, or
        ``Jenkins: <busy>/<capacity> busy · queue <n>`` with capacity
        configured; the tooltip gives the server's busy / total executors
        (online nodes, built-in node included), the queue, the capacity, the
        waiting build and the CPU load; ``None`` before the first poll.
    """
    state = snapshot.sources.get(JENKINS_SOURCE)
    if state is not None and state.last_error is not None:
        text = "Jenkins unreachable"
        if state.last_ok is not None:
            text += f" (last OK {hhmm(state.last_ok)})"
        return FooterItem(text, state.last_error, Attention.YELLOW)
    fact = snapshot.global_facts.get(EXECUTORS)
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
    cpu = _cpu_text(snapshot)
    if cpu is not None:
        lines.append(cpu)
    return FooterItem(
        f"Jenkins: {count} busy · queue {summary.queued}",
        "\n".join(lines),
        Attention.NONE,
    )


def render_cpu(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the CPU load.

    Returns:
        ``CPU <n> %``; ``None`` without a ``CPU`` reading.
    """
    text = _cpu_text(snapshot)
    return FooterItem(text) if text is not None else None


EXECUTORS_SEGMENT = FooterSegment("executors", 45, render_executors, "centre")
CPU_SEGMENT = FooterSegment("cpu", 50, render_cpu, "right")
