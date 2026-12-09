"""Unit tests for mcp_coder.jenkins_tools.watch_cli (main and run; client and watch faked)."""

from __future__ import annotations

import logging
import re
import sys
from datetime import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import JenkinsError
from mcp_coder.jenkins_operations import client as client_module
from mcp_coder.jenkins_operations import credentials as credentials_module
from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools import watch_cli
from mcp_coder.jenkins_tools.watch_output import Options
from tests.jenkins_operations.test_console_log import EXECUTOR_LOG
from tests.jenkins_tools.test_watch import build


def test_inspect_option_scans_one_build_and_exits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = EXECUTOR_LOG
    client.get_recent_builds.return_value = [build(7, "failure")]
    monkeypatch.setattr(watch_cli, "make_client", lambda: client)
    argv = ["--inspect", "7", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert watch_cli.main(argv) == 0
    client.get_console_output.assert_called_once_with("A/Executor", 7)
    assert list(tmp_path.glob("jenkins_log_43_implement_7_*.txt"))
    assert "command section: lines 6-10" in capsys.readouterr().out


def test_inspect_option_without_a_build_name_uses_the_number(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = ""
    client.get_recent_builds.side_effect = JenkinsError("down")
    monkeypatch.setattr(watch_cli, "make_client", lambda: client)
    argv = ["--inspect", "7", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert watch_cli.main(argv) == 0
    assert list(tmp_path.glob("jenkins_log_7_*.txt"))


def test_list_option_prints_the_issues_builds_oldest_first(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_recent_builds.return_value = [build(9, "running"), build(8, "failure")]
    monkeypatch.setattr(watch_cli, "make_client", lambda: client)
    assert watch_cli.main(["--list", "--issue", "43", "--job", "A/Executor"]) == 0
    kwargs = client.get_recent_builds.call_args.kwargs
    assert kwargs["path"] == "A/Executor"
    assert kwargs["name_pattern"].pattern == " - #43 - "
    out = capsys.readouterr().out
    assert out.index("#8  repo - #43 - implement - #8") < out.index("#9  repo")
    client.get_console_output.assert_not_called()


def test_inspect_option_takes_several_builds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = ""
    client.get_recent_builds.return_value = []
    monkeypatch.setattr(watch_cli, "make_client", lambda: client)
    argv = ["--inspect", "7", "8", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert watch_cli.main(argv) == 0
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
    monkeypatch.setattr(watch_cli, "make_client", lambda: client)
    argv = ["--inspect", "7", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert watch_cli.main(argv) == 3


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
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "watch", lambda *_, **__: result)
    assert watch_cli.main(["--job", "A/Executor"]) == 0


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

    def fake_watch(*_: object, github: object = "missing", **__: object) -> str:
        seen.append(github)
        return "idle"

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "github_setup", fake_setup)
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    assert watch_cli.main([*argv, "--job", "A/Executor"]) == 0
    assert setup_calls == [expected_setup]
    assert seen == [None]
    assert "note: no GitHub check, watching the logs only" in capsys.readouterr().out


def test_github_check_is_passed_to_the_watch(monkeypatch: pytest.MonkeyPatch) -> None:
    check = object()
    seen: list[object] = []

    def fake_watch(*_: object, github: object = "missing", **__: object) -> str:
        seen.append(github)
        return "idle"

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "github_setup", lambda *_: (check, None))
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    argv = ["--issue", "43", "--repo", "r", "--job", "A/Executor"]
    assert watch_cli.main(argv) == 0
    assert seen == [check]


def test_inspect_does_not_set_up_the_github_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = ""
    client.get_recent_builds.return_value = []
    setup = MagicMock()
    monkeypatch.setattr(watch_cli, "make_client", lambda: client)
    monkeypatch.setattr(watch_cli, "github_setup", setup)
    argv = ["--inspect", "7", "--issue", "43", "--repo", "unknown"]
    argv += ["--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert watch_cli.main(argv) == 0
    setup.assert_not_called()


def test_default_interval_is_15_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[float] = []

    def fake_watch(_: object, options: Any, **__: object) -> str:
        seen.append(options.interval)
        return "idle"

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    watch_cli.main(["--job", "A/Executor"])
    assert seen == [15]


def test_jenkins_error_result_exits_3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "watch", lambda *_, **__: "jenkins-error")
    assert watch_cli.main(["--job", "A/Executor"]) == 3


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

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    assert watch_cli.main(["--job", "A/Executor", "--since", value]) == 0
    assert seen == [expected]


@pytest.mark.parametrize(
    ("extra", "expected"),
    [(["--repo", "mcp_coder"], "mcp_coder"), ([], None)],
)
def test_repo_is_passed_to_the_watch(
    extra: list[str], expected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[object] = []

    def fake_watch(_: object, options: Any, **__: object) -> str:
        seen.append(options.repo)
        return "idle"

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "github_setup", lambda *_: (None, None))
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    assert watch_cli.main(["--issue", "43", *extra, "--job", "A/Executor"]) == 0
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
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "watch", lambda *_, **__: "idle")
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main([*argv, "--job", "A/Executor"])
    assert exc_info.value.code == 2


def test_repo_without_issue_exits_2() -> None:
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main(["--repo", "x"])
    assert exc_info.value.code == 2


@pytest.mark.parametrize(
    "argv",
    [
        ["--epic", "7", "--issue", "7"],
        ["--epic", "7", "--list"],
        ["--epic", "7", "--inspect", "1"],
    ],
)
def test_epic_outside_watch_mode_or_with_issue_exits_2(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = MagicMock()
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "setup_epic", setup)
    monkeypatch.setattr(watch_cli, "watch", lambda *_, **__: "idle")
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main([*argv, "--job", "A/Executor"])
    assert exc_info.value.code == 2
    setup.assert_not_called()


def test_repo_with_epic_passes_the_repo_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup_calls: list[tuple[object, ...]] = []

    def fake_setup(*args: object) -> tuple[object, object, list[str]]:
        setup_calls.append(args)
        return object(), object(), []

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "setup_epic", fake_setup)
    monkeypatch.setattr(watch_cli, "watch", lambda *_, **__: "done")
    assert watch_cli.main(["--repo", "x", "--epic", "7", "--job", "A/Executor"]) == 0
    assert setup_calls[0][:4] == (7, None, "x", "A/Executor")


def test_epic_sets_up_the_epic_and_passes_it_to_the_watch(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    epic = object()
    watch_list = object()
    setup_calls: list[tuple[object, ...]] = []
    seen: list[dict[str, object]] = []

    def fake_setup(*args: object) -> tuple[object, object, list[str]]:
        setup_calls.append(args)
        return epic, watch_list, ["note: an epic note"]

    def fake_watch(_: object, options: Any, **kwargs: object) -> str:
        seen.append({"options": options, **kwargs})
        return "done"

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "setup_epic", fake_setup)
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    argv = ["--epic", "7", "--issues", "owner/other#3", "--since", "10"]
    assert watch_cli.main([*argv, "--job", "A/Executor"]) == 0
    assert setup_calls[0][:4] == (7, "owner/other#3", None, "A/Executor")
    assert len(seen) == 1
    assert seen[0]["epic"] is epic
    assert seen[0]["issues"] is watch_list
    options = seen[0]["options"]
    assert isinstance(options, Options)
    assert options.pattern is None
    assert options.since == 10.0
    assert "note: an epic note" in capsys.readouterr().out


def test_epic_setup_error_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_setup(*_: object) -> tuple[object, object, list[str]]:
        raise ValueError("--epic: needs a GitHub token")

    watch = MagicMock()
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "setup_epic", fake_setup)
    monkeypatch.setattr(watch_cli, "watch", watch)
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main(["--epic", "7", "--job", "A/Executor"])
    assert exc_info.value.code == 2
    watch.assert_not_called()


