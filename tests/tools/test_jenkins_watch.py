"""Unit tests for tools/jenkins_watch.py (JenkinsClient and clock faked)."""

from __future__ import annotations

import dataclasses
import importlib
import re
import sys
from collections.abc import Callable
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo, JenkinsError
from mcp_coder.jenkins_operations import client as client_module

_TOOL_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))

jenkins_watch = importlib.import_module("jenkins_watch")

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


def build(number: int, status: str, name: str | None = None) -> BuildInfo:
    if name is None:
        name = f"repo - #43 - implement - #{number}"
    return BuildInfo(
        job_path="Windows-Agents/Executor",
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status=status,
        timestamp=datetime(2026, 11, 26, tzinfo=UTC),
        duration_ms=None,
        url="",
        display_name=name,
    )


class FakeClock:
    """Monotonic clock that only moves when the watcher sleeps."""

    def __init__(self) -> None:
        self.now = 0.0

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def time(self) -> float:
        return self.now


def run_watch(
    client: MagicMock,
    tmp_path: Path,
    idle: float = 5,
    stall: float = 60,
    report: float = 120,
    watch_only: bool = False,
    issue: int | None = None,
) -> str:
    clock = FakeClock()
    options = jenkins_watch.Options(
        job="Windows-Agents/Executor",
        pattern=None,
        limit=30,
        interval=60,
        idle=idle,
        stall=stall,
        report=report,
        log_dir=tmp_path / "logs",
        watch_only=watch_only,
        issue=issue,
    )
    return str(jenkins_watch.watch(client, options, sleep=clock.sleep, now=clock.time))


def client_listing(*listings: list[BuildInfo]) -> MagicMock:
    """Client whose get_recent_builds returns the listings in turn, then the last forever."""
    client = MagicMock()
    queue = list(listings)
    client.get_recent_builds.side_effect = lambda **_: (
        queue.pop(0) if len(queue) > 1 else queue[0]
    )
    client.get_console_output.return_value = FAILING_LOG
    return client


def growing_log() -> Callable[..., str]:
    """get_console_output side effect: one line more on every call."""
    lines: list[str] = []

    def fetch(*_: object) -> str:
        lines.append("- INFO - working")
        return "\n".join(lines)

    return fetch


def label_log(label: str) -> str:
    """A log whose last label change ends on ``label``."""
    return (
        "x - INFO - Successfully updated issue #43 label: "
        f"status-06:implementing → {label}"
    )


def line_before_result(out: str) -> str:
    lines = out.splitlines()
    index = next(i for i, line in enumerate(lines) if "RESULT: " in line)
    return lines[index - 1]


def test_label_of_a_human_step_is_your_turn_with_next_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")], [build(1, "success")])
    client.get_console_output.return_value = label_log("status-07:code-review")
    assert run_watch(client, tmp_path, issue=43) == "your-turn"
    out = capsys.readouterr().out
    assert line_before_result(out).endswith("next: /implementation_review_supervisor")
    assert out.rstrip().endswith("RESULT: your-turn status-07:code-review")


def test_bot_label_keeps_watching(tmp_path: Path) -> None:
    client = client_listing([build(1, "running")], [build(1, "success")])
    client.get_console_output.return_value = (
        "x - INFO - Successfully updated issue #43 label: "
        "status-05:plan-ready → status-06:implementing"
    )
    assert run_watch(client, tmp_path, issue=43) == "idle"


def test_problem_wins_over_the_label(tmp_path: Path) -> None:
    client = client_listing([build(1, "running")], [build(1, "unstable")])
    client.get_console_output.return_value = label_log("status-07:code-review")
    assert run_watch(client, tmp_path, issue=43) == "problem"


def test_first_check_applies_the_label_of_the_newest_build(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "success")])
    client.get_console_output.return_value = label_log("status-04:plan-review")
    assert run_watch(client, tmp_path, issue=43) == "your-turn"
    assert client.get_recent_builds.call_count == 1
    assert "RESULT: your-turn status-04:plan-review" in capsys.readouterr().out


def test_watch_only_skips_the_label_of_the_newest_build(tmp_path: Path) -> None:
    client = client_listing([build(1, "success")])
    client.get_console_output.return_value = label_log("status-04:plan-review")
    assert run_watch(client, tmp_path, issue=43, watch_only=True) == "idle"


