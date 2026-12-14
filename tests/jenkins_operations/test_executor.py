"""Tests for the Executor job conventions and find_waiting_build."""

import dataclasses
import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import executor
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.executor import (
    BuildName,
    build_jenkins_label,
    find_waiting_build,
    is_unnamed,
    parse_build,
    parse_build_name,
)
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.utils.log_utils import OUTPUT

JOB_PATH = "Windows-Agents/Executor"
LOGGER_NAME = "mcp_coder.jenkins_operations.executor"


def test_build_jenkins_label() -> None:
    assert (
        build_jenkins_label("mcp_coder", "#12", "implement")
        == "mcp_coder - #12 - implement"
    )


@pytest.mark.parametrize(
    ("display_name", "number", "expected"),
    [
        ("", 5, True),
        ("#5", 5, True),
        ("#4", 5, False),
        ("x - #1 - plan - #5", 5, False),
    ],
)
def test_is_unnamed(display_name: str, number: int, expected: bool) -> None:
    assert is_unnamed(display_name, number) is expected


def _build(number: int, display_name: str, minutes_ago: float) -> BuildInfo:
    return BuildInfo(
        job_path=JOB_PATH,
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status="running",
        timestamp=datetime.now(UTC) - timedelta(minutes=minutes_ago),
        duration_ms=None,
        url=f"https://jenkins.example.com/job/Windows-Agents/job/Executor/{number}/",
        display_name=display_name,
    )


def _client(builds: list[BuildInfo]) -> MagicMock:
    client = MagicMock()
    client.get_recent_builds.return_value = builds
    return client


def _records(caplog: pytest.LogCaptureFixture, level: int) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == LOGGER_NAME and r.levelno == level]


def test_no_running_builds_returns_none() -> None:
    client = _client([])

    assert find_waiting_build(client, JOB_PATH) is None
    client.get_recent_builds.assert_called_once_with(
        path=JOB_PATH, statuses=["running"]
    )


def test_all_renamed_returns_none_without_info(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = _client(
        [
            _build(12, "mcp_coder - #12 - implement", 5),
            _build(11, "mcp_coder - #11 - create-plan", 10),
        ]
    )

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        assert find_waiting_build(client, JOB_PATH) is None

    assert not _records(caplog, logging.INFO)
    assert not _records(caplog, OUTPUT)


def test_unnamed_build_is_returned_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    waiting = _build(42, "#42", 2)
    client = _client([_build(43, "mcp_coder - #7 - implement", 1), waiting])

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        assert find_waiting_build(client, JOB_PATH) == waiting

    outputs = _records(caplog, OUTPUT)
    assert len(outputs) == 1
    assert "#42" in outputs[0].getMessage()
    assert JOB_PATH in outputs[0].getMessage()


def test_empty_display_name_counts_as_waiting() -> None:
    waiting = _build(42, "", 2)
    client = _client([waiting])

    assert find_waiting_build(client, JOB_PATH) == waiting


def test_oldest_waiting_build_is_returned() -> None:
    newer = _build(45, "#45", 1)
    older = _build(44, "#44", 3)
    client = _client([newer, older])

    assert find_waiting_build(client, JOB_PATH) == older


def test_warning_for_build_unnamed_over_60_minutes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = _client([_build(42, "#42", 61)])

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        find_waiting_build(client, JOB_PATH)

    warnings = _records(caplog, logging.WARNING)
    assert len(warnings) == 1
    message = warnings[0].getMessage()
    assert "still unnamed after" in message
    assert "manual build without LABEL" in message
    assert not _records(caplog, logging.ERROR)


def test_no_warning_for_build_unnamed_under_60_minutes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = _client([_build(42, "#42", 59)])

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        find_waiting_build(client, JOB_PATH)

    assert not _records(caplog, logging.WARNING)
    assert not _records(caplog, logging.ERROR)


def test_jenkins_error_propagates() -> None:
    client = MagicMock()
    error = JenkinsError("boom")
    client.get_recent_builds.side_effect = error

    with pytest.raises(JenkinsError) as exc_info:
        find_waiting_build(client, JOB_PATH)

    assert exc_info.value is error


def test_build_name_pattern_is_unchanged() -> None:
    assert executor.BUILD_NAME.pattern == r" - #(?P<issue>\d+) - (?P<step>.+) - #\d+$"


def test_group_name_pattern_is_unchanged() -> None:
    assert (
        executor.GROUP_NAME.pattern == r"^(?P<repo>.+?) - #(?P<issue>\d+) - .+ - #\d+$"
    )


@pytest.mark.parametrize(
    ("repo", "expected"),
    [("repo", "^repo - #43 - "), (None, " - #43 - "), ("a.b", r"^a\.b - #43 - ")],
)
def test_issue_pattern_text_is_unchanged(repo: str | None, expected: str) -> None:
    assert executor.issue_pattern(43, repo).pattern == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("mcp_coder - #12 - implement", BuildName("mcp_coder", 12, "implement")),
        (
            "mcp_coder - #12 - implement - #345",
            BuildName("mcp_coder", 12, "implement"),
        ),
        (
            "mcp_coder - #1419 - review-plan - #3174",
            BuildName("mcp_coder", 1419, "review-plan"),
        ),
        (build_jenkins_label("r", "#5", "create-pr"), BuildName("r", 5, "create-pr")),
        ("mcp_coder - 1567-some-branch - test", None),
        ("mcp_coder - 1567-some-branch - test - #9", None),
        ("#12", None),
        ("", None),
    ],
)
def test_parse_build_name(text: str, expected: BuildName | None) -> None:
    assert parse_build_name(text) == expected


@pytest.mark.parametrize(
    ("label", "display_name", "expected"),
    [
        ("repo - #1 - implement", "#7", BuildName("repo", 1, "implement")),
        (None, "repo - #2 - plan - #8", BuildName("repo", 2, "plan")),
        (None, "repo - main - test", None),
        (None, "#9", None),
    ],
)
def test_parse_build(
    label: str | None, display_name: str, expected: BuildName | None
) -> None:
    build = dataclasses.replace(
        _build(7, "#7", 1), label=label, display_name=display_name
    )
    assert parse_build(build) == expected
