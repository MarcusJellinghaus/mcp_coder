"""Tests for hub.core.footer.jenkins: ``executors`` and ``cpu``."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.footer.jenkins import (
    AGENTS_OFFLINE_SEGMENT,
    CPU_SEGMENT,
    CPU_TOOLTIP,
    EXECUTORS_SEGMENT,
    render_agents_offline,
    render_cpu,
    render_executors,
)
from mcp_coder.hub.core.model import (
    Attention,
    Fact,
    FooterItem,
    PartKey,
    RepoName,
    SourceState,
)
from mcp_coder.hub.core.sources.cpu import CPU
from mcp_coder.hub.core.sources.jenkins import (
    EXECUTORS,
    JenkinsExecutors,
    PollHistory,
)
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


def test_executors_with_waiting_build_queue_and_no_cpu_line() -> None:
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
            ]
        ),
        Attention.NONE,
    )


def _history(*values: float | None) -> PollHistory:
    history = PollHistory()
    for ms in values:
        history.append(ms)
    return history


def _timed(history: PollHistory) -> Fact[JenkinsExecutors]:
    return Fact(JenkinsExecutors(ExecutorSummary(2, 4, 1), None, 4, polls=history), NOW)


def test_executors_reachable_shows_latest_response_time() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=_timed(_history(45.0)), cpu=Fact(10.0, NOW)),
        sources={"jenkins": SourceState(last_ok=EARLIER)},
    )
    item = render_executors(snapshot)
    assert item is not None
    assert item.text == "Jenkins: 2/4 busy · queue 1 · 45 ms"
    assert item.tooltip is not None
    lines = item.tooltip.split("\n")
    assert not any("CPU" in line for line in lines)
    assert lines[-3:] == [
        "Response time: median 45 ms, max 45 ms over the last 1 polls",
        "Failed polls: 0 of 1",
        f"Last success: {_hhmm(EARLIER)}",
    ]


def test_executors_two_successes_one_failure() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=_timed(_history(40.0, None, 60.0))),
        sources={"jenkins": SourceState(last_ok=EARLIER)},
    )
    item = render_executors(snapshot)
    assert item is not None
    assert item.text.endswith("· 60 ms")
    assert item.tooltip is not None
    assert item.tooltip.split("\n")[-3:] == [
        "Response time: median 50 ms, max 60 ms over the last 3 polls",
        "Failed polls: 1 of 3",
        f"Last success: {_hhmm(EARLIER)}",
    ]


def test_executors_latest_poll_failed_has_no_time_in_text() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=_timed(_history(40.0, None)))
    )
    item = render_executors(snapshot)
    assert item is not None
    assert item.text == "Jenkins: 2/4 busy · queue 1"


def test_executors_unreachable_with_value_appends_timing_lines() -> None:
    snapshot = make_snapshot(
        global_facts=_facts(executors=_timed(_history(45.0, None))),
        sources={"jenkins": SourceState(last_ok=EARLIER, last_error="timeout")},
    )
    assert render_executors(snapshot) == FooterItem(
        f"Jenkins unreachable (last OK {_hhmm(EARLIER)})",
        "\n".join(
            [
                "timeout",
                "Response time: median 45 ms, max 45 ms over the last 2 polls",
                "Failed polls: 1 of 2",
                f"Last success: {_hhmm(EARLIER)}",
            ]
        ),
        Attention.YELLOW,
    )


def test_executors_outage_counts_failed_polls_of_the_live_history() -> None:
    history = _history(45.0)
    snapshot = make_snapshot(
        global_facts=_facts(executors=_timed(history)),
        sources={"jenkins": SourceState(last_ok=EARLIER, last_error="refused")},
    )
    for _ in range(3):
        history.append(None)
    item = render_executors(snapshot)
    assert item is not None
    assert item.tooltip == "\n".join(
        [
            "refused",
            "Response time: median 45 ms, max 45 ms over the last 4 polls",
            "Failed polls: 3 of 4",
            f"Last success: {_hhmm(EARLIER)}",
        ]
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
    assert render_cpu(snapshot) == FooterItem("CPU 38 %", CPU_TOOLTIP)


def test_cpu_without_fact_is_hidden() -> None:
    assert render_cpu(make_snapshot()) is None


RepoNodes = tuple[tuple[RepoName, frozenset[str] | None], ...]


def _offline(*nodes: OfflineNode, repo_nodes: RepoNodes = ()) -> Fact[JenkinsExecutors]:
    return Fact(
        JenkinsExecutors(
            ExecutorSummary(1, 4, 0, offline_nodes=nodes),
            None,
            None,
            repo_nodes=repo_nodes,
        ),
        NOW,
    )


def _repos(**repos: set[str] | None) -> RepoNodes:
    return tuple(
        (RepoName(name), None if nodes is None else frozenset(nodes))
        for name, nodes in repos.items()
    )


def _render(*nodes: OfflineNode, repo_nodes: RepoNodes = ()) -> FooterItem | None:
    fact = _offline(*nodes, repo_nodes=repo_nodes)
    return render_agents_offline(make_snapshot(global_facts=_facts(executors=fact)))


NEEDED = _repos(a={"agent"})
UNKNOWN = _repos(a=None, b={"other"}, c=None)
UNUSED = _repos(a={"other"}, b=set())

NOT_CONNECTED = "agent is not connected to Jenkins."
TAKEN_OFFLINE = "agent was taken offline in Jenkins."
START_ADVICE = "Start the agent program on that machine."
ONLINE_ADVICE = "Bring it back online in Jenkins: Manage Jenkins → Nodes."
UNKNOWN_LINE = "Not known which node these repos use: a, c."
UNUSED_LINES = (
    "No repo in config.toml uses it.\n"
    "Not needed? Delete it in Jenkins: Manage Jenkins → Nodes."
)


@pytest.mark.parametrize(
    ("repo_nodes", "temporarily", "attention", "tooltip"),
    [
        pytest.param(
            NEEDED,
            False,
            Attention.RED,
            f"{NOT_CONNECTED}\n1 repo needs it: a\n{START_ADVICE}",
            id="needed",
        ),
        pytest.param(
            NEEDED,
            True,
            Attention.RED,
            f"{TAKEN_OFFLINE}\n1 repo needs it: a\n{ONLINE_ADVICE}",
            id="needed-marked-offline",
        ),
        pytest.param(
            UNKNOWN,
            False,
            Attention.RED,
            f"{NOT_CONNECTED}\n{UNKNOWN_LINE}",
            id="unknown",
        ),
        pytest.param(
            UNKNOWN,
            True,
            Attention.NONE,
            f"{TAKEN_OFFLINE}\n{UNKNOWN_LINE}",
            id="unknown-marked-offline",
        ),
        pytest.param(
            UNUSED,
            False,
            Attention.NONE,
            f"{NOT_CONNECTED}\n{UNUSED_LINES}",
            id="unused",
        ),
        pytest.param(
            (),
            False,
            Attention.NONE,
            f"{NOT_CONNECTED}\n{UNUSED_LINES}",
            id="no-repos",
        ),
    ],
)
def test_agents_offline_colour_and_tooltip(
    repo_nodes: RepoNodes, temporarily: bool, attention: Attention, tooltip: str
) -> None:
    node = OfflineNode("agent", temporarily=temporarily, reason="")
    assert _render(node, repo_nodes=repo_nodes) == FooterItem(
        "Jenkins node agent offline", tooltip, attention
    )


@pytest.mark.parametrize("repo_nodes", [UNUSED, ()])
def test_agents_offline_unused_and_marked_offline_is_hidden(
    repo_nodes: RepoNodes,
) -> None:
    node = OfflineNode("agent", temporarily=True, reason="maintenance")
    assert _render(node, repo_nodes=repo_nodes) is None


def test_agents_offline_reason_is_the_second_line() -> None:
    node = OfflineNode("agent", temporarily=True, reason="Disconnected by admin")
    item = _render(node, repo_nodes=NEEDED)
    assert item is not None
    assert item.tooltip == (
        f"{TAKEN_OFFLINE}\nJenkins says: Disconnected by admin\n"
        f"1 repo needs it: a\n{ONLINE_ADVICE}"
    )


def test_agents_offline_lists_every_repo_that_needs_the_node() -> None:
    names = [f"repo-{i}" for i in range(20)]
    repo_nodes = _repos(unread=None, **{name: {"agent", "other"} for name in names})
    node = OfflineNode("agent", temporarily=False, reason="")
    item = _render(node, repo_nodes=repo_nodes)
    assert item is not None
    assert item.tooltip == (
        f"{NOT_CONNECTED}\n20 repos need it: {', '.join(names)}\n{START_ADVICE}"
    )


def test_agents_offline_needed_blocks_come_first() -> None:
    unused = OfflineNode("spare", temporarily=False, reason="")
    first = OfflineNode("linux", temporarily=True, reason="")
    second = OfflineNode("windows", temporarily=False, reason="")
    item = _render(unused, first, second, repo_nodes=_repos(a={"linux", "windows"}))
    assert item == FooterItem(
        "3 Jenkins nodes offline",
        "\n\n".join(
            [
                f"linux was taken offline in Jenkins.\n1 repo needs it: a\n"
                f"{ONLINE_ADVICE}",
                f"windows is not connected to Jenkins.\n1 repo needs it: a\n"
                f"{START_ADVICE}",
                f"spare is not connected to Jenkins.\n{UNUSED_LINES}",
            ]
        ),
        Attention.RED,
    )


def test_agents_offline_hidden_nodes_are_not_counted() -> None:
    hidden = OfflineNode("spare", temporarily=True, reason="")
    shown = OfflineNode("agent", temporarily=False, reason="")
    assert _render(hidden, shown, repo_nodes=UNUSED) == FooterItem(
        "Jenkins node agent offline",
        f"{NOT_CONNECTED}\n{UNUSED_LINES}",
        Attention.NONE,
    )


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
