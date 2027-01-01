"""Footer segments: Jenkins executors / queue, offline nodes, the CPU load.

Times are shown in local time. The CPU load is the hub machine's, not Jenkins'.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from statistics import median

from ....jenkins_operations.models import OfflineNode
from ..model import Attention, FooterItem, HubSnapshot, RepoName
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


def _offline_node(
    node: OfflineNode,
    repo_nodes: Sequence[tuple[RepoName, frozenset[str] | None]],
) -> tuple[bool, bool, str] | None:
    """Judge one offline node by the repos whose job ran on it.

    A node a repo needs is red, even when marked offline on purpose. While the
    node of some repo is not known, the node cannot be called unused, so only
    its being marked offline takes the colour away.

    Args:
        node: The offline node
        repo_nodes: Per repo the nodes its job ran on, ``None`` = not known

    Returns:
        ``(needed, red, tooltip block)``; ``None`` to hide the node: marked
        offline in Jenkins and known to be needed by no repo
    """
    needed = [repo for repo, nodes in repo_nodes if nodes and node.name in nodes]
    unknown = [repo for repo, nodes in repo_nodes if nodes is None]
    if not needed and not unknown and node.temporarily:
        return None
    red = bool(needed) or (bool(unknown) and not node.temporarily)
    lines = [
        f"{node.name} was taken offline in Jenkins."
        if node.temporarily
        else f"{node.name} is not connected to Jenkins."
    ]
    if node.reason:
        lines.append(f"Jenkins says: {node.reason}")
    if needed:
        count = "1 repo needs" if len(needed) == 1 else f"{len(needed)} repos need"
        lines.append(f"{count} it: {', '.join(needed)}")
        lines.append(
            "Bring it back online in Jenkins: Manage Jenkins → Nodes."
            if node.temporarily
            else "Start the agent program on that machine."
        )
    elif unknown:
        lines.append(f"Not known which node these repos use: {', '.join(unknown)}.")
    else:
        # Other Jenkins jobs may run on it, so deleting stays a question.
        lines.append("No repo in config.toml uses it.")
        lines.append("Not needed? Delete it in Jenkins: Manage Jenkins → Nodes.")
    return bool(needed), red, "\n".join(lines)


def render_agents_offline(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the offline Jenkins nodes (the built-in node is not counted).

    Returns:
        ``Jenkins node <name> offline`` / ``<n> Jenkins nodes offline``,
        counting the visible nodes only (see ``_offline_node``), one tooltip
        block per node with the needed ones first; red when any of them is
        red. ``None`` without an ``EXECUTORS`` fact, while it carries an
        error, when Jenkins is not configured or no node is visible.
    """
    fact = snapshot.global_facts.get(EXECUTORS)
    if fact is None or fact.error is not None or fact.value is None:
        return None
    visible = [
        (node.name, judged)
        for node in fact.value.summary.offline_nodes
        if (judged := _offline_node(node, fact.value.repo_nodes)) is not None
    ]
    if not visible:
        return None
    text = (
        f"Jenkins node {visible[0][0]} offline"
        if len(visible) == 1
        else f"{len(visible)} Jenkins nodes offline"
    )
    # Stable sort: needed nodes first, Jenkins order within each group.
    judged_nodes = sorted((j for _, j in visible), key=lambda j: not j[0])
    tooltip = "\n\n".join(block for _, _, block in judged_nodes)
    red = any(is_red for _, is_red, _ in judged_nodes)
    return FooterItem(text, tooltip, Attention.RED if red else Attention.NONE)


EXECUTORS_SEGMENT = FooterSegment("executors", 45, render_executors, "centre")
AGENTS_OFFLINE_SEGMENT = FooterSegment(
    "agents_offline", 46, render_agents_offline, "centre"
)
CPU_SEGMENT = FooterSegment("cpu", 50, render_cpu, "right")
