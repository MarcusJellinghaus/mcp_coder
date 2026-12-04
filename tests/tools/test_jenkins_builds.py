"""Unit tests for tools/jenkins_builds.py (JenkinsClient mocked)."""

from __future__ import annotations

import argparse
import importlib
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo, JenkinsError
from mcp_coder.jenkins_operations import client as client_module
from mcp_coder.jenkins_operations.builds import VALID_STATUSES
from tests.tools.conftest import _FULL_CONFIG

_TOOL_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))

jenkins_builds = importlib.import_module("jenkins_builds")


def _build(job_path: str, number: int, status: str, ts: datetime) -> BuildInfo:
    folder, _, job_name = job_path.rpartition("/")
    return BuildInfo(
        job_path=job_path,
        folder=folder,
        job_name=job_name,
        number=number,
        status=status,
        timestamp=ts,
        duration_ms=1000,
        url=f"https://jenkins.example.com/job/{job_path}/{number}/",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    jenkins_builds.add_selection_args(parser, default_status=None)
    return parser


def test_parse_defaults() -> None:
    args = _parser().parse_args([])
    assert args.limit == 100
    assert args.job is None
    assert args.all_jobs is False
    assert args.status is None
    assert args.name_pattern is None


def test_parse_name_pattern_compiled() -> None:
    args = _parser().parse_args(["--name-pattern", r" - #\d+$"])
    assert args.name_pattern.search("proj - #12 - plan - #9")


def test_parse_invalid_name_pattern_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parser().parse_args(["--name-pattern", "("])
    assert exc_info.value.code == 2
    assert "invalid regex" in capsys.readouterr().err


def test_parse_status_list_lowercased() -> None:
    args = _parser().parse_args(["--status", "failure,ABORTED"])
    assert args.status == ["failure", "aborted"]


def test_parse_invalid_status_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parser().parse_args(["--status", "failed"])
    assert exc_info.value.code == 2
    err = capsys.readouterr().err
    for status in VALID_STATUSES:
        assert status in err


@pytest.mark.parametrize("limit", ["0", "-5"])
def test_parse_limit_below_one_exits_2(
    limit: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parser().parse_args(["--limit", limit])
    assert exc_info.value.code == 2
    assert "--limit" in capsys.readouterr().err


def test_help_lists_statuses_and_slow_warning(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        jenkins_builds.main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    for status in VALID_STATUSES:
        assert status in out
    assert "may be slow" in out


def test_main_passes_arguments(client: MagicMock) -> None:
    rc = jenkins_builds.main(
        ["--limit", "5", "--job", "A/B", "--status", "failure,unstable"]
    )
    assert rc == 0
    client.get_recent_builds.assert_called_once_with(
        limit=5, path="A/B", statuses=["failure", "unstable"], name_pattern=None
    )


def test_main_prints_table(
    client: MagicMock, capsys: pytest.CaptureFixture[str]
) -> None:
    ts1 = datetime(2026, 10, 1, 12, 30, tzinfo=UTC)
    ts2 = datetime(2026, 9, 30, 8, 5, tzinfo=UTC)
    client.get_recent_builds.return_value = [
        _build("Windows-Agents/CD/Rebuild", 42, "failure", ts1),
        _build("top-job", 7, "success", ts2),
    ]
    rc = jenkins_builds.main([])
    assert rc == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 3
    assert lines[0].split() == ["TIME", "STATUS", "FOLDER", "JOB", "BUILD", "NAME"]
    assert lines[1].startswith(ts1.astimezone().strftime("%Y-%m-%d %H:%M"))
    assert "failure" in lines[1]
    assert "Windows-Agents/CD" in lines[1]
    assert "Rebuild" in lines[1]
    assert lines[1].endswith("42")
    assert lines[2].startswith(ts2.astimezone().strftime("%Y-%m-%d %H:%M"))
    assert "top-job" in lines[2]
    assert lines[2].endswith("7")


def _repos(*paths: str) -> dict[str, object]:
    repos = {f"r{i}": {"executor_job_path": p} for i, p in enumerate(paths)}
    return {"coordinator": {"repos": repos}}


def test_job_and_all_jobs_exclusive() -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parser().parse_args(["--job", "A", "--all-jobs"])
    assert exc_info.value.code == 2


def test_default_job_from_config(
    client: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = _repos("W/Executor", "W/Executor")
    monkeypatch.setattr("mcp_coder.utils.repo_config.load_config", lambda: config)
    assert jenkins_builds.main([]) == 0
    assert client.get_recent_builds.call_args.kwargs["path"] == "W/Executor"
    assert "W/Executor" in capsys.readouterr().err


def test_several_configured_jobs_list_whole_server(
    client: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = _repos("W/Executor", "T/Other")
    monkeypatch.setattr("mcp_coder.utils.repo_config.load_config", lambda: config)
    assert jenkins_builds.main([]) == 0
    assert client.get_recent_builds.call_args.kwargs["path"] is None
    assert "T/Other, W/Executor" in capsys.readouterr().err


def test_explicit_job_and_all_jobs_ignore_config(
    client: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _repos("W/Executor")
    monkeypatch.setattr("mcp_coder.utils.repo_config.load_config", lambda: config)
    assert jenkins_builds.main(["--job", "A/B"]) == 0
    assert client.get_recent_builds.call_args.kwargs["path"] == "A/B"
    assert jenkins_builds.main(["--all-jobs"]) == 0
    assert client.get_recent_builds.call_args.kwargs["path"] is None


def test_main_prints_display_name(
    client: MagicMock, capsys: pytest.CaptureFixture[str]
) -> None:
    ts = datetime(2026, 10, 1, 12, 30, tzinfo=UTC)
    build = replace(
        _build("A/exec", 9, "failure", ts), display_name="proj - #12 - plan - #9"
    )
    client.get_recent_builds.return_value = [build]
    assert jenkins_builds.main([]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[1].endswith("proj - #12 - plan - #9")


def test_main_no_builds(client: MagicMock, capsys: pytest.CaptureFixture[str]) -> None:
    client.get_recent_builds.return_value = []
    assert jenkins_builds.main([]) == 0
    assert capsys.readouterr().out.strip() == "No builds found."


def test_main_jenkins_error(
    client: MagicMock, capsys: pytest.CaptureFixture[str]
) -> None:
    client.get_recent_builds.side_effect = JenkinsError("folder not found")
    assert jenkins_builds.main([]) == 1
    assert "folder not found" in capsys.readouterr().err


def test_main_missing_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        client_module,
        "get_jenkins_config",
        lambda: {**_FULL_CONFIG, "api_token": None},
    )
    client_cls = MagicMock()
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    assert jenkins_builds.main([]) == 1
    err = capsys.readouterr().err
    assert "JENKINS_TOKEN" in err
    assert "JENKINS_URL" not in err
    client_cls.assert_not_called()


def test_main_blank_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        client_module,
        "get_jenkins_config",
        lambda: {**_FULL_CONFIG, "api_token": "  "},
    )
    client_cls = MagicMock()
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    assert jenkins_builds.main([]) == 1
    err = capsys.readouterr().err
    assert "Jenkins not configured" in err
    assert "JENKINS_TOKEN" in err
    assert "Traceback" not in err
    client_cls.assert_not_called()


def test_main_malformed_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        client_module,
        "get_jenkins_config",
        lambda: {**_FULL_CONFIG, "server_url": "not a url"},
    )
    client_cls = MagicMock(side_effect=ValueError("Invalid Jenkins URL: not a url"))
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    assert jenkins_builds.main([]) == 1
    err = capsys.readouterr().err
    assert "Invalid Jenkins URL" in err
    assert "Traceback" not in err
