"""Unit tests for mcp_coder.jenkins_tools.watch_since (builds, clock and downloads faked)."""

from __future__ import annotations

import dataclasses
import importlib
import re
import sys
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo, JenkinsError
from mcp_coder.jenkins_tools import watch_labels as jenkins_watch_labels
from mcp_coder.jenkins_tools import watch_since as jenkins_watch_since

_TOOL_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))

jenkins_watch = importlib.import_module("jenkins_watch")

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
JOB = "Windows-Agents/Executor"
PROBLEMS = frozenset({"failure", "unstable", "aborted"})
LABELS = jenkins_watch_labels.load_labels()
FAILURE_LABEL = next(n for n, e in LABELS.workflow.items() if e.get("failure"))
OTHER_LABEL = "status-07:code-review"


def label_log(label: str) -> str:
    """Return an Executor log whose command section changes the label to ``label``."""
    return "\n".join(
        [
            "command execution  =====================================",
            "2026-11-30 14:00:00 - INFO - Successfully updated issue #43 label: "
            f"status-06:implementing → {label}",
            "archive after execution =======================================",
            "Finished: SUCCESS",
        ]
    )


PLAIN_LOG = "command execution  ====\nall good\nFinished: SUCCESS"


def b(
    number: int,
    status: str,
    issue: int = 43,
    repo: str = "mcp_coder",
    started: float = 60,
    minutes: float = 10,
    job: str = JOB,
    name: str | None = None,
    now: datetime = NOW,
) -> BuildInfo:
    """Return a build that started ``started`` minutes before ``now`` and ran ``minutes``."""
    if name is None:
        name = f"{repo} - #{issue} - implement - #{number}"
    duration = None if status in ("running", "unknown") else int(minutes * 60_000)
    return BuildInfo(
        job_path=job,
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status=status,
        timestamp=now - timedelta(minutes=started),
        duration_ms=duration,
        url="",
        display_name=name,
    )


class FakeDownload:
    """Console logs by (job, number); a missing key raises JenkinsError."""

    def __init__(self, logs: dict[tuple[str, int], str] | None = None) -> None:
        self.logs = logs or {}
        self.calls: list[tuple[str, int]] = []

    def __call__(self, job: str, number: int) -> str:
        self.calls.append((job, number))
        if (job, number) not in self.logs:
            raise JenkinsError(f"no log for {job} #{number}")
        return self.logs[(job, number)]


def run(
    builds: list[BuildInfo],
    since: Any = 120,
    download: FakeDownload | None = None,
    utc_now: datetime = NOW,
) -> tuple[list[str], int]:
    lines: list[str]
    found: int
    lines, found = jenkins_watch_since.look_back(
        builds, since, utc_now, download or FakeDownload(), LABELS, PROBLEMS
    )
    return lines, found


def findings(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("unresolved ")]


def test_failed_issue_reported_running_issue_skipped() -> None:
    builds = [
        b(11, "running", issue=44, started=5),
        b(10, "failure", issue=43, started=30),
    ]
    lines, found = run(builds)
    assert found == 1
    assert findings(lines) == [f"unresolved mcp_coder #43: {JOB} #10 failure"]


def test_newer_success_resolves_failure() -> None:
    builds = [b(11, "success", started=20), b(10, "failure", started=40)]
    download = FakeDownload({(JOB, 11): PLAIN_LOG, (JOB, 10): PLAIN_LOG})
    lines, found = run(builds, download=download)
    assert found == 0
    assert not findings(lines)


def test_success_of_other_issue_does_not_resolve() -> None:
    builds = [
        b(11, "success", issue=44, started=20),
        b(10, "failure", issue=43, started=40),
    ]
    download = FakeDownload({(JOB, 11): PLAIN_LOG})
    lines, found = run(builds, download=download)
    assert found == 1
    assert findings(lines) == [f"unresolved mcp_coder #43: {JOB} #10 failure"]


def test_success_ending_on_failure_label_reported() -> None:
    download = FakeDownload({(JOB, 10): label_log(FAILURE_LABEL)})
    lines, found = run([b(10, "success")], download=download)
    assert found == 1
    assert findings(lines) == [
        f"unresolved mcp_coder #43: {JOB} #10 label {FAILURE_LABEL}"
    ]


