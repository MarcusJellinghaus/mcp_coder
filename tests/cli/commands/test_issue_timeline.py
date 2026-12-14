"""Tests for the `mcp-coder issue-timeline` command.

The repo resolver, the cwd remote lookup and ``load.load_timeline`` are
patched; no GitHub or Jenkins call is made.
"""

import argparse
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands import issue_timeline
from mcp_coder.cli.main import create_parser, main
from mcp_coder.mcp_workspace_github import RepoIdentifier
from mcp_coder.services.issue_timeline import load
from mcp_coder.services.issue_timeline.render import timeline_text
from mcp_coder.services.issue_timeline.timeline import IssueTimeline
from mcp_coder.utils.repo_config import RepoSection, RepoSectionNotFoundError

_NOW = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
_SECTION = RepoSection("mcp_coder", "https://github.com/owner/repo", "Jobs/Executor")


def _timeline(
    github_error: str | None = None,
    jenkins_error: str | None = None,
    github_not_found: bool = False,
    comments_error: str | None = None,
    pr_error: str | None = None,
) -> IssueTimeline:
    note = None if jenkins_error else "searched the newest 100 builds of Jobs/Executor"
    return IssueTimeline(
        (),
        _NOW,
        github_error,
        jenkins_error,
        note,
        comments_error,
        pr_error,
        github_not_found=github_not_found,
    )


@dataclass
class _FakeLoad:
    """Stand-in for ``load.load_timeline``: records calls, returns a scripted timeline."""

    timeline: IssueTimeline = field(default_factory=_timeline)
    calls: list[tuple[Any, ...]] = field(default_factory=list)

    def __call__(self, *args: Any) -> IssueTimeline:
        self.calls.append(args)
        return self.timeline


@pytest.fixture(name="fake_load")
def fake_load_fixture() -> Iterator[_FakeLoad]:
    fake = _FakeLoad()
    with patch.object(load, "load_timeline", fake):
        yield fake


@pytest.fixture(name="resolve")
def resolve_fixture() -> Iterator[MagicMock]:
    with patch.object(
        issue_timeline, "resolve_repo_section", return_value=_SECTION
    ) as mock:
        yield mock


@pytest.fixture(name="identifier")
def identifier_fixture() -> Iterator[MagicMock]:
    with patch.object(
        issue_timeline,
        "get_repository_identifier",
        return_value=RepoIdentifier("owner", "repo"),
    ) as mock:
        yield mock


def _args(*argv: str) -> argparse.Namespace:
    return create_parser().parse_args(["issue-timeline", *argv])


class TestParser:
    """Arguments of `issue-timeline`."""

    def test_defaults(self) -> None:
        args = _args("1827")
        assert args.command == "issue-timeline"
        assert args.issue == 1827
        assert args.repo is None
        assert args.json is False

    def test_repo_and_json(self) -> None:
        args = _args("5", "--repo", "x", "--json")
        assert args.issue == 5
        assert args.repo == "x"
        assert args.json is True

    @pytest.mark.parametrize(
        "argv",
        [[], ["abc"], ["1.5"], ["0"], ["-5"], ["--", "-5"]],
        ids=[
            "missing",
            "non-int",
            "float",
            "zero",
            "negative",
            "negative-after-dashes",
        ],
    )
    def test_invalid_issue_exits_2(self, argv: list[str]) -> None:
        with pytest.raises(SystemExit) as exc_info:
            _args(*argv)
        assert exc_info.value.code == 2


