"""Unit tests for mcp_coder.jenkins_tools.watch_output."""

from __future__ import annotations

import dataclasses

from mcp_coder.jenkins_tools import watch_output
from tests.jenkins_tools.test_watch import build


def test_list_option_shows_the_duration() -> None:
    finished = dataclasses.replace(build(8, "failure"), duration_ms=42 * 60_000)
    assert "42 min" in watch_output.list_line(finished)
    assert "min" not in watch_output.list_line(build(9, "running"))
