"""Unit tests for tools/jenkins_watch_labels.py (JenkinsClient faked)."""

from __future__ import annotations

import importlib
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.utils.jenkins_operations import JenkinsError

_TOOL_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))

labels = importlib.import_module("jenkins_watch_labels")

FAILING_LOG = "2026-11-26 18:04:00 - ERROR - LLM timed out\nFinished: FAILURE"

# Shape of an Executor log: the script source echoes the markers, then they run.
EXECUTOR_LOG = "\r\n".join(
    [
        "echo command execution  =====================================",  # 1
        "echo archive after execution =======================================",  # 2
        "2026-11-26 18:00:00 - ERROR - before the section",  # 3
        "C:\\env>echo command execution  ===================================== ",  # 4
        "",  # 5
        "command execution  =====================================",  # 6
        "2026-11-26 18:04:00 - ERROR - LLM timed out",  # 7
        "C:\\env>echo archive after execution ======================================= ",  # 8
        "",  # 9
        "archive after execution =======================================",  # 10
        "2026-11-26 18:04:00 - ERROR - LLM timed out",  # 11: Text Finder echo
        "Finished: FAILURE",  # 12
    ]
)

SAVED_AT = datetime(2026, 11, 26, 19, 4, 8)

LABEL_CHANGE_LINE = (
    "x - INFO - Successfully updated issue #43 label: "
    "status-06:implementing → status-07:code-review"
)


def test_scan_log_finds_errors_warnings_and_deciding_lines() -> None:
    log = "\n".join(
        [
            "2026-11-26 18:03:00 - INFO - starting",
            "2026-11-26 18:03:01 - WARNING - format_code is ignored",
            "Traceback (most recent call last):",
            "2026-11-26 18:04:00 - ERROR - LLM timed out",
            "Successfully updated issue #43 label: status-04:plan-review",
            "Finished: SUCCESS",
        ]
    )
    assert [(m.kind, m.line_number) for m in labels.scan_log(log)] == [
        ("warning", 2),
        ("error", 3),
        ("error", 4),
        ("decision", 5),
        ("decision", 6),
    ]


def test_scan_log_ignores_ordinary_lines() -> None:
    assert labels.scan_log("- INFO - all good\nno error here") == []


def test_scan_log_ignores_jenkins_text_finder_lines() -> None:
    log = (
        "[Text Finder] Finished searching for pattern ' - ERROR - ' in console output."
    )
    assert labels.scan_log(log) == []


def test_command_section_uses_the_run_time_markers() -> None:
    assert labels.command_section(EXECUTOR_LOG) == (6, 10)


def test_command_section_runs_to_the_end_without_an_end_marker() -> None:
    log = "start\ncommand execution  =====\nstill running"
    assert labels.command_section(log) == (2, 3)


def test_command_section_is_none_without_a_start_marker() -> None:
    assert labels.command_section("Finished: FAILURE") is None


def test_scan_log_limits_to_a_line_range() -> None:
    matches = labels.scan_log(EXECUTOR_LOG, first=6, last=10)
    assert [m.line_number for m in matches] == [7]


def test_inspect_scans_the_command_section_and_keeps_line_endings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = EXECUTOR_LOG
    labels.inspect_log(
        client,
        "Windows-Agents/Executor",
        1,
        tmp_path,
        "repo - #43 - implement - #1",
        SAVED_AT,
    )
    saved = tmp_path / "jenkins_log_43_implement_1_2026-11-26_19-04-08.txt"
    assert saved.read_bytes() == EXECUTOR_LOG.encode("utf-8")
    out = capsys.readouterr().out
    assert "command section: lines 6-10" in out
    assert "error 1, decision 0, warning 0" in out


