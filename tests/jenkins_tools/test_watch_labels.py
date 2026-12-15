"""Unit tests for mcp_coder.jenkins_tools.watch_labels: log scan and label rule.

The GitHub read is tested in test_watch_labels_github.py.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import JenkinsError
from mcp_coder.jenkins_operations.console_log import IssueRead
from mcp_coder.jenkins_tools import watch_labels as labels
from tests.jenkins_operations.test_console_log import EXECUTOR_LOG, SAVED_AT

FAILING_LOG = "2026-11-26 18:04:00 - ERROR - LLM timed out\nFinished: FAILURE"

LABEL_CHANGE_LINE = (
    "x - INFO - Successfully updated issue #43 label: "
    "status-06:implementing → status-07:code-review"
)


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


def test_inspect_prints_25_matches_and_counts_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = "\n".join(
        f"x - ERROR - failure {n}" for n in range(1, 28)
    )
    labels.inspect_log(client, "Windows-Agents/Executor", 1, tmp_path)
    lines = capsys.readouterr().out.splitlines()
    assert sum(" - ERROR - failure " in line for line in lines) == 25
    assert lines[-1] == "  ... 2 more, see the log file"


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
    read = IssueRead(["bug", name], False, None)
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
    read = IssueRead(
        ["status-02:awaiting-planning", *extra], False, None, dependency_blocked=flag
    )
    assert labels.ignored_names(LABELS, read) == expected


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
