"""Unit tests for the watcher reading finished builds' logs through the LogCache."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations.log_cache import LogCache
from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools import watch_cli, watch_output
from tests.jenkins_tools.test_watch import (
    FakeClock,
    build,
    client_listing,
    label_log,
)

JOB = "Windows-Agents/Executor"
NOW = datetime(2026, 11, 26, 1, 0, tzinfo=UTC)


def run_watch(  # pylint: disable=too-many-arguments
    client: MagicMock,
    log_dir: Path,
    log_cache: LogCache | None,
    report: float = 120,
    since: float | None = None,
) -> str:
    clock = FakeClock()
    options = watch_output.Options(
        job=JOB,
        pattern=None,
        limit=30,
        interval=60,
        idle=5,
        stall=60,
        report=report,
        log_dir=log_dir,
        watch_only=False,
        since=since,
    )
    return str(
        jenkins_watch.watch(
            client,
            options,
            sleep=clock.sleep,
            now=clock.time,
            utcnow=lambda: NOW,
            log_cache=log_cache,
        )
    )


def test_finished_build_log_is_fetched_once(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "cache")
    client = client_listing([build(1, "success")])
    assert run_watch(client, tmp_path / "logs", cache) == "idle"
    client.get_console_output.assert_called_once_with(JOB, 1)
    fetch = MagicMock()
    text = cache.get(JOB, 1, True, fetch)
    fetch.assert_not_called()
    assert text == client.get_console_output.return_value


def test_running_build_log_is_never_cached(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "cache")
    client = client_listing([build(1, "running")])
    assert run_watch(client, tmp_path / "logs", cache, report=10) == "heartbeat"
    assert client.get_console_output.called
    assert not list((tmp_path / "cache").glob("*"))


def test_build_without_a_result_is_not_cached(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "cache")
    client = client_listing([build(1, "unknown")])
    run_watch(client, tmp_path / "logs", cache)
    assert client.get_console_output.called
    assert not cache.path(JOB, 1).exists()
    fetch = MagicMock(return_value="complete log")
    assert cache.get(JOB, 1, True, fetch) == "complete log"
    fetch.assert_called_once_with(JOB, 1)


def normalised(out: str) -> str:
    out = re.sub(r"^\[\d\d:\d\d:\d\d\] ", "", out, flags=re.MULTILINE)
    return re.sub(
        r"log: .*?jenkins_log_\S*?_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.txt",
        "log: <file>",
        out,
    )


def scenario_client() -> MagicMock:
    client = client_listing(
        [build(1, "success")],
        [build(2, "running"), build(1, "success")],
        [build(2, "success"), build(1, "success")],
    )
    client.get_console_output.return_value = label_log("status-07:code-review")
    return client


def test_output_is_the_same_with_and_without_a_cache(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plain_dir, cached_dir = tmp_path / "plain", tmp_path / "cached"
    plain_result = run_watch(scenario_client(), plain_dir, None)
    plain_out = capsys.readouterr().out
    cache = LogCache(tmp_path / "cache")
    cached_result = run_watch(scenario_client(), cached_dir, cache)
    cached_out = capsys.readouterr().out

    assert plain_result == cached_result == "idle"
    assert "label status-07:code-review" in plain_out
    assert normalised(plain_out) == normalised(cached_out)
    plain_files = sorted(p.read_bytes() for p in plain_dir.glob("jenkins_log_*.txt"))
    cached_files = sorted(p.read_bytes() for p in cached_dir.glob("jenkins_log_*.txt"))
    assert len(plain_files) == len(cached_files) > 0
    assert plain_files == cached_files
    assert cache.path(JOB, 1).exists()
    assert cache.path(JOB, 2).exists()


def test_look_back_reads_through_the_cache(tmp_path: Path) -> None:
    cache = LogCache(tmp_path / "cache")
    client = client_listing([build(1, "success")])
    client.get_console_output.return_value = label_log("status-06f:implementing-failed")
    assert run_watch(client, tmp_path / "logs", cache, since=120) == "unresolved"
    assert cache.path(JOB, 1).exists()


def test_main_passes_the_log_cache_to_the_watch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = object()
    seen: list[dict[str, Any]] = []

    def fake_watch(*_: object, **kwargs: Any) -> str:
        seen.append(kwargs)
        return "idle"

    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "open_log_cache", lambda: sentinel)
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    assert watch_cli.main(["--job", "A/Executor"]) == 0
    assert len(seen) == 1
    assert seen[0]["log_cache"] is sentinel


def test_inspect_opens_no_log_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = MagicMock()
    client.get_console_output.return_value = ""
    client.get_recent_builds.return_value = []
    opener = MagicMock()
    monkeypatch.setattr(watch_cli, "make_client", lambda: client)
    monkeypatch.setattr(watch_cli, "open_log_cache", opener)
    argv = ["--inspect", "7", "--job", "A/Executor", "--log-dir", str(tmp_path)]
    assert watch_cli.main(argv) == 0
    opener.assert_not_called()
    client.get_console_output.assert_called_once_with("A/Executor", 7)