def test_merged_label_is_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")], [build(1, "success")])
    client.get_console_output.return_value = label_log("status-99:merged")
    assert run_watch(client, tmp_path, issue=43) == "done"
    out = capsys.readouterr().out
    assert "next: " not in out
    assert "RESULT: done status-99:merged" in out


def test_all_builds_prints_a_human_label_and_keeps_watching(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")], [build(1, "success")])
    client.get_console_output.return_value = label_log("status-07:code-review")
    assert run_watch(client, tmp_path) == "idle"
    assert (
        "label status-07:code-review: #1 repo - #43 - implement - #1"
        in capsys.readouterr().out
    )


def test_all_builds_ends_on_a_failure_label(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")], [build(1, "success")])
    client.get_console_output.return_value = label_log("status-06f:implementing-failed")
    assert run_watch(client, tmp_path) == "your-turn"
    out = capsys.readouterr().out
    assert line_before_result(out).endswith("next: /check_branch_status")
    assert re.search(
        r"RESULT: your-turn status-06f:implementing-failed"
        r"; #1 repo - #43 - implement - #1; listed \d\d:\d\d:\d\d$",
        out.rstrip(),
    )


def test_failed_build_is_a_problem_and_its_log_is_scanned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")], [build(1, "failure")])
    assert run_watch(client, tmp_path) == "problem"
    client.get_console_output.assert_called_with("Windows-Agents/Executor", 1)
    (log_file,) = (tmp_path / "logs").glob("jenkins_log_43_implement_1_*.txt")
    assert log_file.read_text(encoding="utf-8") == FAILING_LOG
    out = capsys.readouterr().out
    assert "error 1, decision 1, warning 0" in out
    assert "1: 2026-11-26 18:04:00 - ERROR - LLM timed out" in out
    assert "RESULT: problem" in out


def test_newest_build_failed_is_reported_at_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(2, "failure"), build(1, "success")])
    assert run_watch(client, tmp_path) == "problem"
    assert client.get_recent_builds.call_count == 1
    client.get_console_output.assert_called_once_with("Windows-Agents/Executor", 2)
    out = capsys.readouterr().out
    assert "newest failure" in out
    assert "RESULT: problem" in out


def test_older_failure_while_a_build_runs_keeps_watching(tmp_path: Path) -> None:
    client = client_listing(
        [build(2, "running"), build(1, "failure")],
        [build(2, "success"), build(1, "failure")],
    )
    assert run_watch(client, tmp_path) == "idle"


def test_newest_build_succeeded_keeps_watching(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "success")])
    assert run_watch(client, tmp_path) == "idle"
    client.get_console_output.assert_called_once_with("Windows-Agents/Executor", 1)
    assert "newest success" in capsys.readouterr().out


def test_watch_only_skips_the_initial_check(tmp_path: Path) -> None:
    client = client_listing([build(1, "failure")])
    assert run_watch(client, tmp_path, watch_only=True) == "idle"
    client.get_console_output.assert_not_called()


@pytest.mark.parametrize("status", ["unstable", "aborted"])
def test_unstable_and_aborted_are_problems(status: str, tmp_path: Path) -> None:
    client = client_listing([build(1, "running")], [build(1, status)])
    assert run_watch(client, tmp_path) == "problem"


def test_success_keeps_watching_until_idle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")], [build(1, "success")])
    assert run_watch(client, tmp_path) == "idle"
    out = capsys.readouterr().out
    assert "log: " in out
    assert "RESULT: idle" in out


def test_new_build_keeps_watching(tmp_path: Path) -> None:
    client = client_listing(
        [build(1, "success")],
        [build(2, "running"), build(1, "success")],
        [build(2, "failure"), build(1, "success")],
    )
    assert run_watch(client, tmp_path) == "problem"


