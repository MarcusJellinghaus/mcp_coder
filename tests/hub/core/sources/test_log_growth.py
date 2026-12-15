"""Tests of hub.core.sources.log_growth."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import cast

import pytest

from mcp_coder.hub.core.sources.log_growth import (
    CHECK_EVERY,
    FIRST_READ_TRIES,
    QUIET_AFTER,
    TAIL_LINES,
    TAIL_WIDTH,
    BuildKey,
    LogGrowth,
    LogTail,
)
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from tests.hub.builders import NOW
from tests.hub.core.sources.jenkins_fakes import JOB, make_build

Response = tuple[str, int, bool] | Exception

KEY_1: BuildKey = (JOB, 1)
KEY_2: BuildKey = (JOB, 2)


class FakeProgressClient:
    """Scripted ``get_console_progress`` responses per build, recording each call.

    A build in ``failing`` raises ``JenkinsError``; otherwise the next scripted
    response is returned, and without one the log has not grown.
    """

    def __init__(self) -> None:
        self.script: dict[BuildKey, list[Response]] = {}
        self.failing: set[BuildKey] = set()
        self.calls: list[tuple[str, int, int]] = []

    def get_console_progress(
        self, job_path: str, build_number: int, start: int
    ) -> tuple[str, int, bool]:
        """Record the call; return or raise the next scripted response."""
        self.calls.append((job_path, build_number, start))
        key = (job_path, build_number)
        if key in self.failing:
            raise JenkinsError(f"boom #{build_number}")
        queue = self.script.get(key)
        if not queue:
            return "", start, True
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def starts(self, key: BuildKey) -> list[int]:
        """Return the ``start`` offsets requested for ``key``, in order."""
        return [s for j, n, s in self.calls if (j, n) == key]


def running(number: int) -> BuildInfo:
    """Return a running build of ``JOB``."""
    return make_build(number, status="running")


def update(
    growth: LogGrowth,
    client: FakeProgressClient,
    at: datetime,
    builds: tuple[BuildInfo, ...] | None = None,
) -> dict[BuildKey, LogTail]:
    """Run one update with ``builds`` (default: build 1) at ``at``."""
    chosen = (running(1),) if builds is None else builds
    return growth.update(cast(JenkinsClient, client), chosen, at)


def checks(count: int, every: timedelta = CHECK_EVERY) -> list[datetime]:
    """Return ``count`` check times from ``NOW``, ``every`` apart."""
    return [NOW + every * i for i in range(count)]


def test_first_read_from_zero_then_from_returned_size() -> None:
    client = FakeProgressClient()
    client.script[KEY_1] = [("a\nb\n", 10, True), ("c\n", 15, True)]
    growth = LogGrowth()

    for at in checks(3):
        update(growth, client, at)

    assert client.starts(KEY_1) == [0, 10, 15]


def test_update_before_check_every_sends_no_request_but_returns_tails() -> None:
    client = FakeProgressClient()
    client.script[KEY_1] = [("a\nb\n", 10, True)]
    growth = LogGrowth()

    update(growth, client, NOW)
    tails = update(growth, client, NOW + CHECK_EVERY - timedelta(seconds=1))

    assert len(client.calls) == 1
    assert tails == {KEY_1: LogTail(1, ("a", "b"), None)}


def test_growing_log_is_never_quiet() -> None:
    client = FakeProgressClient()
    times = checks(16)
    client.script[KEY_1] = [("x\n", 10 * (i + 1), True) for i in range(len(times))]
    growth = LogGrowth()

    for at in times:
        tails = update(growth, client, at)
        assert tails[KEY_1].quiet_since is None


def test_unchanged_size_for_quiet_after_sets_quiet_since_to_last_growth() -> None:
    client = FakeProgressClient()
    client.script[KEY_1] = [("a\n", 10, True), ("b\n", 20, True)]
    growth = LogGrowth()
    grown_at = NOW + CHECK_EVERY

    update(growth, client, NOW)
    update(growth, client, grown_at)
    before = update(growth, client, grown_at + QUIET_AFTER - CHECK_EVERY)
    after = update(growth, client, grown_at + QUIET_AFTER)

    assert before[KEY_1].quiet_since is None
    assert after[KEY_1].quiet_since == grown_at


def test_custom_quiet_after_is_honoured() -> None:
    client = FakeProgressClient()
    client.script[KEY_1] = [("a\n", 10, True)]
    growth = LogGrowth(quiet_after=timedelta(minutes=10))

    update(growth, client, NOW)
    early = update(growth, client, NOW + CHECK_EVERY)
    late = update(growth, client, NOW + 2 * CHECK_EVERY)

    assert early[KEY_1].quiet_since is None
    assert late[KEY_1].quiet_since == NOW


def test_quiet_build_whose_size_changes_recovers() -> None:
    client = FakeProgressClient()
    growth = LogGrowth()
    update(growth, client, NOW)
    quiet = update(growth, client, NOW + QUIET_AFTER)
    client.script[KEY_1] = [("more\n", 50, True)]

    recovered = update(growth, client, NOW + QUIET_AFTER + CHECK_EVERY)

    assert quiet[KEY_1].quiet_since == NOW
    assert recovered[KEY_1].quiet_since is None


def test_tail_keeps_last_lines_across_increments_and_cuts_long_lines() -> None:
    client = FakeProgressClient()
    first = "".join(f"line {i}\n" for i in range(15))
    second = "".join(f"line {i}\n" for i in range(15, 24)) + "y" * 300 + "\n"
    client.script[KEY_1] = [(first, 100, True), (second, 200, True)]
    growth = LogGrowth()

    update(growth, client, NOW)
    tails = update(growth, client, NOW + CHECK_EVERY)

    lines = tails[KEY_1].lines
    assert len(lines) == TAIL_LINES
    assert lines[:-1] == tuple(f"line {i}" for i in range(5, 24))
    assert lines[-1] == "y" * TAIL_WIDTH


def test_error_keeps_offset_and_tail_logs_one_warning_and_reads_others(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = FakeProgressClient()
    client.script[KEY_1] = [("a\n", 10, True), JenkinsError("timeout")]
    client.script[KEY_2] = [("b\n", 5, True), ("c\n", 8, True)]
    growth = LogGrowth()
    builds = (running(1), running(2))
    update(growth, client, NOW, builds)

    with caplog.at_level(logging.WARNING):
        tails = update(growth, client, NOW + CHECK_EVERY, builds)
    update(growth, client, NOW + 2 * CHECK_EVERY, builds)

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert JOB in warnings[0].getMessage()
    assert "#1" in warnings[0].getMessage()
    assert "timeout" in warnings[0].getMessage()
    assert tails[KEY_1].lines == ("a",)
    assert tails[KEY_2].lines == ("b", "c")
    assert client.starts(KEY_1) == [0, 10, 10]
    assert client.starts(KEY_2) == [0, 5, 8]


def test_slipped_checks_judge_quiet_at_the_last_completed_check() -> None:
    client = FakeProgressClient()
    script: list[Response] = [("a\n", 10, True)]
    script += [("", 10, True)] * 11
    script.append(("b\n", 20, True))
    client.script[KEY_1] = script
    growth = LogGrowth()
    times = checks(13, CHECK_EVERY + timedelta(seconds=10))

    for at in times[:12]:
        tails = update(growth, client, at)
        assert tails[KEY_1].quiet_since is None
    not_due = update(growth, client, NOW + QUIET_AFTER)
    calls_not_due = len(client.calls)
    grown = update(growth, client, times[12])

    assert times[12] > NOW + QUIET_AFTER
    assert calls_not_due == 12
    assert not_due[KEY_1].quiet_since is None
    assert len(client.calls) == 13
    assert grown[KEY_1].quiet_since is None


def test_failing_checks_are_never_quiet_until_a_read_succeeds() -> None:
    client = FakeProgressClient()
    client.script[KEY_1] = [("a\n", 10, True)]
    growth = LogGrowth()
    update(growth, client, NOW)
    client.failing.add(KEY_1)

    for at in checks(15)[1:]:
        tails = update(growth, client, at)
        assert tails[KEY_1].quiet_since is None
        assert tails[KEY_1].lines == ("a",)
    client.failing.clear()
    recovered = update(growth, client, NOW + 15 * CHECK_EVERY)

    assert recovered[KEY_1].quiet_since == NOW
    assert client.starts(KEY_1) == [0] + [10] * 15


def test_failing_first_read_is_tried_first_read_tries_times_then_skipped() -> None:
    client = FakeProgressClient()
    client.failing.add(KEY_1)
    growth = LogGrowth()

    for at in checks(FIRST_READ_TRIES + 3):
        tails = update(growth, client, at)
        assert not tails

    assert client.starts(KEY_1) == [0] * FIRST_READ_TRIES


def test_failed_first_read_then_success_tracks_the_build() -> None:
    client = FakeProgressClient()
    client.script[KEY_1] = [JenkinsError("timeout"), ("a\n", 10, True)]
    growth = LogGrowth()

    first = update(growth, client, NOW)
    second = update(growth, client, NOW + CHECK_EVERY)
    update(growth, client, NOW + 2 * CHECK_EVERY)

    assert not first
    assert second == {KEY_1: LogTail(1, ("a",), None)}
    assert client.starts(KEY_1) == [0, 0, 10]


def test_build_no_longer_passed_is_dropped() -> None:
    client = FakeProgressClient()
    growth = LogGrowth()
    update(growth, client, NOW, (running(1), running(2)))

    tails = update(growth, client, NOW + timedelta(seconds=10), (running(2),))

    assert set(tails) == {KEY_2}