def test_aborted_newest_reported() -> None:
    lines, found = run([b(10, "aborted")])
    assert found == 1
    assert findings(lines) == [f"unresolved mcp_coder #43: {JOB} #10 aborted"]


def test_not_built_newest_ignored() -> None:
    builds = [b(11, "not_built", started=10), b(10, "failure", started=40)]
    lines, found = run(builds)
    assert found == 1
    assert findings(lines) == [f"unresolved mcp_coder #43: {JOB} #10 failure"]


def test_started_before_window_ended_inside_counts() -> None:
    lines, found = run([b(10, "failure", started=130, minutes=20)], since=120)
    assert found == 1
    assert findings(lines)


def test_ended_before_window_ignored() -> None:
    lines, found = run([b(10, "failure", started=150, minutes=20)], since=120)
    assert found == 0
    assert lines == [
        f"no unresolved failures since {(NOW - timedelta(minutes=120)).astimezone():%H:%M:%S}"
        " (0 issues checked)"
    ]


def test_clock_time_window() -> None:
    local_now = datetime(2026, 11, 30, 15, 0).astimezone()
    builds = [
        # Ended at local 14:35: inside the window from 14:32:10.
        b(10, "failure", issue=43, started=35, minutes=10, now=local_now),
        # Ended at local 14:30: before it.
        b(11, "failure", issue=44, started=40, minutes=10, now=local_now),
    ]
    lines, found = run(builds, since=time(14, 32, 10), utc_now=local_now)
    assert found == 1
    assert findings(lines) == [f"unresolved mcp_coder #43: {JOB} #10 failure"]


def test_clock_time_later_than_now_is_yesterday() -> None:
    local_now = datetime(2026, 11, 30, 15, 0).astimezone()
    builds = [
        # Ended at local 19:00 yesterday: after yesterday's 16:00.
        b(10, "failure", issue=43, started=21 * 60, minutes=60, now=local_now),
        # Ended at local 15:00 yesterday: before it.
        b(11, "failure", issue=44, started=25 * 60, minutes=60, now=local_now),
    ]
    lines, found = run(builds, since=time(16, 0), utc_now=local_now)
    assert found == 1
    assert findings(lines) == [f"unresolved mcp_coder #43: {JOB} #10 failure"]


def test_clock_time_summary_names_window_start() -> None:
    local_now = datetime(2026, 11, 30, 15, 0).astimezone()
    lines, _ = run([], since=time(14, 32, 10), utc_now=local_now)
    assert lines == ["no unresolved failures since 14:32:10 (0 issues checked)"]


@pytest.mark.parametrize(
    "name", ["#7", "mcp_coder - main - test", "#8 skipped (venv rebuild)"]
)
def test_unmatched_names_ignored(name: str) -> None:
    lines, found = run([b(7, "failure", name=name)])
    assert found == 0
    assert lines[-1].endswith("(0 issues checked)")


def test_unnamed_running_build_noted() -> None:
    lines, found = run([b(9, "running", name="#9", started=1)])
    assert found == 0
    assert lines[0] == (
        "note: 1 unnamed running build(s), e.g. waiting for an agent; "
        "an old failure they retry may be reported"
    )


def _many(count: int, oldest_started: float, oldest_minutes: float) -> list[BuildInfo]:
    """``count`` successful builds of other jobs; the last is the oldest."""
    builds = [
        b(1000 + i, "success", name=f"#{1000 + i}", started=10 + i * 0.1, minutes=1)
        for i in range(count - 1)
    ]
    builds.append(
        b(999, "success", name="#999", started=oldest_started, minutes=oldest_minutes)
    )
    return builds


def _warned(lines: list[str]) -> bool:
    return any(line.startswith("look-back: listing hit 100 builds") for line in lines)


def test_truncation_warning_oldest_inside_window() -> None:
    lines, _ = run(_many(100, oldest_started=100, oldest_minutes=5), since=120)
    assert _warned(lines)
    oldest = (NOW - timedelta(minutes=100)).astimezone()
    assert lines[0] == (
        f"look-back: listing hit 100 builds, oldest started {oldest:%H:%M}; "
        "earlier builds in the window may be missing"
    )


def test_truncation_warning_oldest_started_two_hours_before() -> None:
    lines, _ = run(_many(100, oldest_started=240, oldest_minutes=5), since=120)
    assert _warned(lines)


