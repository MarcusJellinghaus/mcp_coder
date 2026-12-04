"""Unit tests for mcp_coder.jenkins_tools.watch_labels: log scan and label rule.

The GitHub read is tested in test_jenkins_watch_labels_github.py.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import JenkinsError
from mcp_coder.jenkins_tools import watch_labels as labels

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
    assert labels.watch_log_filename(3174, display_name, SAVED_AT) == expected


def test_build_name_pattern_is_unchanged() -> None:
    assert labels.BUILD_NAME.pattern == r" - #(?P<issue>\d+) - (?P<step>.+) - #\d+$"


@pytest.mark.parametrize(
    "line",
    [
        "command execution  =====================================",
        "[10:00:00] command execution ===",
        "archive after execution  ===================",
    ],
)
def test_section_markers_match_marker_lines(line: str) -> None:
    assert labels.SECTION_START.match(line) or labels.SECTION_END.match(line)


def test_section_markers_skip_the_echoed_script_source() -> None:
    line = "echo command execution  ====================================="
    assert labels.SECTION_START.match(line) is None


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


@pytest.mark.parametrize(
    "message",
    [
        # Emitters' printf format strings, verbatim.
        # label_transitions.update_workflow_label
        "Successfully updated issue #%s label: %s → %s"  # noqa: UP031
        % (43, "status-06:implementing", "status-07:code-review"),
        # cli/commands/set_status.py
        "Updated issue #%s to %s" % (43, "status-10:pr-created"),  # noqa: UP031
    ],
)
def test_scan_log_classifies_both_label_emitters_as_decisions(message: str) -> None:
    line = "2026-11-26 18:04:00 - OUTPUT - " + message
    assert [m.kind for m in labels.scan_log(line)] == ["decision"]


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


# Label rule, against the bundled labels.json.

LABELS = labels.load_labels()


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("status-07:code-review", ("your-turn", "status-07:code-review")),
        ("status-01:created", ("your-turn", "status-01:created")),
        ("status-04:plan-review", ("your-turn", "status-04:plan-review")),
        ("status-91:pr-review-comments", ("your-turn", "status-91:pr-review-comments")),
        (
            "status-06f:implementing-failed",
            ("your-turn", "status-06f:implementing-failed"),
        ),
        ("status-55:unknown", ("your-turn", "status-55:unknown")),
        ("status-02:awaiting-planning", (None, "status-02:awaiting-planning")),
        ("status-06:implementing", (None, "status-06:implementing")),
        ("status-10:pr-created", (None, "status-10:pr-created")),
        ("status-99:merged", ("done", "status-99:merged")),
    ],
)
def test_decide_on_one_status_label(
    status: str, expected: tuple[str | None, str]
) -> None:
    assert labels.decide(LABELS, [status]) == expected


def test_decide_closed_issue_is_done() -> None:
    assert labels.decide(LABELS, ["status-06:implementing"], closed=True) == (
        "done",
        "closed",
    )


def test_decide_merged_wins_over_several_labels() -> None:
    status = ["status-07:code-review", "status-99:merged"]
    assert labels.decide(LABELS, status) == ("done", "status-99:merged")


def test_decide_several_status_labels_is_your_turn() -> None:
    status = ["status-04:plan-review", "status-07:code-review"]
    assert labels.decide(LABELS, status) == (
        "your-turn",
        "status-04:plan-review,status-07:code-review",
    )


def test_decide_without_a_status_label_is_your_turn() -> None:
    assert labels.decide(LABELS, []) == ("your-turn", "none")


def test_decide_ignore_label_is_your_turn() -> None:
    assert labels.decide(LABELS, ["status-06:implementing"], ignored=["Blocked"]) == (
        "your-turn",
        "status-06:implementing (Blocked)",
    )
    assert labels.decide(LABELS, [], ignored=["blocked"]) == (
        "your-turn",
        "none (blocked)",
    )


@pytest.mark.parametrize("name", ["blocked", "Blocked"])
def test_ignored_names_match_case_insensitively(name: str) -> None:
    read = labels.IssueRead(["bug", name], False, None)
    assert labels.ignored_names(LABELS, read) == [name]


def test_ignored_names_without_a_read_is_empty() -> None:
    assert labels.ignored_names(LABELS, None) == []


@pytest.mark.parametrize(
    ("extra", "flag", "expected"),
    [
        (["blocked"], False, ["blocked"]),
        ([], True, ["blocked by dependency"]),
        (["blocked"], True, ["blocked", "blocked by dependency"]),
        ([], False, []),
    ],
)
def test_ignored_names_adds_an_open_native_blocker(
    extra: list[str], flag: bool, expected: list[str]
) -> None:
    read = labels.IssueRead(
        ["status-02:awaiting-planning", *extra], False, None, dependency_blocked=flag
    )
    assert labels.ignored_names(LABELS, read) == expected


def test_status_labels_keeps_only_status_labels() -> None:
    assert labels.status_labels(["bug", "status-07:code-review"]) == [
        "status-07:code-review"
    ]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (["status-07:code-review"], "/implementation_review_supervisor"),
        (["status-01:created"], "/issue_analyse, /discuss"),
        (["status-10:pr-created"], None),
        (["status-55:unknown"], None),
        (["status-04:plan-review", "status-07:code-review"], None),
        ([], None),
    ],
)
def test_next_commands(status: list[str], expected: str | None) -> None:
    assert labels.next_commands(LABELS, status) == expected


def test_next_commands_none_with_an_ignore_label() -> None:
    assert (
        labels.next_commands(LABELS, ["status-07:code-review"], ignored=["blocked"])
        is None
    )


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("status-02:awaiting-planning", "stuck"),
        ("status-06:implementing", "stuck"),
        ("status-10:pr-created", "your-turn"),
    ],
)
def test_timeout_result(label: str, expected: str) -> None:
    assert labels.timeout_result(LABELS, label) == expected