def test_log_without_new_output_for_stall_minutes_is_stalled(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")])
    assert run_watch(client, tmp_path, stall=3) == "stalled"
    out = capsys.readouterr().out
    assert "no new log output for 3 min" in out
    assert "log: " in out
    assert "RESULT: stalled" in out


def test_growing_log_is_not_stalled_and_reports_a_heartbeat(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_listing([build(1, "running")])
    client.get_console_output.side_effect = growing_log()
    assert run_watch(client, tmp_path, stall=3, report=10) == "heartbeat"
    out = capsys.readouterr().out
    assert "still running  #1" in out
    assert "RESULT: heartbeat" in out


def test_stall_clock_restarts_when_the_log_grows(tmp_path: Path) -> None:
    client = client_listing([build(1, "running")])
    logs = ["a", "a", "a\nb", "a\nb", "a\nb"]
    client.get_console_output.side_effect = lambda *_: (
        logs.pop(0) if len(logs) > 1 else logs[0]
    )
    # Polls each minute, checks the log every 5: at minutes 0, 5, 10 (grown), 15, 20.
    # With stall=10 it stalls at minute 20 (the 21st listing), not at minute 10.
    assert run_watch(client, tmp_path, stall=10) == "stalled"
    assert client.get_recent_builds.call_count == 21
    assert client.get_console_output.call_count == 6  # five checks, then the report


def test_running_build_log_is_only_downloaded_every_few_minutes(tmp_path: Path) -> None:
    running = [build(1, "running")]
    client = client_listing(running, running, running, running, [build(1, "success")])
    assert run_watch(client, tmp_path) == "idle"
    # The first check at minute 0, then the finished build's report; none in between.
    assert client.get_console_output.call_count == 2


def test_no_heartbeat_while_nothing_runs(tmp_path: Path) -> None:
    client = client_listing([build(1, "success")])
    assert run_watch(client, tmp_path, idle=30, report=10) == "idle"


def test_jenkins_errors_for_five_minutes_end_the_watch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    # Polls each minute: errors from minute 1 to minute 6, five minutes apart.
    client.get_recent_builds.side_effect = [[build(1, "running")]] + [
        JenkinsError("down")
    ] * 6
    assert run_watch(client, tmp_path) == "jenkins-error"
    assert capsys.readouterr().out.count("Jenkins error: down") == 2  # first and last


def test_shorter_jenkins_outage_is_retried(tmp_path: Path) -> None:
    client = MagicMock()
    client.get_recent_builds.side_effect = (
        [[build(1, "running")]] + [JenkinsError("blip")] * 5 + [[build(1, "failure")]]
    )
    client.get_console_output.return_value = ""
    assert run_watch(client, tmp_path) == "problem"


def test_changed_builds_reports_new_builds_and_status_changes() -> None:
    before = [build(1, "running"), build(2, "success")]
    after = [build(3, "running"), build(1, "failure"), build(2, "success")]
    changed = jenkins_watch.changed_builds(before, after)
    assert [b.number for b in changed] == [3, 1]


def test_renamed_build_is_not_a_change() -> None:
    changed = jenkins_watch.changed_builds(
        [build(1, "running", "#1")], [build(1, "running")]
    )
    assert changed == []


@pytest.mark.parametrize(
    ("repo", "expected"),
    [(None, " - #43 - "), ("a.b", r"^a\.b - #43 - ")],
)
def test_issue_pattern(repo: str | None, expected: str) -> None:
    assert jenkins_watch.issue_pattern(43, repo).pattern == expected


def test_inspect_option_scans_one_build_and_exits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = EXECUTOR_LOG
    client.get_recent_builds.return_value = [build(7, "failure")]
    monkeypatch.setattr(jenkins_watch, "make_client", lambda: client)
    argv = ["--inspect", "7", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert jenkins_watch.main(argv) == 0
    client.get_console_output.assert_called_once_with("A/Executor", 7)
    assert list(tmp_path.glob("jenkins_log_43_implement_7_*.txt"))
    assert "command section: lines 6-10" in capsys.readouterr().out


def test_inspect_option_without_a_build_name_uses_the_number(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = ""
    client.get_recent_builds.side_effect = JenkinsError("down")
    monkeypatch.setattr(jenkins_watch, "make_client", lambda: client)
    argv = ["--inspect", "7", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert jenkins_watch.main(argv) == 0
    assert list(tmp_path.glob("jenkins_log_7_*.txt"))


def test_list_option_prints_the_issues_builds_oldest_first(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_recent_builds.return_value = [build(9, "running"), build(8, "failure")]
    monkeypatch.setattr(jenkins_watch, "make_client", lambda: client)
    assert jenkins_watch.main(["--list", "--issue", "43", "--job", "A/Executor"]) == 0
    kwargs = client.get_recent_builds.call_args.kwargs
    assert kwargs["path"] == "A/Executor"
    assert kwargs["name_pattern"].pattern == " - #43 - "
    out = capsys.readouterr().out
    assert out.index("#8  repo - #43 - implement - #8") < out.index("#9  repo")
    client.get_console_output.assert_not_called()


def test_list_option_shows_the_duration() -> None:
    finished = dataclasses.replace(build(8, "failure"), duration_ms=42 * 60_000)
    assert "42 min" in jenkins_watch.list_line(finished)
    assert "min" not in jenkins_watch.list_line(build(9, "running"))


def test_inspect_option_takes_several_builds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = ""
    client.get_recent_builds.return_value = []
    monkeypatch.setattr(jenkins_watch, "make_client", lambda: client)
    argv = ["--inspect", "7", "8", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert jenkins_watch.main(argv) == 0
    assert [c.args for c in client.get_console_output.call_args_list] == [
        ("A/Executor", 7),
        ("A/Executor", 8),
    ]


def test_inspect_option_exits_3_when_a_log_cannot_be_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.side_effect = JenkinsError("gone")
    client.get_recent_builds.return_value = []
    monkeypatch.setattr(jenkins_watch, "make_client", lambda: client)
    argv = ["--inspect", "7", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert jenkins_watch.main(argv) == 3


@pytest.mark.parametrize(
    "result",
    [
        "idle",
        "problem",
        "stalled",
        "heartbeat",
        "your-turn",
        "done",
        "stuck",
        "unresolved",
    ],
)
def test_every_watch_result_exits_0(
    result: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "watch", lambda *_, **__: result)
    assert jenkins_watch.main(["--job", "A/Executor"]) == 0


@pytest.mark.parametrize(
    ("argv", "expected_setup"),
    [
        (["--issue", "43"], (43, None)),
        (["--issue", "43", "--repo", "unconfigured"], (43, "unconfigured")),
    ],
)
def test_github_note_is_printed_and_the_watch_runs_on_logs(
    argv: list[str],
    expected_setup: tuple[int, str | None],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup_calls: list[tuple[int | None, str | None]] = []
    seen: list[object] = []

    def fake_setup(issue: int | None, repo: str | None) -> tuple[None, str]:
        setup_calls.append((issue, repo))
        return None, "note: no GitHub check, watching the logs only"

    def fake_watch(*_: object, github: object = "missing") -> str:
        seen.append(github)
        return "idle"

    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "github_setup", fake_setup)
    monkeypatch.setattr(jenkins_watch, "watch", fake_watch)
    assert jenkins_watch.main([*argv, "--job", "A/Executor"]) == 0
    assert setup_calls == [expected_setup]
    assert seen == [None]
    assert "note: no GitHub check, watching the logs only" in capsys.readouterr().out


def test_github_check_is_passed_to_the_watch(monkeypatch: pytest.MonkeyPatch) -> None:
    check = object()
    seen: list[object] = []

    def fake_watch(*_: object, github: object = "missing") -> str:
        seen.append(github)
        return "idle"

    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "github_setup", lambda *_: (check, None))
    monkeypatch.setattr(jenkins_watch, "watch", fake_watch)
    argv = ["--issue", "43", "--repo", "r", "--job", "A/Executor"]
    assert jenkins_watch.main(argv) == 0
    assert seen == [check]


def test_inspect_does_not_set_up_the_github_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = ""
    client.get_recent_builds.return_value = []
    setup = MagicMock()
    monkeypatch.setattr(jenkins_watch, "make_client", lambda: client)
    monkeypatch.setattr(jenkins_watch, "github_setup", setup)
    argv = ["--inspect", "7", "--issue", "43", "--repo", "unknown"]
    argv += ["--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert jenkins_watch.main(argv) == 0
    setup.assert_not_called()


def test_default_interval_is_15_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[float] = []

    def fake_watch(_: object, options: Any, **__: object) -> str:
        seen.append(options.interval)
        return "idle"

    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "watch", fake_watch)
    jenkins_watch.main(["--job", "A/Executor"])
    assert seen == [15]


def test_jenkins_error_result_exits_3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "watch", lambda *_, **__: "jenkins-error")
    assert jenkins_watch.main(["--job", "A/Executor"]) == 3


@pytest.mark.parametrize(
    ("value", "expected"),
    [("30", 30.0), ("14:32", time(14, 32)), ("14:32:10", time(14, 32, 10))],
)
def test_since_is_passed_to_the_watch(
    value: str, expected: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[object] = []

    def fake_watch(_: object, options: Any, **__: object) -> str:
        seen.append(options.since)
        return "idle"

    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "watch", fake_watch)
    assert jenkins_watch.main(["--job", "A/Executor", "--since", value]) == 0
    assert seen == [expected]


@pytest.mark.parametrize(
    "argv",
    [
        ["--since", "0"],
        ["--since", "abc"],
        ["--since", "25:00"],
        ["--since", "30", "--issue", "43"],
        ["--since", "30", "--list"],
        ["--since", "30", "--inspect", "7"],
    ],
)
def test_bad_since_exits_2(argv: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "watch", lambda *_, **__: "idle")
    with pytest.raises(SystemExit) as exc_info:
        jenkins_watch.main([*argv, "--job", "A/Executor"])
    assert exc_info.value.code == 2


def test_repo_without_issue_exits_2() -> None:
    with pytest.raises(SystemExit) as exc_info:
        jenkins_watch.main(["--repo", "x"])
    assert exc_info.value.code == 2


def test_inspect_without_job_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jenkins_watch, "configured_executor_job", lambda: None)
    # A check after make_client() would return 3 here instead of exiting 2.
    monkeypatch.setattr(jenkins_watch, "make_client", lambda: None)
    with pytest.raises(SystemExit) as exc_info:
        jenkins_watch.main(["--inspect", "7"])
    assert exc_info.value.code == 2


def test_blank_token_exits_3(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        client_module,
        "get_jenkins_config",
        lambda: {"server_url": "https://j", "username": "u", "api_token": "  "},
    )
    client_cls = MagicMock()
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    assert jenkins_watch.main(["--job", "A/Executor"]) == 3
    err = capsys.readouterr().err
    assert "Jenkins not configured" in err
    assert "JENKINS_TOKEN" in err
    client_cls.assert_not_called()


def test_output_copies_stdout_to_a_new_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    def fake_watch(*_: object, **__: object) -> str:
        jenkins_watch.say("running #1")
        print("  label: a → b")
        print("      12: scan")
        jenkins_watch.say("RESULT: idle")
        return "idle"

    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(
        jenkins_watch, "github_setup", lambda *_: (None, "note: logs only")
    )
    monkeypatch.setattr(jenkins_watch, "watch", fake_watch)
    output = tmp_path / "run" / "watch_1.out"
    stdout_before = sys.stdout
    assert jenkins_watch.main(["--job", "A/Executor", "--output", str(output)]) == 0
    assert sys.stdout is stdout_before
    lines = output.read_text(encoding="utf-8").splitlines()
    assert lines == capsys.readouterr().out.splitlines()
    assert re.match(r"^\[\d\d:\d\d:\d\d\] note: logs only$", lines[0])
    assert lines[-1].endswith("RESULT: idle")


def test_output_to_an_existing_file_exits_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output = tmp_path / "watch_1.out"
    output.write_text("old", encoding="utf-8")
    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    monkeypatch.setattr(jenkins_watch, "watch", lambda *_, **__: "idle")
    with pytest.raises(SystemExit) as exc_info:
        jenkins_watch.main(["--job", "A/Executor", "--output", str(output)])
    assert exc_info.value.code == 2
    assert output.read_text(encoding="utf-8") == "old"


@pytest.mark.parametrize("mode", [["--list"], ["--inspect", "7"]])
def test_output_is_for_watch_mode_only(
    mode: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output = tmp_path / "watch_1.out"
    monkeypatch.setattr(jenkins_watch, "make_client", MagicMock)
    with pytest.raises(SystemExit) as exc_info:
        jenkins_watch.main([*mode, "--job", "A/Executor", "--output", str(output)])
    assert exc_info.value.code == 2
    assert not output.exists()