def test_no_truncation_warning_oldest_four_hours_before() -> None:
    lines, _ = run(_many(100, oldest_started=360, oldest_minutes=5), since=120)
    assert not _warned(lines)


def test_no_truncation_warning_below_limit() -> None:
    lines, _ = run(_many(99, oldest_started=100, oldest_minutes=5), since=120)
    assert not _warned(lines)


def test_unreadable_log_stops_search() -> None:
    builds = [b(11, "success", started=20), b(10, "success", started=40)]
    download = FakeDownload({(JOB, 10): label_log(FAILURE_LABEL)})
    lines, found = run(builds, download=download)
    assert found == 0
    assert f"log unreadable: {JOB} #11 mcp_coder - #43 - implement - #11" in lines
    assert download.calls == [(JOB, 11)]


def test_label_search_stops_at_first_label() -> None:
    builds = [
        b(12, "success", started=10),
        b(11, "success", started=30),
        b(10, "success", started=50),
    ]
    download = FakeDownload(
        {
            (JOB, 12): PLAIN_LOG,
            (JOB, 11): label_log(OTHER_LABEL),
            (JOB, 10): label_log(FAILURE_LABEL),
        }
    )
    lines, found = run(builds, download=download)
    assert found == 0
    assert not findings(lines)
    assert download.calls == [(JOB, 12), (JOB, 11)]


def test_older_failure_status_ignored_after_success() -> None:
    builds = [
        b(12, "success", started=10),
        b(11, "failure", started=30),
        b(10, "aborted", started=50),
    ]
    download = FakeDownload({(JOB, n): PLAIN_LOG for n in (10, 11, 12)})
    _, found = run(builds, download=download)
    assert found == 0


def test_summary_line_names_start_and_issue_count() -> None:
    builds = [
        b(11, "success", issue=44, started=20),
        b(10, "success", issue=43, started=40),
    ]
    download = FakeDownload({(JOB, 11): PLAIN_LOG, (JOB, 10): PLAIN_LOG})
    lines, found = run(builds, since=90, download=download)
    start = (NOW - timedelta(minutes=90)).astimezone()
    assert found == 0
    assert lines == [
        f"no unresolved failures since {start:%H:%M:%S} (2 issues checked)"
    ]


def test_finding_line_names_repo_issue_job_and_number() -> None:
    build = b(3174, "unstable", issue=1520, repo="other_repo", job="Linux/Executor")
    lines, _ = run([build])
    assert lines == ["unresolved other_repo #1520: Linux/Executor #3174 unstable"]


def test_two_findings_come_last() -> None:
    builds = [
        b(12, "running", name="#12", started=1),
        b(11, "failure", issue=44, started=20),
        b(10, "aborted", issue=43, started=40),
    ]
    lines, found = run(builds)
    assert found == 2
    assert lines[0].startswith("note: 1 unnamed running build(s)")
    assert lines[-2:] == [
        f"unresolved mcp_coder #44: {JOB} #11 failure",
        f"unresolved mcp_coder #43: {JOB} #10 aborted",
    ]


# watch() with --since: the look-back at start, and the "; listed" suffix.

BASE = NOW