class TestRepoResolution:
    """Which repo values reach ``load_timeline``."""

    def test_repo_flag_uses_section(
        self,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        identifier: MagicMock,
    ) -> None:
        assert issue_timeline.execute_issue_timeline(_args("7", "--repo", "x")) == 0
        resolve.assert_called_once_with("x")
        identifier.assert_not_called()
        (call,) = fake_load.calls
        name, url, job, number, paused_until, now = call
        assert (name, url, job, number) == (
            "mcp_coder",
            "https://github.com/owner/repo",
            "Jobs/Executor",
            7,
        )
        assert paused_until is None
        assert isinstance(now, datetime)
        assert now.tzinfo is not None

    def test_cwd_remote_with_section(
        self,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        identifier: MagicMock,
    ) -> None:
        assert issue_timeline.execute_issue_timeline(_args("7")) == 0
        identifier.assert_called_once()
        resolve.assert_called_once_with("owner/repo")
        assert fake_load.calls[0][:3] == (
            "mcp_coder",
            "https://github.com/owner/repo",
            "Jobs/Executor",
        )

    def test_cwd_remote_without_section(
        self,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        identifier: MagicMock,
    ) -> None:
        resolve.side_effect = RepoSectionNotFoundError(
            "No coordinator section matches --repo 'owner/repo' "
            "(configured sections: none)"
        )
        assert issue_timeline.execute_issue_timeline(_args("7")) == 0
        assert fake_load.calls[0][:4] == (
            "owner/repo",
            "https://github.com/owner/repo",
            None,
            7,
        )

    def test_cwd_remote_with_broken_config_exits_2(
        self,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        identifier: MagicMock,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        resolve.side_effect = ValueError("Invalid TOML in config.toml: line 3")
        with caplog.at_level(logging.ERROR):
            assert issue_timeline.execute_issue_timeline(_args("7")) == 2
        assert "Invalid TOML in config.toml" in caplog.text
        assert not fake_load.calls
        assert capsys.readouterr().out == ""

    def test_no_origin_exits_2(
        self,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        identifier: MagicMock,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        identifier.return_value = None
        with caplog.at_level(logging.ERROR):
            assert issue_timeline.execute_issue_timeline(_args("7")) == 2
        assert "run from the repo root or pass --repo" in caplog.text
        resolve.assert_not_called()
        assert not fake_load.calls
        assert capsys.readouterr().out == ""

    def test_unknown_repo_exits_2(
        self,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        identifier: MagicMock,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        resolve.side_effect = RepoSectionNotFoundError(
            "No coordinator section matches --repo 'nope' (configured sections: a)"
        )
        with caplog.at_level(logging.ERROR):
            assert (
                issue_timeline.execute_issue_timeline(_args("7", "--repo", "nope")) == 2
            )
        assert "No coordinator section matches --repo 'nope'" in caplog.text
        assert not fake_load.calls
        assert capsys.readouterr().out == ""


class TestOutputAndExitCode:
    """Printed output and the exit code derived from the timeline."""

    @pytest.mark.parametrize(
        ("timeline", "expected"),
        [
            (_timeline(), 0),
            (_timeline(github_error="boom"), 0),
            (_timeline(jenkins_error="Jenkins not configured: no URL"), 0),
            (
                _timeline(
                    github_error="boom",
                    jenkins_error="down",
                    comments_error="boom",
                    pr_error="boom",
                ),
                1,
            ),
            (_timeline(github_error="boom", jenkins_error="down"), 0),
            (
                _timeline(
                    github_error="boom", jenkins_error="down", comments_error="boom"
                ),
                0,
            ),
            (_timeline(github_error="404 Not Found", github_not_found=True), 1),
        ],
        ids=[
            "both-ok",
            "github-failed",
            "jenkins-failed",
            "all-parts-failed",
            "comments-loaded",
            "prs-loaded",
            "issue-not-found",
        ],
    )
    def test_exit_code(
        self,
        timeline: IssueTimeline,
        expected: int,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        fake_load.timeline = timeline
        assert (
            issue_timeline.execute_issue_timeline(_args("7", "--repo", "x")) == expected
        )
        assert capsys.readouterr().out == timeline_text(timeline) + "\n"

    def test_json_output(
        self,
        fake_load: _FakeLoad,
        resolve: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert (
            issue_timeline.execute_issue_timeline(_args("7", "--repo", "x", "--json"))
            == 0
        )
        data = json.loads(capsys.readouterr().out)
        assert data["kind"] == "IssueTimeline"
        assert data["github_not_found"] is False


def test_main_routes_to_execute_issue_timeline() -> None:
    with (
        patch("sys.argv", ["mcp-coder", "issue-timeline", "5"]),
        patch.object(
            issue_timeline, "execute_issue_timeline", return_value=0
        ) as execute,
    ):
        assert main() == 0
    execute.assert_called_once()
    assert execute.call_args.args[0].issue == 5
