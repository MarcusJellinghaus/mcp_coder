"""Unit tests for tools/jenkins_watch_since.py (builds, clock and downloads faked)."""

from __future__ import annotations

import importlib
import sys
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.utils.jenkins_operations import BuildInfo, JenkinsError

_TOOL_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))

jenkins_watch_since = importlib.import_module("jenkins_watch_since")
jenkins_watch_labels = importlib.import_module("jenkins_watch_labels")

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
