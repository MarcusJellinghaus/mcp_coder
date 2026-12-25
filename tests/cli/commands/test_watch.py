"""Tests for ``mcp-coder watch``: arguments, start checks and exit codes.

The watch itself (``hub.core.watch.run_watch``) is replaced by a recorder;
its lines are tested in ``tests/hub/core/watch/``. Config comes from a
temporary config.toml; the GitHub token, the git remote and the Jenkins client
are patched.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands import watch
from mcp_coder.cli.main import create_parser, main
from mcp_coder.hub.core import watch as core_watch
from mcp_coder.hub.core.watch import Entry, WatchOptions
from mcp_coder.jenkins_operations import client as jenkins_client
from mcp_coder.mcp_workspace_github import RepoIdentifier
from mcp_coder.utils import repo_config, user_config
from mcp_coder.utils.tee_output import tee_output

CONFIG = """
[coordinator.repos.mcp_coder]
repo_url = "https://github.com/me/mcp_coder.git"
executor_job_path = "Windows-Agents/Executor"

[coordinator.repos.dup]
repo_url = "https://github.com/owner/repo.git"
executor_job_path = "Windows-Agents/Executor"

[coordinator.repos.other]
repo_url = "https://github.com/owner/repo.git"
executor_job_path = "Windows-Agents/Executor"

[coordinator.repos.enterprise]
repo_url = "https://ghe.example.com/ent/proj.git"
executor_job_path = "Windows-Agents/Executor"

[coordinator.repos.nourl]
executor_job_path = "Windows-Agents/Executor"

[coordinator.repos.badurl]
repo_url = "not a url"
executor_job_path = "Windows-Agents/Executor"