class WatchClock:
    """Monotonic clock moved by sleeps and side effects; the wall clock moves with it."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def time(self) -> float:
        return self.now

    def utc(self) -> datetime:
        return BASE + timedelta(seconds=self.now)


def run_watch(  # pylint: disable=too-many-arguments
    client: MagicMock,
    tmp_path: Path,
    since: Any = None,
    limit: int = 30,
    watch_only: bool = False,
    idle: float = 5,
    report: float = 120,
    clock: WatchClock | None = None,
) -> str:
    clock = clock or WatchClock()
    options = jenkins_watch.Options(
        job=JOB,
        pattern=None,
        limit=limit,
        interval=60,
        idle=idle,
        stall=60,
        report=report,
        log_dir=tmp_path / "logs",
        watch_only=watch_only,
        since=since,
    )
    return str(
        jenkins_watch.watch(
            client, options, sleep=clock.sleep, now=clock.time, utcnow=clock.utc
        )
    )


def listing_client(*listings: list[BuildInfo]) -> MagicMock:
    """Client listing ``listings`` in turn, then the last forever; every log is plain."""
    client = MagicMock()
    queue = list(listings)
    client.get_recent_builds.side_effect = lambda **_: (
        queue.pop(0) if len(queue) > 1 else queue[0]
    )
    client.get_console_output.return_value = PLAIN_LOG
    return client


def clock_text(at: datetime) -> str:
    return f"{at.astimezone():%H:%M:%S}"


def test_watch_since_reports_unresolved_issues(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = listing_client(
        [b(11, "failure", issue=44, started=20), b(10, "failure", issue=43, started=40)]
    )
    assert run_watch(client, tmp_path, since=120) == "unresolved"
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1].endswith(f"RESULT: unresolved 2; listed {clock_text(BASE)}")
    assert [line.split("] ", 1)[1] for line in lines if "] unresolved " in line] == [
        f"unresolved mcp_coder #44: {JOB} #11 failure",
        f"unresolved mcp_coder #43: {JOB} #10 failure",
    ]


def test_watch_since_lists_100_builds_first_then_the_limit(tmp_path: Path) -> None:
    client = listing_client([b(10, "success")])
    assert run_watch(client, tmp_path, since=120, limit=30) == "idle"
    limits = [c.kwargs["limit"] for c in client.get_recent_builds.call_args_list]
    assert limits[0] == 100
    assert len(limits) > 1
    assert set(limits[1:]) == {30}


def test_watch_since_running_build_fails_in_the_next_poll(tmp_path: Path) -> None:
    client = listing_client(
        [b(11, "running", started=5), b(10, "failure", started=40)],
        [b(11, "failure", started=5), b(10, "failure", started=40)],
    )
    assert run_watch(client, tmp_path, since=120) == "problem"


def test_watch_since_nothing_found_keeps_watching(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = listing_client([b(10, "success")])
    assert run_watch(client, tmp_path, since=120) == "idle"
    out = capsys.readouterr().out
    assert "] no unresolved failures since " in out
    assert re.search(r"RESULT: idle; newest .*; listed \d\d:\d\d:\d\d$", out.rstrip())


def test_watch_since_restarts_the_idle_timer(tmp_path: Path) -> None:
    clock = WatchClock()
    client = listing_client([b(10, "success")])

    def slow_download(*_: object) -> str:
        clock.now += 10 * 60
        return PLAIN_LOG

    client.get_console_output.side_effect = slow_download
    assert run_watch(client, tmp_path, since=120, idle=5, clock=clock) == "idle"
    assert client.get_recent_builds.call_count > 1


def test_watch_since_restarts_the_report_timer(tmp_path: Path) -> None:
    clock = WatchClock()
    client = listing_client(
        [b(12, "running", issue=44, started=5), b(10, "success", started=40)]
    )
    growing: list[str] = []

    def download(_: str, number: int) -> str:
        if number == 10:
            clock.now += 130 * 60
            return PLAIN_LOG
        growing.append("- INFO - working")
        return "\n".join(growing)

    client.get_console_output.side_effect = download
    result = run_watch(client, tmp_path, since=120, idle=500, report=120, clock=clock)
    assert result == "heartbeat"
    assert client.get_recent_builds.call_count >= 2


def test_watch_since_with_watch_only_still_looks_back(tmp_path: Path) -> None:
    client = listing_client([b(10, "failure")])
    assert run_watch(client, tmp_path, since=120, watch_only=True) == "unresolved"


def test_all_builds_problem_names_the_listing_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = listing_client([b(1, "running")], [b(1, "failure")])
    assert run_watch(client, tmp_path) == "problem"
    listed = clock_text(BASE + timedelta(seconds=60))
    assert (
        capsys.readouterr().out.rstrip().endswith(f"RESULT: problem; listed {listed}")
    )


def test_jenkins_error_keeps_the_last_successful_listing_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MagicMock()
    client.get_recent_builds.side_effect = [[b(1, "running")]] + [
        JenkinsError("down")
    ] * 10
    client.get_console_output.return_value = PLAIN_LOG
    assert run_watch(client, tmp_path) == "jenkins-error"
    assert (
        capsys.readouterr()
        .out.rstrip()
        .endswith(f"RESULT: jenkins-error; listed {clock_text(BASE)}")
    )


def test_listing_dropped_by_a_failed_log_check_keeps_the_previous_listing_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = WatchClock()
    stall_check = jenkins_watch.LOG_CHECK_MINUTES * 60

    def listing(**_: object) -> list[BuildInfo]:
        if clock.now < stall_check:
            return [b(1, "running", started=10)]
        if clock.now == stall_check:
            # Listed fine, but never judged: the stall check fails before the poll.
            return [b(2, "running", issue=44, started=1), b(1, "failure", started=10)]
        raise JenkinsError("down")

    def console(*_: object) -> str:
        if clock.now >= stall_check:
            raise JenkinsError("down")
        return PLAIN_LOG

    client = MagicMock()
    client.get_recent_builds.side_effect = listing
    client.get_console_output.side_effect = console
    assert run_watch(client, tmp_path, clock=clock) == "jenkins-error"
    last_judged = BASE + timedelta(seconds=stall_check - 60)
    assert (
        capsys.readouterr()
        .out.rstrip()
        .endswith(f"RESULT: jenkins-error; listed {clock_text(last_judged)}")
    )


def test_build_finishing_during_the_listing_is_found_after_a_restart(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = WatchClock()
    calls = 0

    def slow_listing(**_: object) -> list[BuildInfo]:
        nonlocal calls
        calls += 1
        if calls > 1:
            raise JenkinsError("down")
        clock.now += 30
        return [b(10, "running", started=10)]

    client = MagicMock()
    client.get_recent_builds.side_effect = slow_listing
    client.get_console_output.return_value = PLAIN_LOG
    assert run_watch(client, tmp_path, clock=clock) == "jenkins-error"
    last = capsys.readouterr().out.rstrip().splitlines()[-1]
    match = re.search(r"; listed (\d\d:\d\d:\d\d)$", last)
    assert match is not None
    assert match[1] == clock_text(BASE)

    # Ended 10 s after the first listing was asked for, i.e. during that call.
    finished = dataclasses.replace(b(10, "failure", started=10), duration_ms=610_000)
    restart = listing_client([finished])
    since = jenkins_watch_since.since_arg(match[1])
    assert run_watch(restart, tmp_path, since=since, clock=WatchClock(600)) == (
        "unresolved"
    )
    assert f"unresolved mcp_coder #43: {JOB} #10 failure" in capsys.readouterr().out


def test_group_name_pattern_is_unchanged() -> None:
    assert (
        jenkins_watch_since.GROUP_NAME.pattern
        == r"^(?P<repo>.+?) - #(?P<issue>\d+) - .+ - #\d+$"
    )


# look_back(names=...): finding lines name the entry as the caller passed it.


def run_named(
    builds: list[BuildInfo], names: dict[tuple[str, str], str] | None
) -> tuple[list[str], int]:
    lines: list[str]
    found: int
    lines, found = jenkins_watch_since.look_back(
        builds, 120, NOW, FakeDownload(), LABELS, PROBLEMS, names=names
    )
    return lines, found


def test_names_label_the_finding_lines() -> None:
    builds = [
        b(12, "running", name="#12", started=1),
        b(11, "failure", issue=1490, started=20),
        b(10, "failure", issue=12, repo="other", started=40),
    ]
    names = {("mcp_coder", "1490"): "1490", ("other", "12"): "owner/other#12"}
    lines, found = run_named(builds, names)
    assert found == 2
    assert lines[0].startswith("note: 1 unnamed running build(s)")
    assert lines[-2:] == [
        f"unresolved 1490: {JOB} #11 failure",
        f"unresolved owner/other#12: {JOB} #10 failure",
    ]


def test_names_not_covering_a_group_keep_the_default_line() -> None:
    builds = [
        b(11, "failure", issue=1490, started=20),
        b(10, "aborted", issue=43, started=40),
    ]
    lines, found = run_named(builds, {("mcp_coder", "1490"): "1490"})
    assert found == 2
    assert lines[-2:] == [
        f"unresolved 1490: {JOB} #11 failure",
        f"unresolved mcp_coder #43: {JOB} #10 aborted",
    ]


def test_names_none_matches_a_call_without_names() -> None:
    builds = [
        b(12, "running", name="#12", started=1),
        b(11, "failure", issue=44, started=20),
        b(10, "aborted", issue=43, started=40),
    ]
    assert run_named(builds, None) == run(builds)