def test_inspect_scans_everything_without_a_command_section(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = FAILING_LOG
    labels.inspect_log(client, "Windows-Agents/Executor", 1, tmp_path)
    out = capsys.readouterr().out
    assert "no command section" in out
    assert "error 1, decision 1, warning 0" in out


@pytest.mark.parametrize(
    ("display_name", "expected"),
    [
        (
            "claude-mode-gate - #43 - implement - #3174",
            "jenkins_log_43_implement_3174_2026-11-26_19-04-08.txt",
        ),
        (
            "mcp_coder - #1419 - review-plan - #3174",
            "jenkins_log_1419_review-plan_3174_2026-11-26_19-04-08.txt",
        ),
        ("#3174", "jenkins_log_3174_2026-11-26_19-04-08.txt"),
        ("", "jenkins_log_3174_2026-11-26_19-04-08.txt"),
    ],
)
def test_log_filename(display_name: str, expected: str) -> None:
    assert labels.log_filename(3174, display_name, SAVED_AT) == expected


LONG_ERROR = (
    "2026-11-26 18:19:34 - ERROR - Error: LLM modified files: ['" + "x" * 250 + "']"
)
LONG_WARNING = "2026-11-26 18:19:34 - WARNING - " + "w" * 250


def test_inspect_prints_error_lines_in_full_and_shortens_warnings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = f"{LONG_ERROR}\n{LONG_WARNING}"
    labels.inspect_log(client, "Windows-Agents/Executor", 1, tmp_path)
    out = capsys.readouterr().out
    assert LONG_ERROR in out
    assert LONG_WARNING not in out
    assert LONG_WARNING[:200] in out


def test_handoff_lines_are_decisions_not_warnings() -> None:
    log = "\n".join(
        [
            "2026-11-26 18:30:00 - mcp_coder.workflows.review.handoff - WARNING - REVIEW HANDED OFF",
            "2026-11-26 18:30:00 - mcp_coder.workflows.review.handoff - WARNING - Reason: rounds cap",
        ]
    )
    assert [m.kind for m in labels.scan_log(log)] == ["decision", "decision"]


@pytest.mark.parametrize(
    ("log", "expected"),
    [
        (
            "x - INFO - Successfully updated issue #43 label: status-05:plan-ready → status-06:implementing\n"
            "x - INFO - Successfully updated issue #43 label: status-06:implementing → status-07:code-review",
            "status-06:implementing → status-07:code-review",
        ),
        (
            "Updated issue #43 to status-06f:implementing-failed",
            "status-06f:implementing-failed",
        ),
        ("Finished: SUCCESS", None),
    ],
)
def test_label_change_is_the_last_one_in_the_log(
    log: str, expected: str | None
) -> None:
    assert labels.label_change(labels.scan_log(log)) == expected


def test_inspect_prints_the_label_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = LABEL_CHANGE_LINE
    labels.inspect_log(client, "Windows-Agents/Executor", 1, tmp_path)
    assert (
        "  label: status-06:implementing → status-07:code-review"
        in capsys.readouterr().out
    )


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            "status-06:implementing → status-07:code-review",
            "status-07:code-review",
        ),
        ("status-06f:implementing-failed", "status-06f:implementing-failed"),
    ],
)
def test_new_label_is_the_label_the_change_ends_on(change: str, expected: str) -> None:
    assert labels.new_label(change) == expected


def test_inspect_returns_the_new_label(tmp_path: Path) -> None:
    client = MagicMock()
    client.get_console_output.return_value = f"{FAILING_LOG}\n{LABEL_CHANGE_LINE}"
    result = labels.inspect_log(client, "Windows-Agents/Executor", 1, tmp_path)
    assert result == (True, "status-07:code-review")


def test_inspect_without_a_label_change_returns_no_label(tmp_path: Path) -> None:
    client = MagicMock()
    client.get_console_output.return_value = FAILING_LOG
    result = labels.inspect_log(client, "Windows-Agents/Executor", 1, tmp_path)
    assert result == (True, None)


def test_inspect_returns_not_saved_when_the_download_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.side_effect = JenkinsError("gone")
    result = labels.inspect_log(client, "Windows-Agents/Executor", 1, tmp_path)
    assert result == (False, None)
    assert "log download failed: gone" in capsys.readouterr().out


# Timestamper prefixes: none, the plugin's default time, and an ISO timestamp.
TIMESTAMPS = ["", "[10:00:00] ", "[2026-11-29T10:00:00.123Z] "]
INFO_LINE = "2026-11-29 10:00:00 - mcp_coder.workflows.review.core - "


@pytest.mark.parametrize("prefix", TIMESTAMPS)
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("WARNING: something", "warning"),
        (f"{INFO_LINE}WARNING - something", "warning"),
        ("WARNING: Reason: 5 rounds without converging", "decision"),
        (f"{INFO_LINE}WARNING - Reason: 5 rounds without converging", "decision"),
        ("ERROR: x", "error"),
        ("CRITICAL: x", "error"),
        (f"{INFO_LINE}ERROR - x", "error"),
        (f"{INFO_LINE}CRITICAL - x", "error"),
        ("Finished: SUCCESS", "decision"),
    ],
)
def test_scan_log_reads_output_and_info_lines(
    prefix: str, line: str, expected: str
) -> None:
    assert [m.kind for m in labels.scan_log(prefix + line)] == [expected]


@pytest.mark.parametrize("prefix", TIMESTAMPS)
@pytest.mark.parametrize(
    "line",
    [
        "Implement step 2/15: title",
        "Rebase result: ok",
        "check@standard: ok (20.3 s): all good",
        "Code review round 2 verdict: 'tasks'",
    ],
)
def test_scan_log_ignores_plain_output_lines(prefix: str, line: str) -> None:
    assert labels.scan_log(prefix + line) == []


@pytest.mark.parametrize(
    "line",
    [
        "[Text Finder] Searching for pattern ' - ERROR - ' in console output.",
        "[10:00:00] [Text Finder] Searching for pattern 'ERROR: ' in console output.",
        "[2026-11-29T10:00:00.123Z] [Text Finder] Finished searching for 'WARNING: '",
    ],
)
def test_scan_log_ignores_text_finder_lines_with_a_timestamp(line: str) -> None:
    assert labels.scan_log(line) == []


@pytest.mark.parametrize("prefix", TIMESTAMPS)
def test_command_section_finds_timestamped_markers(prefix: str) -> None:
    log = "\n".join(
        [
            f"{prefix}echo command execution  =====",
            f"{prefix}command execution  =====",
            f"{prefix}Implement step 1/2: title",
            f"{prefix}archive after execution =====",
            f"{prefix}Finished: SUCCESS",
        ]
    )
    assert labels.command_section(log) == (2, 4)
