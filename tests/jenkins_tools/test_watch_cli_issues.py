"""Unit tests for watch_cli.main() with --issues (setup, watch and client faked)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools import watch_cli, watch_issues
from mcp_coder.jenkins_tools.watch_issues import Entry, WatchList
from tests.jenkins_tools.test_watch_list import A_NAME

NOTE = "note: owner/repo#12: no [coordinator.repos.*] section; watching its GitHub labels only"


class FakeSetup:
    """setup_issues: records its arguments, returns ``watch_list`` and NOTE."""

    def __init__(self, error: str | None = None) -> None:
        self.calls: list[tuple[str, str | None, str | None, Path]] = []
        self.watch_list = WatchList([Entry(A_NAME, 1490, prefix="mcp_coder")], [])
        self.error = error

    def __call__(
        self, text: str, repo: str | None, job: str | None, cwd: Path
    ) -> tuple[Any, list[str]]:
        self.calls.append((text, repo, job, cwd))
        if self.error is not None:
            raise ValueError(self.error)
        return self.watch_list, [NOTE]


def fake_main(
    monkeypatch: pytest.MonkeyPatch, result: str = "idle"
) -> tuple[FakeSetup, list[tuple[Any, Any]], MagicMock]:
    """Fake setup_issues, watch and github_setup; return the fakes."""
    setup = FakeSetup()
    seen: list[tuple[Any, Any]] = []

    def fake_watch(
        _: object, options: Any, log_cache: object = None, **kwargs: Any
    ) -> str:
        seen.append((options, kwargs))
        jenkins_watch.say(f"RESULT: {result}")
        return result

    github_setup = MagicMock(return_value=(None, None))
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "setup_issues", setup)
    monkeypatch.setattr(watch_cli, "github_setup", github_setup)
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    return setup, seen, github_setup


@pytest.mark.parametrize(
    "argv",
    [
        ["--issue", "1", "--issues", "2"],
        ["--issues", "1", "--list"],
        ["--issues", "1", "--inspect", "7"],
    ],
)
def test_issues_with_issue_list_or_inspect_exits_2(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    setup, seen, _ = fake_main(monkeypatch)
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main([*argv, "--job", "A/Executor"])
    assert exc_info.value.code == 2
    assert not setup.calls
    assert not seen


def test_repo_with_issues_is_passed_to_setup_issues(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup, seen, _ = fake_main(monkeypatch)
    assert watch_cli.main(["--repo", "x", "--issues", "1", "--job", "A/Executor"]) == 0
    assert setup.calls == [("1", "x", "A/Executor", Path.cwd())]
    assert len(seen) == 1


def test_setup_issues_error_exits_2_before_the_client(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    make_client = MagicMock()
    monkeypatch.setattr(watch_cli, "make_client", make_client)
    monkeypatch.setattr(
        watch_cli, "setup_issues", FakeSetup(error="--issues: no issue given")
    )
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main(["--issues", ",", "--job", "A/Executor"])
    assert exc_info.value.code == 2
    make_client.assert_not_called()
    assert "--issues: no issue given" in capsys.readouterr().err


def test_since_help_mentions_issues(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        watch_cli.main(["--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "all builds, --issues or --epic: first report" in help_text


def test_issues_with_since_runs_the_list_watch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup, seen, github_setup = fake_main(monkeypatch)
    argv = ["--issues", "1490", "--since", "30", "--job", "A/Executor"]
    assert watch_cli.main(argv) == 0
    options, kwargs = seen[0]
    assert options.since == 30
    assert options.issue is None
    assert options.pattern == watch_issues.combined_pattern(setup.watch_list.entries)
    assert kwargs == {"issues": setup.watch_list, "epic": None}
    github_setup.assert_not_called()


def test_notes_are_printed_before_the_watch_and_copied_to_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    fake_main(monkeypatch)
    output = tmp_path / "watch_list.out"
    argv = ["--issues", "1490", "--job", "A/Executor", "--output", str(output)]
    assert watch_cli.main(argv) == 0
    lines = output.read_text(encoding="utf-8").splitlines()
    assert lines == capsys.readouterr().out.splitlines()
    assert lines[0].endswith(f"] {NOTE}")
    assert lines[-1].endswith("RESULT: idle")


def test_jenkins_error_with_issues_exits_3(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_main(monkeypatch, result="jenkins-error")
    assert watch_cli.main(["--issues", "1490", "--job", "A/Executor"]) == 3