[coordinator.repos.nojob]
repo_url = "https://github.com/owner/nojob.git"
"""

JENKINS = """
[jenkins]
server_url = "https://jenkins.example.com"
username = "me"
api_token = "secret"
"""

ME = RepoIdentifier.from_full_name("me/mcp_coder")


class Recorder:
    """Stand-in for ``run_watch``: records the options, runs ``body``."""

    def __init__(self) -> None:
        self.calls: list[WatchOptions] = []
        self.body: Callable[[], int] = lambda: 0

    def __call__(self, options: WatchOptions) -> int:
        self.calls.append(options)
        return self.body()


@pytest.fixture(name="config_path")
def fixture_config_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A temporary config.toml with the repo sections and Jenkins settings."""
    path = tmp_path / "config.toml"
    path.write_text(CONFIG + JENKINS, encoding="utf-8")
    monkeypatch.setattr(user_config, "get_config_file_path", lambda: path)
    for name in ("JENKINS_URL", "JENKINS_USER", "JENKINS_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    return path


@pytest.fixture(name="remote")
def fixture_remote(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """The git remote of the current folder: ``me/mcp_coder``."""
    mock = MagicMock(return_value=ME)
    monkeypatch.setattr(watch, "get_repository_identifier", mock)
    return mock


@pytest.fixture(name="jenkins")
def fixture_jenkins(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """``create_jenkins_client`` without a client object being built."""
    mock = MagicMock()
    monkeypatch.setattr(watch, "create_jenkins_client", mock)
    return mock


@pytest.fixture(name="run")
def fixture_run(
    monkeypatch: pytest.MonkeyPatch,
    config_path: Path,
    remote: MagicMock,
    jenkins: MagicMock,
) -> Recorder:
    """A GitHub token and a recording ``run_watch``."""
    del config_path, remote, jenkins
    monkeypatch.setattr(watch, "get_github_token", lambda: "token")
    recorder = Recorder()
    monkeypatch.setattr(core_watch, "run_watch", recorder)
    return recorder


def _args(*argv: str) -> argparse.Namespace:
    parser = create_parser()
    args = parser.parse_args(["watch", *argv])
    watch.validate_watch(args, parser)
    return args


def _execute(*argv: str) -> int:
    return watch.execute_watch(_args(*argv))


def _main(*argv: str) -> int:
    with patch.object(sys, "argv", ["mcp-coder", "watch", *argv]):
        return main()


def _error_lines(err: str) -> list[str]:
    return [line for line in err.splitlines() if line]


class TestArguments:
    """WC-07, WC-08: argparse errors, exit 2, no stdout line."""

    @pytest.mark.parametrize(
        "argv",
        [
            ["--issue", "43", "--issues", "43"],
            ["--issue", "43", "--epic", "5"],
            ["--issue", "43", "--since", "30"],
            ["--since", "0"],
            ["--since", "abc"],
            ["--since", "25:00"],
            ["--repo", "other"],
            ["--issue", "0"],
            ["--idle", "0"],
        ],
    )
    def test_wc07_bad_arguments_exit_2(
        self, argv: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as exc_info:
            _main(*argv)
        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "usage:" in captured.err

    @pytest.mark.parametrize(
        "argv", [["--job", "A/Executor"], ["--limit", "30"], ["--interval", "15"]]
    )
    def test_wc08_dropped_options_are_unrecognized(
        self, argv: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as exc_info:
            _main(*argv)
        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "unrecognized arguments" in captured.err

    @pytest.mark.parametrize(
        ("argv", "flag"),
        [
            (["--epic", "40", "--issues", "12"], "--issues"),
            (["--epic", "40", "--watch-only"], "--watch-only"),
            (["--epic", "40", "--since", "30"], "--since"),
            (["--epic", "40", "--log-dir", "x"], "--log-dir"),
        ],
    )
    def test_wx44_flag_not_allowed_with_epic_exit_2(
        self, argv: list[str], flag: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as exc_info:
            _main(*argv)
        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"argument {flag}: not allowed with argument --epic" in captured.err

    def test_epic_with_the_default_log_dir_is_valid(self) -> None:
        args = _args("--epic", "40", "--log-dir", ".scratch")
        assert args.log_dir == Path(".scratch")

    @pytest.mark.parametrize(
        "argv",
        [["--issues", "12", "--watch-only"], ["--issues", "12", "--log-dir", "x"]],
    )
    def test_issues_keeps_watch_only_and_log_dir(self, argv: list[str]) -> None:
        args = _args(*argv)
        assert args.issues == "12"

    def test_repo_with_epic_is_valid(self) -> None:
        args = _args("--repo", "other", "--epic", "5")
        assert args.repo == "other"
        assert args.epic == 5

    def test_defaults(self) -> None:
        args = _args()
        assert args.idle == 20.0
        assert args.stall == 60.0
        assert args.report == 120.0
        assert args.log_dir == Path(".scratch")
        assert args.output is None
        assert args.watch_only is False
        assert args.since is None
        assert args.follow is None
        assert args.important_only is False


# One argv per WATCH_DEFAULTS key, each moving that option off its default.
FOLLOW_OTHER_OPTIONS: dict[str, list[str]] = {
    "issue": ["--issue", "43"],
    "issues": ["--issues", "43"],
    "epic": ["--epic", "5"],
    "repo": ["--repo", "other"],
    "idle": ["--idle", "5"],
    "stall": ["--stall", "5"],
    "report": ["--report", "5"],
    "output": ["--output", "x.out"],
    "watch_only": ["--watch-only"],
    "since": ["--since", "30"],
    "log_dir": ["--log-dir", "logs"],
}


class TestFollow:
    """``--follow FILE``: alone, no hub import, crash exit 1."""

    def test_other_options_cover_every_default(self) -> None:
        assert FOLLOW_OTHER_OPTIONS.keys() == watch.WATCH_DEFAULTS.keys()

    @pytest.mark.parametrize(
        "argv", FOLLOW_OTHER_OPTIONS.values(), ids=FOLLOW_OTHER_OPTIONS.keys()
    )
    def test_follow_with_another_option_exit_2(
        self, argv: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as exc_info:
            _main("--follow", "f.out", *argv)
        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "--follow" in captured.err

    def test_follow_allows_log_level(self) -> None:
        parser = create_parser()
        args = parser.parse_args(["--log-level", "DEBUG", "watch", "--follow", "f.out"])
        watch.validate_watch(args, parser)
        assert args.follow == Path("f.out")

    def test_follow_dispatches_without_hub_import(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        file = tmp_path / "watch_1.out"
        file.write_text(
            "[10:00:00] #12 running\n  log: x\n[10:00:01] RESULT: idle\n",
            encoding="utf-8",
        )
        # An import of either module now raises ImportError.
        monkeypatch.setitem(sys.modules, "mcp_coder.hub.core.watch", None)
        monkeypatch.setitem(sys.modules, "mcp_coder.hub.core.repos", None)
        assert _execute("--follow", str(file)) == 0
        assert capsys.readouterr().out == (
            "[10:00:00] #12 running\n[10:00:01] RESULT: idle\n"
        )

    def test_follow_crash_exit_1(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def crash(file: Path, **kwargs: object) -> int:
            del file, kwargs
            raise RuntimeError("boom")

        monkeypatch.setattr(watch, "follow", crash)
        assert _execute("--follow", "f.out") == 1
        assert "mcp-coder watch: crashed: boom" in capsys.readouterr().err

    def test_important_only_without_follow_exit_2(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as exc_info:
            _main("--important-only")
        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "--important-only" in captured.err

    def test_important_only_with_follow_is_valid(self) -> None:
        args = _args("--follow", "f.out", "--important-only")
        assert args.follow == Path("f.out")
        assert args.important_only is True

    def test_important_only_hides_noise_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        file = tmp_path / "watch_1.out"
        file.write_text(
            "[10:00:00] still watching\n[10:00:01] RESULT: idle\n",
            encoding="utf-8",
        )
        assert _execute("--follow", str(file), "--important-only") == 0
        assert capsys.readouterr().out == "[10:00:01] RESULT: idle\n"


class TestStartChecks:
    """Start checks: no stdout line, the engine does not start."""

    def test_wc16_no_github_token_exit_2(
        self,
        run: Recorder,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr(watch, "get_github_token", lambda: None)
        assert _execute("--issue", "43") == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "GitHub token" in captured.err
        assert not run.calls

    def test_wc06_jenkins_not_configured_exit_3(
        self,
        run: Recorder,
        config_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        config_path.write_text(
            CONFIG + '[jenkins]\nserver_url = "https://j"\nusername = "me"\n',
            encoding="utf-8",
        )
        monkeypatch.setenv("JENKINS_TOKEN", " ")
        monkeypatch.setattr(
            watch, "create_jenkins_client", jenkins_client.create_jenkins_client
        )
        assert _execute("--issue", "43") == 3
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "Jenkins not configured" in captured.err
        assert "JENKINS_TOKEN" in captured.err
        assert "RESULT:" not in captured.err
        assert not run.calls

    def test_wc09_existing_output_file_exit_2(
        self, run: Recorder, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        output = tmp_path / "watch.out"
        output.write_text("old\n", encoding="utf-8")
        assert _execute("--issue", "43", "--output", str(output)) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"--output: {output} exists" in captured.err
        assert output.read_text(encoding="utf-8") == "old\n"
        assert not run.calls

    def test_wc10_output_file_holds_the_stdout_lines(
        self,
        run: Recorder,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)

        def body() -> int:
            print("[10:00:00] label: status-07:code-review")
            print("  label: status-06:implementing → status-07:code-review")
            print("[10:00:00] RESULT: your-turn status-07:code-review")
            return 0

        run.body = body
        assert _execute("--issue", "43", "--output", "run/watch_1.out") == 0
        out = capsys.readouterr().out
        assert out.count("\n") == 3
        written = (tmp_path / "run" / "watch_1.out").read_text(encoding="utf-8")
        assert written == out

    @pytest.mark.parametrize(
        ("argv", "expected"),
        [
            (
                ["--issue", "43", "--repo", "nosuch"],
                "--repo nosuch: No coordinator section matches --repo 'nosuch'",
            ),
            (["--issue", "43", "--repo", "nourl"], "--repo nourl: repo_url missing"),
            (["--issue", "43", "--repo", "badurl"], "--repo badurl: "),
            (["--issue", "43", "--repo", "nojob"], "nojob: executor_job_path missing"),
        ],
        ids=["no-section", "no-repo-url", "invalid-repo-url", "no-executor-job"],
    )
    def test_wc17_section_problems_exit_2(
        self,
        run: Recorder,
        jenkins: MagicMock,
        argv: list[str],
        expected: str,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert _execute(*argv) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"mcp-coder watch: error: {expected}" in captured.err
        assert not run.calls
        jenkins.assert_not_called()

    def test_wc17_repo_without_repo_url_is_reported_from_the_registry(
        self,
        run: Recorder,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        resolve = MagicMock(wraps=repo_config.resolve_repo_section)
        monkeypatch.setattr(watch, "resolve_repo_section", resolve)
        assert _execute("--issue", "43", "--repo", "nourl") == 2
        assert _error_lines(capsys.readouterr().err) == [
            "mcp-coder watch: error: --repo nourl: repo_url missing"
        ]
        resolve.assert_not_called()
        assert not run.calls

    def test_wc17_git_remote_without_section_exit_2(
        self,
        run: Recorder,
        remote: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        remote.return_value = RepoIdentifier.from_full_name("me/unknown")
        assert _execute("--issue", "43") == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "no [coordinator.repos.*] section for me/unknown" in captured.err
        assert not run.calls

    @pytest.mark.parametrize(
        "issues", ["43,owner/other#5", "owner/other#5", "owner/other#5,owner/other#6"]
    )
    def test_wc63_entry_without_section_exit_2(
        self, run: Recorder, issues: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _execute("--issues", issues) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert (
            "owner/other#5: no [coordinator.repos.*] section for owner/other"
            in captured.err
        )
        assert "unwatched" not in captured.err
        assert not run.calls

    @pytest.mark.parametrize(
        ("argv", "expected"),
        [
            (["--issues", ""], "--issues: "),
            (["--issues", ","], "--issues: "),
            (["--issues", "abc"], "--issues: invalid entry 'abc'"),
            (["--issues", "#12"], "--issues: invalid entry '#12'"),
            (["--issues", "a/b/c#1"], "--issues: invalid entry 'a/b/c#1'"),
            (["--issues", "a/b#"], "--issues: invalid entry 'a/b#'"),
            (["--issues", "12x"], "--issues: invalid entry '12x'"),
            (["--issues", "12", "--repo", "nosuch"], "--repo nosuch: "),
            (["--issues", "12", "--repo", "nourl"], "--repo nourl: repo_url missing"),
            (["--epic", "5", "--repo", "nosuch"], "--repo nosuch: "),
        ],
    )
    def test_wc70_bad_issues_or_repo_exit_2(
        self,
        run: Recorder,
        jenkins: MagicMock,
        argv: list[str],
        expected: str,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert _execute(*argv) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"mcp-coder watch: error: {expected}" in captured.err
        jenkins.assert_not_called()
        assert not run.calls

    @pytest.mark.parametrize(
        "argv",
        [["--issues", "12"], ["--epic", "5"], ["--issue", "12"]],
    )
    def test_wc70_bare_entry_without_repo_and_remote_exit_2(
        self,
        run: Recorder,
        remote: MagicMock,
        jenkins: MagicMock,
        argv: list[str],
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        remote.return_value = None
        assert _execute(*argv) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "origin" in captured.err
        jenkins.assert_not_called()
        assert not run.calls

    @pytest.mark.parametrize("repo", ["nourl", "badurl"])
    def test_wc70_broken_repo_with_a_bare_entry_exit_2(
        self, run: Recorder, repo: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _execute("--issues", "owner/repo#12,12", "--repo", repo) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"mcp-coder watch: error: --repo {repo}: " in captured.err
        assert not run.calls


class TestOptions:
    """The ``WatchOptions`` handed to ``run_watch``."""

    def test_wc39_issue_repo_from_the_git_remote(self, run: Recorder) -> None:
        assert _execute("--issue", "43") == 0
        assert run.calls == [
            WatchOptions(mode="issue", entries=(Entry("", ("me/mcp_coder", 43)),))
        ]

    def test_issue_with_repo_owner_slash_repo(self, run: Recorder) -> None:
        assert _execute("--issue", "7", "--repo", "Owner/Repo") == 0
        assert run.calls[0].entries == (Entry("", ("owner/repo", 7)),)

    def test_wc69_spelling_dedupe_and_case(self, run: Recorder) -> None:
        assert _execute("--issues", " 43 , ,Owner/Repo#12,me/mcp_coder#43") == 0
        assert run.calls == [
            WatchOptions(
                mode="issues",
                entries=(
                    Entry("43", ("me/mcp_coder", 43)),
                    Entry("Owner/Repo#12", ("owner/repo", 12)),
                ),
            )
        ]

    def test_wc69_enterprise_host(self, run: Recorder) -> None:
        assert _execute("--issues", "ent/proj#3") == 0
        assert run.calls[0].entries == (Entry("ent/proj#3", ("ent/proj", 3)),)

    def test_wc69_unknown_repo_is_fine_without_bare_entries(
        self, run: Recorder
    ) -> None:
        assert _execute("--issues", "owner/repo#12", "--repo", "nosuch") == 0
        assert run.calls[0].entries == (Entry("owner/repo#12", ("owner/repo", 12)),)

    @pytest.mark.parametrize("repo", ["nourl", "badurl"])
    def test_wc69_broken_repo_is_fine_without_bare_entries(
        self, run: Recorder, repo: str
    ) -> None:
        assert _execute("--issues", "owner/repo#12", "--repo", repo) == 0
        assert run.calls[0].entries == (Entry("owner/repo#12", ("owner/repo", 12)),)

    def test_wc69_repo_wins_over_a_section_with_the_same_repo_url(
        self, config_path: Path
    ) -> None:
        del config_path
        entries = watch.parse_entries("12", "other", Path.cwd())
        assert [(name, section.name, n) for name, section, n in entries] == [
            ("12", "other", 12)
        ]

    def test_parse_entries_dedupes_by_section_and_number(
        self, config_path: Path, remote: MagicMock
    ) -> None:
        del config_path, remote
        entries = watch.parse_entries("43,me/MCP_coder#43,43", None, Path.cwd())
        assert [(name, section.name, n) for name, section, n in entries] == [
            ("43", "mcp_coder", 43)
        ]

    def test_all_mode_watches_the_repos_with_an_executor_job(
        self, run: Recorder
    ) -> None:
        assert _execute() == 0
        options = run.calls[0]
        assert options.mode == "all"
        assert options.entries == ()
        assert options.repos == frozenset({"mcp_coder", "dup", "other", "enterprise"})

    def test_exit_code_is_the_watch_result(self, run: Recorder) -> None:
        run.body = lambda: 3
        assert _execute("--issue", "43") == 3


class TestRunFolder:
    """Epic mode: the run folder is created and handed over as the log dir."""

    @pytest.fixture(autouse=True)
    def _cwd(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.chdir(tmp_path)

    def test_epic_mode_with_timers(self, run: Recorder) -> None:
        argv = ["--epic", "5", "--idle", "5", "--stall", "30", "--report", "90"]
        assert _execute(*argv) == 0
        assert run.calls == [
            WatchOptions(
                mode="epic",
                epic=("me/mcp_coder", 5),
                idle=timedelta(minutes=5),
                stall=timedelta(minutes=30),
                report=timedelta(minutes=90),
                log_dir=Path(".scratch/epic_run_5"),
            )
        ]

    def test_wc102_default_log_dir_is_replaced_by_the_run_folder(
        self, run: Recorder, tmp_path: Path
    ) -> None:
        assert _execute("--epic", "40", "--log-dir", ".scratch") == 0
        assert run.calls[0].log_dir == Path(".scratch/epic_run_40")
        assert (tmp_path / ".scratch" / "epic_run_40").is_dir()

    def test_wc102_folder_created_before_output_is_opened(
        self,
        run: Recorder,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        folder = tmp_path / ".scratch" / "epic_run_40"
        seen: list[bool] = []

        def tee(path: Path) -> object:
            seen.append(folder.is_dir())
            return tee_output(path)

        monkeypatch.setattr(watch, "tee_output", tee)

        def body() -> int:
            print("[10:00:00] watching none; 0 builds known")
            return 0

        run.body = body
        output = ".scratch/epic_run_40/watch_1.out"
        assert _execute("--epic", "40", "--output", output) == 0
        assert seen == [True]
        assert run.calls[0].log_dir == Path(".scratch/epic_run_40")
        assert (folder / "watch_1.out").read_text(encoding="utf-8") == (
            capsys.readouterr().out
        )

    def test_wc102_existing_folder_is_reused(
        self, run: Recorder, tmp_path: Path
    ) -> None:
        folder = tmp_path / ".scratch" / "epic_run_40"
        folder.mkdir(parents=True)
        text = 'version = 1\nheld = ["43"]\n'
        (folder / "run.toml").write_text(text, encoding="utf-8")
        assert _execute("--epic", "40") == 0
        assert run.calls[0].log_dir == Path(".scratch/epic_run_40")
        assert (folder / "run.toml").read_text(encoding="utf-8") == text

    def test_wc102_epic_in_another_repo(self, run: Recorder, tmp_path: Path) -> None:
        assert _execute("--epic", "12", "--repo", "other") == 0
        assert run.calls[0].epic == ("owner/repo", 12)
        assert run.calls[0].log_dir == Path(".scratch/epic_run_owner_repo_12")
        assert (tmp_path / ".scratch" / "epic_run_owner_repo_12").is_dir()

    def test_wc102_no_git_remote_gives_the_long_form(
        self, run: Recorder, remote: MagicMock
    ) -> None:
        remote.return_value = None
        assert _execute("--epic", "12", "--repo", "other") == 0
        assert run.calls[0].log_dir == Path(".scratch/epic_run_owner_repo_12")

    def test_other_modes_keep_log_dir(self, run: Recorder, tmp_path: Path) -> None:
        assert _execute("--issues", "43", "--log-dir", "logs_x") == 0
        assert run.calls[0].log_dir == Path("logs_x")
        assert not (tmp_path / ".scratch").exists()


class TestCrash:
    """A crash inside the watch ends with exit 1; logging is restored."""

    def test_crash_in_run_watch_exit_1(
        self, run: Recorder, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def body() -> int:
            raise RuntimeError("boom")

        run.body = body
        assert _execute("--issue", "43") == 1
        assert "mcp-coder watch: crashed: boom" in capsys.readouterr().err

    def test_logging_is_off_during_the_run_and_restored_after(
        self, run: Recorder
    ) -> None:
        levels: list[int] = []

        def body() -> int:
            levels.append(logging.root.manager.disable)
            return 0

        run.body = body
        assert _execute("--issue", "43") == 0
        assert levels == [logging.ERROR]
        assert logging.root.manager.disable == logging.NOTSET

    def test_main_routes_to_execute_watch(self) -> None:
        with patch.object(watch, "execute_watch", return_value=0) as execute:
            assert _main("--issue", "5") == 0
        execute.assert_called_once()
        assert execute.call_args.args[0].issue == 5
