"""Tests for hub.core.footer.jenkins: ``executors`` and ``cpu``."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from mcp_coder.hub.core.footer.jenkins import (
    AGENTS_OFFLINE_SEGMENT,
    CPU_SEGMENT,
    EXECUTORS_SEGMENT,
    render_agents_offline,
    render_cpu,
    render_executors,
)
from mcp_coder.hub.core.model import Attention, Fact, FooterItem, PartKey, SourceState
from mcp_coder.hub.core.sources.cpu import CPU
from mcp_coder.hub.core.sources.jenkins import EXECUTORS, JenkinsExecutors
from mcp_coder.jenkins_operations.models import (
    BuildInfo,
    ExecutorSummary,
    OfflineNode,
)
from tests.hub.builders import NOW, make_snapshot

JOB = "A/Executor"
EARLIER = NOW - timedelta(minutes=30)


def _hhmm(when: datetime) -> str:
    return f"{when.astimezone():%H:%M}"


def _waiting_build() -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="A",
        job_name="Executor",
        number=42,
        status="running",
        timestamp=NOW - timedelta(minutes=1),
        duration_ms=None,
        url=f"https://jenkins/job/{JOB}/42/",
        display_name="#42",
    )


def _executors(
    busy: int = 2,
    total: int = 4,
    queued: int = 0,
    waiting: BuildInfo | None = None,
    capacity: int | None = None,
) -> Fact[JenkinsExecutors]:
    return Fact(
        JenkinsExecutors(ExecutorSummary(busy, total, queued), waiting, capacity),
        NOW,
    )


def _facts(**facts: Fact[Any]) -> dict[PartKey[Any], Fact[Any]]:
    keys: dict[str, PartKey[Any]] = {"executors": EXECUTORS, "cpu": CPU}
    return {keys[name]: fact for name, fact in facts.items()}


def _server_line(busy: int, total: int) -> str:
    return f"Server: {busy}/{total} executors on online nodes, built-in node included."


def _queue_line(n: int) -> str:
    return (
        f"Queue: {n} items with build parameters (other queue items are not counted)."
    )


CAPACITY_5_LINE = (
    "Capacity: 5 builds at once (coordinator.executor_capacity in config.toml)."
)


def test_executors_without_waiting_build_or_queue() -> None:
    snapshot = make_snapshot(global_facts=_facts(executors=_executors()))
    assert render_executors(snapshot) == FooterItem(
        "Jenkins: 2 busy · queue 0",
        f"{_server_line(2, 4)}\n{_queue_line(0)}",
        Attention.NONE,
    )


def test_executors_with_waiting_build_queue_and_cpu() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(
            executors=_executors(4, 4, 3, _waiting_build()), cpu=Fact(95.4, NOW)
        )
    )
    assert render_executors(snapshot) == FooterItem(
        "Jenkins: 4 busy · queue 3",
        "\n".join(
            [
                _server_line(4, 4),
                _queue_line(3),
                "executor job busy: build #42 waiting for an agent",
                "CPU 95 %",
            ]
        ),
        Attention.NONE,
    )


def test_executors_with_capacity() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=_executors(busy=6, total=7, capacity=5))
    )
    assert render_executors(snapshot) == FooterItem(
        "Jenkins: 6/5 busy · queue 0",
        "\n".join([_server_line(6, 7), _queue_line(0), CAPACITY_5_LINE]),
        Attention.NONE,
    )


def test_executors_idle_with_capacity() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=_executors(busy=0, total=7, capacity=5))
    )
    item = render_executors(snapshot)
    assert item is not None
    assert item.text == "Jenkins: 0/5 busy · queue 0"
    assert item.tooltip is not None
    assert item.tooltip.startswith(_server_line(0, 7))


def test_executors_not_configured() -> None:
    snapshot = make_snapshot(global_facts=_facts(executors=Fact(None, NOW)))
    assert render_executors(snapshot) == FooterItem("Jenkins: not configured")


def test_executors_unreachable_with_last_ok() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=Fact(None, NOW, "connection refused")),
        sources={
            "jenkins": SourceState(last_ok=EARLIER, last_error="connection refused")
        },
    )
    assert render_executors(snapshot) == FooterItem(
        f"Jenkins unreachable (last OK {_hhmm(EARLIER)})",
        "connection refused",
        Attention.YELLOW,
    )


def test_executors_unreachable_never_ok() -> None:
    snapshot = make_snapshot(sources={"jenkins": SourceState(last_error="timeout")})
    assert render_executors(snapshot) == FooterItem(
        "Jenkins unreachable", "timeout", Attention.YELLOW
    )


def test_executors_not_polled_yet_is_hidden() -> None:
    snapshot = make_snapshot(sources={"jenkins": SourceState()})
    assert render_executors(snapshot) is None


def test_cpu_text() -> None:
    snapshot = make_snapshot(global_facts=_facts(cpu=Fact(37.6, NOW)))
    assert render_cpu(snapshot) == FooterItem("CPU 38 %")


def test_cpu_without_fact_is_hidden() -> None:
    assert render_cpu(make_snapshot()) is None


def _offline(*nodes: OfflineNode) -> Fact[JenkinsExecutors]:
    return Fact(
        JenkinsExecutors(ExecutorSummary(1, 4, 0, offline_nodes=nodes), None, None),
        NOW,
    )


AGENT_DOWN = OfflineNode("agent-1", temporarily=False, reason="Connection lost")
AGENT_PAUSED = OfflineNode("agent-2", temporarily=True, reason="")


def test_agents_offline_without_fact_is_hidden() -> None:
    assert render_agents_offline(make_snapshot()) is None


def test_agents_offline_not_configured_is_hidden() -> None:
    snapshot = make_snapshot(global_facts=_facts(executors=Fact(None, NOW)))
    assert render_agents_offline(snapshot) is None


def test_agents_offline_errored_fact_is_hidden() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=Fact(None, NOW, "connection refused"))
    )
    assert render_agents_offline(snapshot) is None


def test_agents_offline_none_offline_is_hidden() -> None:
    snapshot = make_snapshot(global_facts=_facts(executors=_executors()))
    assert render_agents_offline(snapshot) is None


def test_agents_offline_one_down_is_red() -> None:
    snapshot = make_snapshot(global_facts=_facts(executors=_offline(AGENT_DOWN)))
    assert render_agents_offline(snapshot) == FooterItem(
        "1 agent offline", "agent-1: Connection lost", Attention.RED
    )


def test_agents_offline_only_temporarily_offline_is_not_red() -> None:
    snapshot = make_snapshot(global_facts=_facts(executors=_offline(AGENT_PAUSED)))
    assert render_agents_offline(snapshot) == FooterItem(
        "1 agent offline",
        "agent-2: no reason given (temporarily offline)",
        Attention.NONE,
    )


def test_agents_offline_plural() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=_offline(AGENT_PAUSED, AGENT_DOWN))
    )
    assert render_agents_offline(snapshot) == FooterItem(
        "2 agents offline",
        "agent-2: no reason given (temporarily offline)\nagent-1: Connection lost",
        Attention.RED,
    )


def test_segment_ids_and_order() -> None:
    assert (EXECUTORS_SEGMENT.id, EXECUTORS_SEGMENT.order) == ("executors", 45)
    assert (AGENTS_OFFLINE_SEGMENT.id, AGENTS_OFFLINE_SEGMENT.order) == (
        "agents_offline",
        46,
    )
    assert (CPU_SEGMENT.id, CPU_SEGMENT.order) == ("cpu", 50)
    assert (EXECUTORS_SEGMENT.zone, AGENTS_OFFLINE_SEGMENT.zone, CPU_SEGMENT.zone) == (
        "centre",
        "centre",
        "right",
    )
