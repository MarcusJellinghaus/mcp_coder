"""Tests for hub.core.sources.jenkins: log growth of running builds (``log_tail``)."""

from __future__ import annotations

import dataclasses
from datetime import timedelta
from pathlib import Path

from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.sources.jenkins import EXECUTORS, JenkinsPart
from mcp_coder.hub.core.sources.log_growth import CHECK_EVERY, QUIET_AFTER, LogTail
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from tests.hub.builders import NOW
from tests.hub.core.sources.jenkins_fakes import (
    JOB,
    KEY,
    Harness,
    make_build,
    make_ctx,
    make_harness,
)

NAME = "repo - #5 - implement"


def _running(number: int = 7, minutes_ago: int = 10) -> BuildInfo:
    """Return a running build with a display name of its own (has an agent)."""
    build = make_build(number, status="running", minutes_ago=minutes_ago)
    return dataclasses.replace(build, display_name=NAME)


def _part(result: SourceResult) -> JenkinsPart:
    value = result.facts[KEY].value
    assert isinstance(value, JenkinsPart)
    return value


def _tail(result: SourceResult) -> LogTail | None:
    return _part(result).log_tail


def _poll_after(h: Harness, delta: timedelta) -> SourceResult:
    h.clock.advance(delta)
    return h.source.poll(make_ctx())


def _poll_until(h: Harness, total: timedelta) -> SourceResult:
    """Poll each ``CHECK_EVERY`` until ``total`` has passed; return the last result."""
    result = h.source.poll(make_ctx())
    elapsed = timedelta()
    while elapsed < total:
        result = _poll_after(h, CHECK_EVERY)
        elapsed += CHECK_EVERY
    return result


def test_first_poll_reads_from_zero_and_is_not_quiet(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running()])
    h.client.progress[(JOB, 7)] = ("line 1\nline 2\n", 14)

    result = h.source.poll(make_ctx())

    assert h.client.progress_calls == [(JOB, 7, 0)]
    assert _tail(result) == LogTail(7, ("line 1", "line 2"), None)


def test_unchanged_size_becomes_quiet(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running()])
    h.client.progress[(JOB, 7)] = ("start\n", 6)

    result = _poll_until(h, QUIET_AFTER + CHECK_EVERY)

    tail = _tail(result)
    assert tail is not None
    assert tail.quiet_since == NOW


def test_growing_size_is_never_quiet(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running()])
    h.client.progress[(JOB, 7)] = ("a\n", 2)
    result = h.source.poll(make_ctx())
    size = 2
    for _ in range(15):
        size += 2
        h.client.progress[(JOB, 7)] = ("a\n", size)
        result = _poll_after(h, CHECK_EVERY)

    tail = _tail(result)
    assert tail is not None
    assert tail.quiet_since is None


def test_growth_after_quiet_clears_quiet_since(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running()])
    h.client.progress[(JOB, 7)] = ("a\n", 2)
    quiet = _poll_until(h, QUIET_AFTER + CHECK_EVERY)

    h.client.progress[(JOB, 7)] = ("b\n", 4)
    recovered = _poll_after(h, CHECK_EVERY)

    assert (tail := _tail(quiet)) is not None and tail.quiet_since is not None
    assert (tail := _tail(recovered)) is not None and tail.quiet_since is None


def test_one_read_from_zero_per_build(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running()])
    h.client.progress[(JOB, 7)] = ("a\n", 2)

    _poll_until(h, CHECK_EVERY * 4)

    starts = [start for _, _, start in h.client.progress_calls]
    assert starts.count(0) == 1
    assert len(starts) == 5


def test_waiting_build_is_not_read(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [make_build(7, status="running")])

    result = _poll_until(h, CHECK_EVERY * 2)

    assert h.client.progress_calls == []
    assert _part(result).running is not None
    assert _tail(result) is None


def test_only_the_newest_running_build_of_an_issue_is_read(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running(7, minutes_ago=30), _running(8)])
    h.client.progress[(JOB, 7)] = ("older\n", 6)
    h.client.progress[(JOB, 8)] = ("newest\n", 7)

    result = _poll_until(h, QUIET_AFTER + CHECK_EVERY)

    assert {number for _, number, _ in h.client.progress_calls} == {8}
    running = _part(result).running
    assert running is not None and running.number == 8
    tail = _tail(result)
    assert tail is not None
    assert tail.number == 8
    assert tail.quiet_since == NOW
    assert set(tail.lines) == {"newest"}


def test_finished_build_and_unknown_repo_are_not_read(tmp_path: Path) -> None:
    other = dataclasses.replace(
        make_build(8, status="running", label="other - #5 - implement"),
        display_name="other - #5 - implement",
    )
    h = make_harness(tmp_path, [make_build(7), other])

    _poll_until(h, CHECK_EVERY * 2)

    assert h.client.progress_calls == []


def test_progress_error_does_not_fail_the_source(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running()])
    h.client.progress[(JOB, 7)] = JenkinsError("boom")

    result = h.source.poll(make_ctx())

    assert isinstance(result.facts[KEY].value, JenkinsPart)
    assert result.global_facts[EXECUTORS].value is not None
    assert _tail(result) is None


def test_quiet_after_parameter(tmp_path: Path) -> None:
    h = make_harness(tmp_path, [_running()], quiet_after=timedelta(minutes=10))
    h.client.progress[(JOB, 7)] = ("a\n", 2)

    before = _poll_until(h, CHECK_EVERY)
    after = _poll_after(h, CHECK_EVERY)

    assert (tail := _tail(before)) is not None and tail.quiet_since is None
    assert (tail := _tail(after)) is not None and tail.quiet_since == NOW
