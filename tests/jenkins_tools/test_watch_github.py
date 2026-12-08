"""Unit tests for the watcher's GitHub check (check, client and clock faked)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.console_log import IssueRead
from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools import watch_labels, watch_output
from tests.jenkins_tools.test_watch import (
    FakeClock,
    build,
    client_listing,
    label_log,
)

GitHubReadError = watch_labels.GitHubReadError

# A finished build() starts at midnight and runs one minute.
BUILD_END = datetime(2026, 11, 26, tzinfo=UTC) + timedelta(minutes=1)
NEWER = BUILD_END + timedelta(minutes=1)
OLDER = BUILD_END - timedelta(minutes=1)


def finished(number: int, status: str = "success") -> BuildInfo:
    return dataclasses.replace(build(number, status), duration_ms=60_000)


def issue(
    *names: str,
    closed: bool = False,
    updated_at: datetime = NEWER,
    dependency_blocked: bool = False,
) -> Any:
    return IssueRead(list(names), closed, updated_at, dependency_blocked)


class FakeGitHub:
    """GitHub check: ``reads`` and ``waiting`` in turn, then the last forever."""

    def __init__(
        self, clock: FakeClock, reads: list[Any], waiting: list[bool] | None = None
    ) -> None:
        self.clock = clock
        self.reads = list(reads)
        self.waiting = list(waiting or [False])
        self.executor_job = "Windows-Agents/Executor"
        self.read_times: list[float] = []

    def read(self) -> Any:
        self.read_times.append(self.clock.now)
        item = self.reads.pop(0) if len(self.reads) > 1 else self.reads[0]
        if isinstance(item, Exception):
            raise item
        if isinstance(item, IssueRead):
            return dataclasses.replace(item, read_at=self.clock.utc())
        return item

    def waiting_build(self, _client: object) -> bool:
        return self.waiting.pop(0) if len(self.waiting) > 1 else self.waiting[0]


def run(
    client: MagicMock,
    tmp_path: Path,
    clock: FakeClock,
    github: FakeGitHub,
    idle: float = 20,
    watch_only: bool = False,
) -> str:
    options = watch_output.Options(
        job="Windows-Agents/Executor",
        pattern=None,
        limit=30,
        interval=60,
        idle=idle,
        stall=600,
        report=600,
        log_dir=tmp_path / "logs",
        watch_only=watch_only,
        issue=43,
    )
    return str(
        jenkins_watch.watch(
            client,
            options,
            sleep=clock.sleep,
            now=clock.time,
            utcnow=clock.utc,
            github=cast(watch_labels.GitHubCheck, github),
        )
    )


def ends_on(label: str) -> MagicMock:
    """Client: build 1 runs at the start, finishes at minute 1 on ``label``."""
    client = client_listing([build(1, "running")], [finished(1)])
    client.get_console_output.return_value = label_log(label)
    return client


def last_line(out: str) -> str:
    return out.rstrip().splitlines()[-1]


def test_bot_label_unchanged_on_github_is_stuck(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-06:implementing")])
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "stuck"
    assert clock.now == 60 + 600  # label seen at minute 1, then ten quiet minutes
    out = capsys.readouterr().out
    assert "label: status-06:implementing" in out
    assert last_line(out).endswith("RESULT: stuck status-06:implementing")


def test_waiting_executor_build_restarts_the_timer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-08:ready-pr")], waiting=[True, False])
    client = ends_on("status-08:ready-pr")
    assert run(client, tmp_path, clock, github) == "stuck"
    assert clock.now == 60 + 2 * 600
    out = capsys.readouterr().out
    assert "executor build waits for an agent; timer restarted" in out
    assert last_line(out).endswith("RESULT: stuck status-08:ready-pr")


def test_pr_created_then_review_comments_on_github_is_your_turn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    reads = [issue("status-10:pr-created"), issue("status-91:pr-review-comments")]
    github = FakeGitHub(clock, reads)
    client = ends_on("status-10:pr-created")
    assert run(client, tmp_path, clock, github) == "your-turn"
    assert github.read_times == [60, 360]
    out = capsys.readouterr().out
    assert "PR created" in out
    assert "next: /pr_comment_triage" in out
    assert last_line(out).endswith("RESULT: your-turn status-91:pr-review-comments")


def test_pr_created_unchanged_is_your_turn_when_the_timer_fires(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-10:pr-created")])
    client = ends_on("status-10:pr-created")
    assert run(client, tmp_path, clock, github) == "your-turn"
    assert clock.now == 60 + 600
    out = capsys.readouterr().out
    assert "PR created" in out
    assert last_line(out).endswith("RESULT: your-turn status-10:pr-created")


@pytest.mark.parametrize(
    ("read", "expected"),
    [
        (issue("status-06:implementing", closed=True), "done closed"),
        (issue("status-99:merged"), "done status-99:merged"),
        (issue("status-42:unknown"), "your-turn status-42:unknown"),
        (
            issue("status-06:implementing", "Blocked"),
            "your-turn status-06:implementing (Blocked)",
        ),
        (
            issue("status-06:implementing", "status-07:code-review"),
            "your-turn status-06:implementing,status-07:code-review",
        ),
    ],
)
def test_github_read_after_a_build_decides(
    read: Any, expected: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [read])
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github) == expected.split()[0]
    assert clock.now == 60
    assert last_line(capsys.readouterr().out).endswith(f"RESULT: {expected}")


def test_open_native_blocker_on_a_bot_pickup_label_is_your_turn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    read = issue("status-02:awaiting-planning", dependency_blocked=True)
    github = FakeGitHub(clock, [read])
    client = ends_on("status-02:awaiting-planning")
    assert run(client, tmp_path, clock, github) == "your-turn"
    assert clock.now == 60
    assert last_line(capsys.readouterr().out).endswith(
        "RESULT: your-turn status-02:awaiting-planning (blocked by dependency)"
    )


@pytest.mark.parametrize(
    ("read", "expected"),
    [
        (
            issue("status-06:implementing", "blocked", updated_at=OLDER),
            "your-turn status-07:code-review (blocked)",
        ),
        (issue("status-06:implementing", closed=True, updated_at=OLDER), "done closed"),
        (
            issue("status-06:implementing", updated_at=OLDER),
            "your-turn status-07:code-review",
        ),
    ],
)
def test_lagging_read_keeps_the_log_label_with_its_ignore_labels_and_state(
    read: Any, expected: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [read])
    client = ends_on("status-07:code-review")
    assert run(client, tmp_path, clock, github) == expected.split()[0]
    assert last_line(capsys.readouterr().out).endswith(f"RESULT: {expected}")


def test_lagging_read_does_not_override_a_bot_label(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-07:code-review", updated_at=OLDER)])
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "stuck"
    assert last_line(capsys.readouterr().out).endswith(
        "RESULT: stuck status-06:implementing"
    )


def test_no_status_label_in_two_reads_is_your_turn_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue()])
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "your-turn"
    assert github.read_times == [60, 360]
    assert last_line(capsys.readouterr().out).endswith("RESULT: your-turn none")


def test_no_status_label_in_one_read_keeps_watching(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue(), issue("status-06:implementing")])
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "stuck"
    out = capsys.readouterr().out
    assert "your-turn" not in out
    assert last_line(out).endswith("RESULT: stuck status-06:implementing")


def test_lagging_empty_read_does_not_count_towards_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    reads = [issue(updated_at=OLDER), issue(), issue("status-07:code-review")]
    github = FakeGitHub(clock, reads)
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "your-turn"
    assert github.read_times == [60, 360, 660]
    assert last_line(capsys.readouterr().out).endswith(
        "RESULT: your-turn status-07:code-review"
    )


def test_build_starting_when_the_timer_fires_keeps_watching(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-06:implementing")])
    # Polls each minute: build 1 ends at minute 1, build 2 starts at minute 11,
    # when the ten quiet minutes are up, and fails at minute 12.
    client = client_listing(
        [build(1, "running")],
        *[[finished(1)]] * 10,
        [build(2, "running"), finished(1)],
        [build(2, "unstable"), finished(1)],
    )
    client.get_console_output.return_value = label_log("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "problem"
    assert clock.now == 720
    assert "stuck" not in capsys.readouterr().out


def test_failing_read_warns_once_and_falls_back_to_idle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [GitHubReadError("rate limited")])
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github, idle=5) == "idle"
    assert len(github.read_times) >= 2  # retried
    out = capsys.readouterr().out
    assert out.count("GitHub check failed: rate limited") == 1
    assert "watching the logs only" in out


def test_failing_reads_never_end_in_jenkins_error(tmp_path: Path) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [GitHubReadError("down")])
    client = client_listing([])
    assert run(client, tmp_path, clock, github, idle=30) == "idle"
    assert len(github.read_times) == 7  # minute 0, then every 5 minutes


def test_good_read_after_a_failure_uses_github_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    reads = [GitHubReadError("blip"), issue("status-07:code-review")]
    github = FakeGitHub(clock, reads)
    client = ends_on("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "your-turn"
    assert github.read_times == [60, 360]
    out = capsys.readouterr().out
    assert "GitHub check works again" in out
    assert last_line(out).endswith("RESULT: your-turn status-07:code-review")


def test_no_retry_read_while_a_build_runs(tmp_path: Path) -> None:
    clock = FakeClock()
    reads = [GitHubReadError("blip"), issue("status-06:implementing", closed=True)]
    github = FakeGitHub(clock, reads)
    # Build 1 ends at minute 1 (the read fails), build 2 runs from minute 2 and
    # fails at minute 12; a retry while it runs would end the watch with "done".
    client = client_listing(
        [build(1, "running")],
        [finished(1)],
        *[[build(2, "running"), finished(1)]] * 10,
        [build(2, "unstable"), finished(1)],
    )
    client.get_console_output.return_value = label_log("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "problem"
    assert clock.now == 720
    assert github.read_times == [60]


def test_no_read_while_the_first_build_runs(tmp_path: Path) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-07:code-review")])
    running = [build(1, "running")]
    client = client_listing(*[running] * 5, [build(1, "unstable")])
    assert run(client, tmp_path, clock, github) == "problem"
    assert github.read_times == []


def test_watch_only_reads_after_five_minutes(tmp_path: Path) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-07:code-review")])
    client = client_listing([finished(1)])
    assert run(client, tmp_path, clock, github, watch_only=True) == "your-turn"
    assert github.read_times == [300]


def test_issue_without_builds_is_decided_by_the_read_at_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-07:code-review")])
    assert run(client_listing([]), tmp_path, clock, github) == "your-turn"
    assert clock.now == 0
    assert github.read_times == [0]
    assert last_line(capsys.readouterr().out).endswith(
        "RESULT: your-turn status-07:code-review"
    )


def test_first_check_reads_github_before_deciding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = FakeClock()
    github = FakeGitHub(clock, [issue("status-07:code-review")])
    client = client_listing([finished(1)])
    client.get_console_output.return_value = label_log("status-06:implementing")
    assert run(client, tmp_path, clock, github) == "your-turn"
    assert clock.now == 0
    assert last_line(capsys.readouterr().out).endswith(
        "RESULT: your-turn status-07:code-review"
    )
