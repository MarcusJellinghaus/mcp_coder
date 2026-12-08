"""Unit tests for the watcher's epic mode across polls (client, reads and clock faked).

The build baseline after a pattern change, and the timer of an entry's timeout.
"""

from __future__ import annotations

import dataclasses
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo, JenkinsClient
from tests.jenkins_tools.test_watch import client_listing
from tests.jenkins_tools.test_watch_epic_mode import (
    IMPL,
    cache,
    lines_with,
    run_epic,
    sub,
)
from tests.jenkins_tools.test_watch_list import list_clock


def test_a_new_failing_build_of_a_watched_entry_after_a_pattern_change_is_a_problem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    # 11 becomes a sub-issue at the 2-min read: the pattern changes there. 10's
    # build #7 starts after that poll's listing and has failed by the next one.
    failed = dataclasses.replace(
        sub(10, 7, "failure"), timestamp=clock.utc() + timedelta(seconds=150)
    )
    client = MagicMock(spec=JenkinsClient)

    def listing(**kwargs: Any) -> list[BuildInfo]:
        pattern = kwargs["name_pattern"]
        builds = [failed] if clock.now >= 180 else []
        return [b for b in builds if pattern is None or pattern.search(b.display_name)]

    client.get_recent_builds.side_effect = listing
    client.get_console_output.return_value = ""
    caches = [cache((10, IMPL)), cache((10, IMPL), (11, IMPL))]
    result, _ = run_epic(client, tmp_path, clock, caches, polls=4)
    assert result is None
    first_under_new = next(
        c
        for c in client.get_recent_builds.call_args_list
        if c.kwargs["name_pattern"].search(sub(11, 1, "running").display_name)
    )
    assert first_under_new.kwargs["name_pattern"].search(failed.display_name)
    out = capsys.readouterr().out
    assert len(lines_with(out, "EVENT: problem 10; listed ")) == 1


def test_after_a_stuck_timeout_the_waiting_check_waits_for_the_timer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    calls: list[float] = []

    def waiting(_client: JenkinsClient) -> bool:
        calls.append(clock.now)
        return False

    # No section: the bot label times out after IDLE_MINUTES (10) without a build.
    result, _ = run_epic(
        client_listing([]),
        tmp_path,
        clock,
        [cache((10, IMPL))],
        polls=25,
        prefix=None,
        waiting=waiting,
    )
    assert result is None
    assert calls == [600, 1200]
    out = capsys.readouterr().out
    assert len(lines_with(out, "EVENT: stuck 10")) == 1
    assert "RESULT:" not in out