def test_inspect_without_job_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watch_cli, "configured_executor_job", lambda: None)
    # A check after make_client() would return 3 here instead of exiting 2.
    monkeypatch.setattr(watch_cli, "make_client", lambda: None)
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main(["--inspect", "7"])
    assert exc_info.value.code == 2


def test_blank_token_exits_3(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        credentials_module,
        "get_jenkins_config",
        lambda: {"server_url": "https://j", "username": "u", "api_token": "  "},
    )
    client_cls = MagicMock()
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    assert watch_cli.main(["--job", "A/Executor"]) == 3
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

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "github_setup", lambda *_: (None, "note: logs only"))
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    output = tmp_path / "run" / "watch_1.out"
    stdout_before = sys.stdout
    assert watch_cli.main(["--job", "A/Executor", "--output", str(output)]) == 0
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
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "watch", lambda *_, **__: "idle")
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main(["--job", "A/Executor", "--output", str(output)])
    assert exc_info.value.code == 2
    assert output.read_text(encoding="utf-8") == "old"


@pytest.mark.parametrize("mode", [["--list"], ["--inspect", "7"]])
def test_output_is_for_watch_mode_only(
    mode: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output = tmp_path / "watch_1.out"
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main([*mode, "--job", "A/Executor", "--output", str(output)])
    assert exc_info.value.code == 2
    assert not output.exists()


class _FakeStdout:
    """Stands in for sys.stdout; records reconfigure() in the shared call list."""

    def __init__(self, calls: list[str]) -> None:
        self.calls = calls

    def reconfigure(self, **_: object) -> None:
        self.calls.append("reconfigure")


def test_run_sets_up_the_process_then_exits_with_mains_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def fake_disable(_level: int) -> None:
        calls.append("disable")

    def fake_main() -> int:
        calls.append("main")
        return 5

    monkeypatch.setattr(sys, "stdout", _FakeStdout(calls))
    # Patched so the real process-global logging.disable never happens in tests.
    monkeypatch.setattr(logging, "disable", fake_disable)
    monkeypatch.setattr(watch_cli, "main", fake_main)
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.run()
    assert exc_info.value.code == 5
    assert calls == ["reconfigure", "disable", "main"]
