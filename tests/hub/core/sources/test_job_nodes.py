"""Tests for hub.core.sources.job_nodes: log parsing and the per-path lookup."""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest

from mcp_coder.hub.core.sources.job_nodes import JobNodes, parse_nodes
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from tests.hub.builders import NOW

JOB = "Windows-Agents/Executor"
OTHER = "Linux/Executor"


def _log(*nodes: str) -> str:
    """Return a Pipeline console log running on ``nodes``."""
    lines = [f"Running on {node} in /var/jenkins/workspace/job" for node in nodes]
    return "\n".join(["Started by user", *lines, "Finished: SUCCESS", ""])


def _build(
    number: int,
    *,
    status: str = "success",
    named: bool = True,
    minutes_ago: int = 10,
    job_path: str = JOB,
) -> BuildInfo:
    folder, _, job_name = job_path.rpartition("/")
    return BuildInfo(
        job_path=job_path,
        folder=folder,
        job_name=job_name,
        number=number,
        status=status,
        timestamp=NOW - timedelta(minutes=minutes_ago),
        duration_ms=None if status == "running" else 1000,
        url=f"https://jenkins/job/{job_path}/{number}/",
        display_name=f"repo - #5 - plan - #{number}" if named else f"#{number}",
    )


class Logs:
    """Scripted console logs, recording each fetch."""

    def __init__(self) -> None:
        self.logs: dict[tuple[str, int], str | Exception] = {}
        self.fetched: list[tuple[str, int]] = []

    def __call__(self, job_path: str, number: int) -> str:
        self.fetched.append((job_path, number))
        log = self.logs[(job_path, number)]
        if isinstance(log, Exception):
            raise log
        return log


@pytest.mark.parametrize(
    ("log", "expected"),
    [
        (_log("agent-1"), {"agent-1"}),
        (_log("agent-1", "Linux agent", "agent-1"), {"agent-1", "Linux agent"}),
        (_log("Jenkins"), set()),
        (_log("the built-in node"), set()),
        (_log("Jenkins", "agent-1"), {"agent-1"}),
        ("Running on agent-1 in C:\\Jenkins\\workspace\\job\n", {"agent-1"}),
        ("Running on agent-1 in \\\\server\\share\\job\n", {"agent-1"}),
        ("[2026-01-01T10:00:00.000Z] Running on agent-1 in /ws\n", {"agent-1"}),
        ("10:00:00  Running on agent-1 in /ws\n", {"agent-1"}),
        ("Started\r\nRunning on agent-1 in /ws\r\nDone\r\n", {"agent-1"}),
    ],
    ids=[
        "one-node",
        "several-nodes",
        "built-in-jenkins",
        "built-in-node",
        "built-in-and-agent",
        "windows-path",
        "unc-path",
        "iso-timestamp",
        "time-timestamp",
        "crlf",
    ],
)
def test_parse_nodes(log: str, expected: set[str]) -> None:
    assert parse_nodes(log) == frozenset(expected)


@pytest.mark.parametrize(
    "log",
    [
        "Started by user\nBuilding in workspace /var/jenkins/ws\n",
        " * Running on http://127.0.0.1:5000\n",
        "Running on http://127.0.0.1:5000/\n",
        "Running on port 8080 in debug mode\n",
        "",
    ],
    ids=["freestyle", "flask", "url", "no-path", "empty"],
)
def test_parse_nodes_without_node_line(log: str) -> None:
    assert parse_nodes(log) is None


def test_newest_named_finished_build_is_read() -> None:
    logs = Logs()
    logs.logs[(JOB, 2)] = _log("agent-1")
    builds = [
        _build(1, minutes_ago=30),
        _build(2, minutes_ago=20),
        _build(3, status="running", minutes_ago=5),
        _build(4, named=False, minutes_ago=1),
    ]

    known = JobNodes().update(builds, [JOB], logs)

    assert known == {JOB: frozenset({"agent-1"})}
    assert logs.fetched == [(JOB, 2)]


def test_each_path_has_its_own_nodes() -> None:
    logs = Logs()
    logs.logs[(JOB, 1)] = _log("agent-1")
    logs.logs[(OTHER, 1)] = _log("Jenkins")

    known = JobNodes().update(
        [_build(1), _build(1, job_path=OTHER)], [JOB, OTHER, "No/Builds"], logs
    )

    assert known == {JOB: frozenset({"agent-1"}), OTHER: frozenset()}


def test_same_number_is_not_fetched_again() -> None:
    logs = Logs()
    logs.logs[(JOB, 1)] = _log("agent-1")
    job_nodes = JobNodes()

    job_nodes.update([_build(1)], [JOB], logs)
    known = job_nodes.update([_build(1)], [JOB], logs)

    assert known == {JOB: frozenset({"agent-1"})}
    assert logs.fetched == [(JOB, 1)]


@pytest.mark.parametrize(
    "unreadable",
    [JenkinsError("Failed to read the log: 404"), "Started by user\n"],
    ids=["jenkins-error", "no-node-line"],
)
def test_unreadable_build_keeps_the_previous_nodes(
    unreadable: str | Exception, caplog: pytest.LogCaptureFixture
) -> None:
    logs = Logs()
    logs.logs[(JOB, 1)] = _log("agent-1")
    logs.logs[(JOB, 2)] = unreadable
    job_nodes = JobNodes()
    job_nodes.update([_build(1, minutes_ago=30)], [JOB], logs)

    with caplog.at_level(logging.WARNING):
        job_nodes.update([_build(2)], [JOB], logs)
        known = job_nodes.update([_build(2)], [JOB], logs)

    assert known == {JOB: frozenset({"agent-1"})}
    assert logs.fetched == [(JOB, 1), (JOB, 2)]
    assert len(caplog.records) == int(isinstance(unreadable, Exception))


def test_newer_build_replaces_the_nodes() -> None:
    logs = Logs()
    logs.logs[(JOB, 1)] = _log("agent-1")
    logs.logs[(JOB, 2)] = _log("agent-2")
    job_nodes = JobNodes()
    job_nodes.update([_build(1, minutes_ago=30)], [JOB], logs)

    known = job_nodes.update([_build(2)], [JOB], logs)

    assert known == {JOB: frozenset({"agent-2"})}


def test_unrequested_path_is_absent_and_remembered() -> None:
    logs = Logs()
    logs.logs[(JOB, 1)] = _log("agent-1")
    job_nodes = JobNodes()
    job_nodes.update([_build(1)], [JOB], logs)

    assert job_nodes.update([_build(1)], [], logs) == {}
    assert job_nodes.update([], [JOB], logs) == {JOB: frozenset({"agent-1"})}
    assert logs.fetched == [(JOB, 1)]
