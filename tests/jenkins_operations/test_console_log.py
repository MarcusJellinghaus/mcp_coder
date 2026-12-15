"""Unit tests for mcp_coder.jenkins_operations.console_log: log scan and status merge."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from mcp_coder.jenkins_operations import console_log as labels
from mcp_coder.jenkins_operations.builds import build_end
from mcp_coder.jenkins_operations.console_log import LABEL_CHANGE, IssueRead
from tests.jenkins_operations.build_helpers import NOW, watch_build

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
def test_scan_log_reports_a_tracebacks_exception_line(prefix: str) -> None:
    log = "\n".join(
        prefix + line
        for line in [
            "Traceback (most recent call last):",
            '  File "C:\\env\\mcp_coder\\workflows\\implement.py", line 12, in run',
            "    raise ValueError(message)",
            "ValueError: no plan file found",
        ]
    )
    assert [(m.kind, m.line_number) for m in labels.scan_log(log)] == [
        ("error", 1),
        ("error", 4),
    ]


def test_scan_log_reports_both_exception_lines_of_a_chained_traceback() -> None:
    log = "\n".join(
        [
            "Traceback (most recent call last):",  # 1
            '  File "a.py", line 1, in f',  # 2
            "KeyError: 'plan'",  # 3
            "",  # 4
            "During handling of the above exception, another exception occurred:",  # 5
            "",  # 6
            "Traceback (most recent call last):",  # 7
            '  File "a.py", line 3, in f',  # 8
            "ValueError: no plan file found",  # 9
        ]
    )
    assert [(m.kind, m.line_number) for m in labels.scan_log(log)] == [
        ("error", 1),
        ("error", 3),
        ("error", 7),
        ("error", 9),
    ]


def test_scan_log_skips_a_non_exception_line_after_a_traceback() -> None:
    log = "\n".join(
        [
            "Traceback (most recent call last):",
            '  File "a.py", line 1, in f',
            "some text here",
        ]
    )
    assert [(m.kind, m.line_number) for m in labels.scan_log(log)] == [("error", 1)]


def test_scan_log_reports_an_exception_line_as_error_before_other_kinds() -> None:
    log = "\n".join(
        [
            "Traceback (most recent call last):",
            '  File "a.py", line 1, in f',
            "RuntimeError: Workflow failed",
        ]
    )
    assert [(m.kind, m.line_number) for m in labels.scan_log(log)] == [
        ("error", 1),
        ("error", 3),
    ]


def test_scan_log_reports_only_the_header_of_an_exception_group() -> None:
    log = "\n".join(
        [
            "  + Exception Group Traceback (most recent call last):",
            "  | ValueError: x",
        ]
    )
    assert [(m.kind, m.line_number) for m in labels.scan_log(log)] == [("error", 1)]


def _kinds(log_lines: list[str]) -> list[tuple[str, int]]:
    log = "\n".join(log_lines)
    return [(m.kind, m.line_number) for m in labels.scan_log(log)]


@pytest.mark.parametrize("prefix", TIMESTAMPS)
def test_scan_log_reports_the_lines_of_a_multi_line_error(prefix: str) -> None:
    lines = [
        'ERROR: Unexpected exception in workflow:   File "C:\\x\\config.toml", line 26',
        "  key = 1",
        "  key = 2",
        "TOML parse error: Cannot overwrite a value",
    ]
    assert _kinds([prefix + line for line in lines]) == [
        ("error", 1),
        ("error", 2),
        ("error", 3),
        ("error", 4),
    ]


@pytest.mark.parametrize("stop", ["C:\\env>echo x", "", "Implement step 2/15: title"])
def test_scan_log_ends_a_multi_line_error_at_a_stop_line(stop: str) -> None:
    assert _kinds(["ERROR: x", "reason", stop, "after the stop"]) == [
        ("error", 1),
        ("error", 2),
    ]


def test_scan_log_caps_the_continuation_lines_of_an_error() -> None:
    lines = ["ERROR: x"] + [f"line {i}" for i in range(7)]
    matches = _kinds(lines)
    assert matches == [("error", n) for n in range(1, 7)]
    assert len(matches) - 1 == labels.MAX_CONTINUATION_LINES


def test_scan_log_ends_a_multi_line_error_at_a_line_with_its_own_kind() -> None:
    assert _kinds(["ERROR: x", "reason", "WARNING: y", "plain"]) == [
        ("error", 1),
        ("error", 2),
        ("warning", 3),
    ]


def test_scan_log_rearms_at_an_error_line_inside_a_multi_line_error() -> None:
    lines = ["ERROR: a"] + [f"line {i}" for i in range(5)] + ["ERROR: b", "x", "y"]
    assert _kinds(lines) == [("error", n) for n in range(1, 10)]


def test_scan_log_continues_after_a_tracebacks_error_exception_line() -> None:
    lines = [
        "Traceback (most recent call last):",
        '  File "a.py", line 1, in f',
        "ERROR: boom",
        "more about boom",
    ]
    assert _kinds(lines) == [("error", 1), ("error", 3), ("error", 4)]


def test_scan_log_does_not_continue_a_text_finder_echo() -> None:
    assert labels.scan_log("[10:00:00] [10:00:00] ERROR: x\nreason") == []


def test_scan_log_does_not_continue_an_info_format_error_line() -> None:
    lines = ["2026-11-26 18:04:00 - ERROR - LLM timed out", "plain"]
    assert _kinds(lines) == [("error", 1)]


@pytest.mark.parametrize("prefix", TIMESTAMPS)
def test_strip_timestamp_returns_the_bare_line(prefix: str) -> None:
    assert labels.strip_timestamp(prefix + "ValueError: x") == "ValueError: x"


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


LABEL_LOG = "\n".join(
    [
        "command execution  =====",
        "2026-11-26 18:04:00 - ERROR - LLM timed out",
        "x - INFO - Successfully updated issue #43 label: "
        "status-06:implementing → status-07:code-review",
        "archive after execution =====",
        "Finished: SUCCESS",
    ]
)


def test_read_log_with_a_command_section_keeps_only_its_matches() -> None:
    label, excerpt = labels.read_log(EXECUTOR_LOG)
    assert label is None
    assert [m.line_number for m in excerpt.matches] == [7]
    assert excerpt.total == 1


def test_read_log_without_a_command_section_scans_the_whole_log() -> None:
    log = "2026-11-26 18:04:00 - ERROR - LLM timed out\nFinished: FAILURE"
    _, excerpt = labels.read_log(log)
    assert [(m.kind, m.line_number) for m in excerpt.matches] == [
        ("error", 1),
        ("decision", 2),
    ]
    assert excerpt.total == 2


def test_read_log_without_matches_is_an_empty_excerpt() -> None:
    assert labels.read_log("all good\nnothing here") == (
        None,
        labels.LogExcerpt((), 0),
    )


def test_read_log_cuts_a_long_warning_of_an_unstable_build() -> None:
    warning = "WARNING: " + "w" * 250
    log = "\n".join(
        [
            "command execution  =====",
            warning,
            "archive after execution =====",
            "Finished: UNSTABLE",
        ]
    )
    _, excerpt = labels.read_log(log)
    assert excerpt.matches == (
        labels.LogMatch("warning", 2, warning[: labels.MAX_WARNING_WIDTH]),
    )
    assert excerpt.total == 1


def test_log_excerpt_keeps_error_lines_in_full() -> None:
    error = labels.LogMatch("error", 1, "e" * 250)
    assert labels.log_excerpt([error]) == labels.LogExcerpt((error,), 1)


def test_log_excerpt_caps_the_matches_and_keeps_the_total() -> None:
    matches = [labels.LogMatch("error", n, f"ERROR: {n}") for n in range(1, 31)]
    excerpt = labels.log_excerpt(matches)
    assert excerpt.matches == tuple(matches[: labels.MAX_PRINTED_MATCHES])
    assert len(excerpt.matches) == 25
    assert excerpt.total == 30


def test_log_block_of_an_executor_log() -> None:
    block = labels.log_block(EXECUTOR_LOG, "logs/x.txt")
    assert block == labels.LogBlock(
        "  log: logs/x.txt (12 lines; command section: lines 6-10; "
        "error 1, decision 0, warning 0)",
        None,
        ("       7: 2026-11-26 18:04:00 - ERROR - LLM timed out",),
    )


def test_log_block_without_a_command_section() -> None:
    block = labels.log_block("2026-11-26 - ERROR - x\nFinished: FAILURE", "x.txt")
    assert block.header == (
        "  log: x.txt (2 lines; no command section, whole log scanned; "
        "error 1, decision 1, warning 0)"
    )
    assert block.lines == (
        "       1: 2026-11-26 - ERROR - x",
        "       2: Finished: FAILURE",
    )


def test_log_block_change_is_the_label_change_of_the_scan() -> None:
    block = labels.log_block(LABEL_LOG, "x.txt")
    section = labels.command_section(LABEL_LOG)
    assert section is not None
    assert block.change == labels.label_change(labels.scan_log(LABEL_LOG, *section))
    assert block.change == "status-06:implementing → status-07:code-review"


def test_log_block_adds_the_more_line_after_the_cap() -> None:
    log = "\n".join(f"ERROR: {n}" for n in range(1, 31))
    block = labels.log_block(log, "x.txt")
    assert len(block.lines) == labels.MAX_PRINTED_MATCHES + 1
    assert block.lines[0] == "       1: ERROR: 1"
    assert block.lines[-1] == "  ... 5 more, see the log file"


def test_log_block_cleans_the_match_lines_only() -> None:
    block = labels.log_block(EXECUTOR_LOG, "ERROR.txt", clean=str.lower)
    assert block.header.startswith("  log: ERROR.txt (")
    assert block.lines == ("       7: 2026-11-26 18:04:00 - error - llm timed out",)


def test_read_log_label_matches_log_label() -> None:
    assert labels.read_log(LABEL_LOG)[0] == labels.log_label(LABEL_LOG)
    assert labels.log_label(LABEL_LOG) == "status-07:code-review"


def test_status_labels_keeps_only_status_labels() -> None:
    assert labels.status_labels(["bug", "status-07:code-review"]) == [
        "status-07:code-review"
    ]


def _read(updated_at: datetime | None) -> Any:
    return IssueRead(["bug", "status-07:code-review"], False, updated_at)


LOG = "status-06:implementing"
READ = ["status-07:code-review"]


@pytest.mark.parametrize(
    ("log_label", "log_end", "read", "expected"),
    [
        (LOG, NOW, None, [LOG]),
        (None, NOW, None, None),
        (None, NOW, _read(NOW), READ),
        (LOG, build_end(watch_build(1, duration_ms=None)), _read(NOW), READ),
        (LOG, NOW, _read(NOW + timedelta(seconds=1)), READ),
        (LOG, NOW, _read(NOW - timedelta(seconds=1)), [LOG]),
        (LOG, NOW, _read(None), [LOG]),
    ],
)
def test_current_status(
    log_label: str | None, log_end: datetime | None, read: Any, expected: Any
) -> None:
    assert labels.current_status(log_label, log_end, read) == expected


SECOND = timedelta(seconds=1)


@pytest.mark.parametrize(
    ("log_label", "log_end", "read", "read_at", "expected"),
    [
        (LOG, NOW, _read(NOW - SECOND), NOW + SECOND, READ),
        (LOG, NOW, _read(NOW - SECOND), NOW - SECOND, [LOG]),
        (LOG, NOW, _read(NOW - SECOND), NOW, [LOG]),
        (LOG, NOW, _read(None), NOW + SECOND, READ),
        (LOG, NOW, _read(NOW + SECOND), None, READ),
        (LOG, NOW, None, NOW + SECOND, [LOG]),
        (None, NOW, _read(NOW - SECOND), NOW - SECOND, READ),
    ],
)
def test_current_status_with_read_time(
    log_label: str | None,
    log_end: datetime | None,
    read: Any,
    read_at: datetime | None,
    expected: Any,
) -> None:
    assert labels.current_status(log_label, log_end, read, read_at=read_at) == expected


LOG_PREFIXES = ["", "2026-11-26 18:04:00 - OUTPUT - "]


class TestLabelChangePattern:
    """LABEL_CHANGE matches the lines both label emitters log.

    Sample lines use the emitters' printf format strings verbatim (UP031 noqa).
    """

    @pytest.mark.parametrize("prefix", LOG_PREFIXES)
    def test_matches_update_workflow_label_line(self, prefix: str) -> None:
        line = prefix + "Successfully updated issue #%s label: %s → %s" % (  # noqa: UP031
            43,
            "status-06:implementing",
            "status-07:code-review",
        )
        found = LABEL_CHANGE.search(line)
        assert found is not None
        assert found["change"] == "status-06:implementing → status-07:code-review"
        assert found["status"] is None

    @pytest.mark.parametrize("prefix", LOG_PREFIXES)
    def test_matches_set_status_line(self, prefix: str) -> None:
        line = prefix + "Updated issue #%s to %s" % (  # noqa: UP031
            43,
            "status-10:pr-created",
        )
        found = LABEL_CHANGE.search(line)
        assert found is not None
        assert found["status"] == "status-10:pr-created"
        assert found["change"] is None

    @pytest.mark.parametrize(
        "line", ["Skipped set-status", "Finished: SUCCESS", "Updated issue #43"]
    )
    def test_ignores_unrelated_lines(self, line: str) -> None:
        assert LABEL_CHANGE.search(line) is None
