"""Watch contract scenarios "All builds and --since (all)" (``docs/hub/watch-contract.md``)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.repos import RepoName
from mcp_coder.hub.core.watch.options import WatchOptions
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.utils import watch_follow
from tests.hub.core.watch.harness import (
    JOB,
    MINUTE,
    START,
    WatchHarness,
    make_build,
)

MakeHarness = Callable[..., WatchHarness]

IMPL = "status-06:implementing"
REVIEW = "status-07:code-review"
FAILED = "status-06f:implementing-failed"
LONG = timedelta(minutes=30)
REPOS = frozenset({RepoName("mcp_coder"), RepoName("other")})
WATCHING_ONE = "[HH:MM:SS] watching all builds; 1 builds known"
LISTED = "; listed HH:MM:SS"


def ts(text: str) -> str:
    """Return ``text`` with the contract's time-stamp placeholder."""
    return f"[HH:MM:SS] {text}"


def line(status: str, number: int = 7, issue: int = 43) -> str:
    """Return the build line (without time stamp) of ``mcp_coder - #<issue>``."""
    return f"{status:<8} #{number}  mcp_coder - #{issue} - implement - #{number}"


def ref(number: int = 7, issue: int = 43) -> str:
    """Return ``#<n> <display name>`` of ``mcp_coder - #<issue>``."""
    return f"#{number} mcp_coder - #{issue} - implement - #{number}"


def label_log(before: str, after: str) -> str:
    """Return a console log whose last line changes the label."""
    return f"Successfully updated issue #43 label: {before} → {after}\n"


def saved_name(log_dir: Path, number: int = 7, issue: int = 43) -> str:
    """Return a saved log's normalised path."""
    name = f"jenkins_log_{issue}_implement_{number}"
    return f"{log_dir / name}_<YYYY-MM-DD_HH-MM-SS>.txt"


def empty_block(log_dir: Path, number: int = 7, issue: int = 43) -> str:
    """Return the ``log:`` header of a saved empty log (an unscripted download)."""
    return (
        f"  log: {saved_name(log_dir, number, issue)} (0 lines; no command section, "
        "whole log scanned; error 0, decision 0, warning 0)"
    )


def unnamed(number: int, display_name: str, **build: Any) -> BuildInfo:
    """Return a build without ``LABEL`` whose display name maps to no issue."""
    return replace(make_build(number, **build), display_name=display_name, label=None)


def since_line(start: datetime, checked: int) -> str:
    """Return the look-back's summary line for a window starting at ``start``."""
    return ts(
        f"no unresolved failures since {start.astimezone():%H:%M:%S} "
        f"({checked} issues checked)"
    )


@pytest.fixture(name="make_harness")
def fixture_make_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MakeHarness]:
    """Return a factory of mode-``all`` harnesses; stop them after."""
    made: list[WatchHarness] = []

    def make(**overrides: Any) -> WatchHarness:
        options = WatchOptions(mode="all", repos=REPOS, log_dir=tmp_path / "logs")
        harness = WatchHarness(tmp_path, monkeypatch, replace(options, **overrides))
        made.append(harness)
        return harness

    yield make
    for harness in made:
        harness.stop()


def start_running(make_harness: MakeHarness, **overrides: Any) -> WatchHarness:
    """Start watching all builds with build #7 of issue 43 (at ``IMPL``) running."""
    harness = make_harness(**overrides)
    harness.cache.set_issue(labels=[IMPL])
    harness.jenkins.builds = [make_build(7, status="running")]
    harness.start()
    assert harness.lines() == [ts(line("running")), WATCHING_ONE]
    return harness


def test_wc01_failed_newest_build_before_start_is_a_problem(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.jenkins.builds = [make_build(7, status="failure")]

    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"newest {line('failure')}"),
        empty_block(harness.options.log_dir),
        ts(f"RESULT: problem{LISTED}"),
    ]


def test_wc04_idle_names_the_newest_build(make_harness: MakeHarness) -> None:
    harness = make_harness()
    harness.jenkins.builds = [make_build(7, status="success")]

    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"newest {line('success')}"),
        WATCHING_ONE,
        ts(f"RESULT: idle; newest {line('success')}{LISTED}"),
    ]
    assert harness.clock() - START == timedelta(minutes=20)


def test_wc05_watch_only_has_no_start_check(make_harness: MakeHarness) -> None:
    harness = make_harness(watch_only=True)
    harness.jenkins.builds = [make_build(7, status="failure")]

    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        WATCHING_ONE,
        ts(f"RESULT: idle; newest {line('failure')}{LISTED}"),
    ]


SCANNED_LOG = (
    "Started\n"
    "command execution ===\n"
    "mcp_coder - ERROR - implementation failed\n"
    "archive after execution ===\n"
    "Finished: FAILURE\n"
)


@pytest.mark.parametrize("status", ["failure", "unstable", "aborted"])
def test_wc40_failed_build_saves_the_cached_log(
    make_harness: MakeHarness, status: str
) -> None:
    harness = start_running(make_harness)
    harness.jenkins.finish(7, status, harness.clock(), SCANNED_LOG)

    assert harness.run(LONG) == 0
    lines = harness.lines()
    log_dir = harness.options.log_dir
    assert lines[:3] == [ts(line("running")), WATCHING_ONE, ts(line(status))]
    assert lines[3].startswith(f"  log: {saved_name(log_dir)} (5 lines; ")
    assert lines[-1] == ts(f"RESULT: problem{LISTED}")
    (saved,) = log_dir.iterdir()
    assert saved.read_bytes() == harness.log_cache.path(JOB, 7).read_bytes()


def test_wc41_log_label_without_failure_goes_on(make_harness: MakeHarness) -> None:
    harness = start_running(make_harness)
    harness.jenkins.finish(7, "success", harness.clock(), label_log(IMPL, REVIEW))

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(line("running")),
        WATCHING_ONE,
        ts(line("success")),
        f"  label: {IMPL} → {REVIEW}",
        ts(f"label {REVIEW}: {ref()}"),
        ts(f"RESULT: idle; newest {line('success')}{LISTED}"),
    ]
    assert not harness.options.log_dir.exists()


def test_follower_regexes_match_the_watch_lines(make_harness: MakeHarness) -> None:
    # The regexes in utils/watch_follow.py must keep matching what ``stamped``,
    # ``result_text`` and ``Watch._finished`` print, or the Monitor misses events.
    harness = start_running(make_harness)
    harness.jenkins.finish(7, "success", harness.clock(), label_log(IMPL, REVIEW))

    assert harness.run(LONG) == 0
    raw = harness.out
    assert all(watch_follow.EVENT.match(text) for text in raw), raw
    assert any(text.startswith("  label: ") for text in raw), raw
    assert [bool(watch_follow.RESULT.match(text)) for text in raw] == [False] * (
        len(raw) - 1
    ) + [True]


def test_wc42_failure_log_label_is_your_turn(make_harness: MakeHarness) -> None:
    harness = start_running(make_harness)
    harness.jenkins.finish(7, "success", harness.clock(), label_log(IMPL, FAILED))

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(line("running")),
        WATCHING_ONE,
        ts(line("success")),
        f"  label: {IMPL} → {FAILED}",
        ts("next: /check_branch_status"),
        ts(f"RESULT: your-turn {FAILED}; {ref()}{LISTED}"),
    ]


def test_wc43_quiet_log_is_stalled(make_harness: MakeHarness) -> None:
    harness = make_harness()
    harness.cache.set_issue(44, labels=[IMPL])
    harness.jenkins.builds = [make_build(8, status="running", issue=44)]
    harness.jenkins.progress[(JOB, 8)] = ("step 1\n", 7)
    harness.start()

    assert harness.run(timedelta(minutes=70)) == 0
    log_dir = harness.options.log_dir
    running = line("running", 8, 44)
    assert harness.lines() == [
        ts(running),
        WATCHING_ONE,
        ts(f"no new log output for 60 min: {running}"),
        f"  log: {saved_name(log_dir, 8, 44)} (last 20 lines, not scanned)",
        ts(f"RESULT: stalled{LISTED}"),
    ]


@pytest.mark.parametrize("watch_only", [False, True])
def test_wc44_since_reports_unresolved_failures(
    make_harness: MakeHarness, watch_only: bool
) -> None:
    harness = make_harness(since=120.0, watch_only=watch_only)
    harness.jenkins.builds = [
        make_build(11, status="failure", issue=44, minutes_ago=15, minutes=5),
        make_build(10, status="aborted", minutes_ago=40, minutes=10),
        unnamed(12, "#12", status="running"),
    ]

    harness.start()

    assert harness.exit_code == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == [
        ts(
            "note: 1 unnamed running build(s), e.g. waiting for an agent; "
            "an old failure they retry may be reported"
        ),
        ts(f"unresolved mcp_coder #44: {JOB} #11 failure"),
        empty_block(log_dir, 11, 44),
        ts(f"unresolved mcp_coder #43: {JOB} #10 aborted"),
        empty_block(log_dir, 10),
        ts(f"RESULT: unresolved 2{LISTED}"),
    ]


def test_wc45_since_clock_time_then_idle(make_harness: MakeHarness) -> None:
    since = (START.astimezone() - timedelta(minutes=28)).time()
    harness = make_harness(since=since)
    harness.jenkins.builds = [
        make_build(10, status="failure", minutes_ago=30, minutes=10),
        make_build(11, status="success", minutes_ago=15, minutes=5),
    ]

    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        since_line(START - timedelta(minutes=28), 1),
        ts("watching all builds; 2 builds known"),
        ts(f"RESULT: idle; newest {line('success', 11)}{LISTED}"),
    ]
    assert harness.clock() - START == timedelta(minutes=20)


def test_wc46_running_build_is_reported_when_it_ends(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(since=120.0)
    harness.jenkins.builds = [
        make_build(11, status="running", minutes_ago=5),
        make_build(10, status="failure", minutes_ago=40, minutes=10),
    ]
    harness.start()
    assert harness.lines() == [
        ts(line("running", 11)),
        since_line(START - timedelta(minutes=120), 1),
        ts("watching all builds; 2 builds known"),
    ]

    harness.jenkins.finish(11, "failure", harness.clock())

    assert harness.run(LONG) == 0
    lines = harness.lines()
    assert lines[3] == ts(line("failure", 11))
    assert lines[4].startswith(f"  log: {saved_name(harness.options.log_dir, 11)} (")
    assert lines[-1] == ts(f"RESULT: problem{LISTED}")


def test_wc47_full_listing_warns_about_missing_builds(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(since=120.0)
    harness.jenkins.builds = [
        make_build(n, issue=100 + n, minutes_ago=110 - n, minutes=1)
        for n in range(1, 51)
    ]
    oldest = START - timedelta(minutes=109)

    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(
            f"look-back: listing hit 50 builds, oldest started "
            f"{oldest.astimezone():%H:%M}; earlier builds in the window may be missing"
        ),
        since_line(START - timedelta(minutes=120), 50),
        ts("watching all builds; 50 builds known"),
        ts(f"RESULT: idle; newest {line('success', 50, 150)}{LISTED}"),
    ]


def test_wc48_jenkins_error_names_the_last_good_listing(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness)
    harness.jenkins.error = "down"

    assert harness.run(timedelta(minutes=10)) == 3
    assert harness.lines() == [
        ts(line("running")),
        WATCHING_ONE,
        ts("Jenkins error: down"),
        ts("Jenkins error: down"),
        ts(f"RESULT: jenkins-error{LISTED}"),
    ]
    assert harness.out[-1].endswith(f"; listed {START.astimezone():%H:%M:%S}")


def test_wc92_not_built_newest_build_is_skipped(make_harness: MakeHarness) -> None:
    harness = make_harness(since=120.0)
    harness.jenkins.builds = [
        make_build(12, status="not_built", minutes_ago=12, minutes=2),
        make_build(11, status="failure", minutes_ago=50, minutes=10),
    ]

    harness.start()

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(f"unresolved mcp_coder #43: {JOB} #11 failure"),
        empty_block(harness.options.log_dir, 11),
        ts(f"RESULT: unresolved 1{LISTED}"),
    ]


def test_wc93_build_end_decides_the_window(make_harness: MakeHarness) -> None:
    harness = make_harness(since=120.0)
    harness.jenkins.builds = [
        make_build(10, status="failure", minutes_ago=130, minutes=20),
        make_build(11, status="failure", issue=44, minutes_ago=150, minutes=20),
    ]

    harness.start()

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(f"unresolved mcp_coder #43: {JOB} #10 failure"),
        empty_block(harness.options.log_dir, 10),
        ts(f"RESULT: unresolved 1{LISTED}"),
    ]


def test_wc94_builds_of_no_issue_are_ignored(make_harness: MakeHarness) -> None:
    harness = make_harness(since=120.0)
    bad = {"status": "failure", "minutes_ago": 40, "minutes": 10}
    harness.jenkins.builds = [
        make_build(11, status="success", issue=44, minutes_ago=25, minutes=5),
        make_build(10, status="failure", minutes_ago=50, minutes=10),
        unnamed(7, "#7", **bad),
        unnamed(9, "mcp_coder - main - test", **bad),
        unnamed(8, "#8 skipped (venv rebuild)", **bad),
    ]

    harness.start()

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(f"unresolved mcp_coder #43: {JOB} #10 failure"),
        empty_block(harness.options.log_dir, 10),
        ts(f"RESULT: unresolved 1{LISTED}"),
    ]


def test_since_finding_block_prints_the_log_label_change(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(since=120.0)
    harness.jenkins.builds = [
        make_build(10, status="failure", minutes_ago=40, minutes=10)
    ]
    harness.jenkins.logs[(JOB, 10)] = label_log(IMPL, REVIEW)

    harness.start()

    assert harness.exit_code == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == [
        ts(f"unresolved mcp_coder #43: {JOB} #10 failure"),
        f"  log: {saved_name(log_dir, 10)} (1 lines; no command section, "
        "whole log scanned; error 0, decision 1, warning 0)",
        f"  label: {IMPL} → {REVIEW}",
        f"       1: Successfully updated issue #43 label: {IMPL} → {REVIEW}",
        ts(f"RESULT: unresolved 1{LISTED}"),
    ]
    (saved,) = log_dir.iterdir()
    assert saved.read_text(encoding="utf-8") == label_log(IMPL, REVIEW)
    raw = harness.out
    assert [bool(watch_follow.EVENT.match(text)) for text in raw] == [
        True,
        False,
        True,
        False,
        True,
    ]


def test_since_limits_the_log_blocks(make_harness: MakeHarness) -> None:
    harness = make_harness(since=120.0)
    harness.jenkins.builds = [
        make_build(n, status="failure", issue=100 + n, minutes_ago=60 - n, minutes=1)
        for n in range(1, 8)
    ]

    harness.start()

    assert harness.exit_code == 0
    log_dir = harness.options.log_dir
    expected: list[str] = []
    for n in range(7, 0, -1):
        expected.append(ts(f"unresolved mcp_coder #{100 + n}: {JOB} #{n} failure"))
        if n > 2:
            expected.append(empty_block(log_dir, n, 100 + n))
    expected += [
        ts("look-back: 2 older finding(s) without a log block"),
        ts(f"RESULT: unresolved 7{LISTED}"),
    ]
    assert harness.lines() == expected
    assert len(list(log_dir.iterdir())) == 5


@pytest.mark.parametrize(
    "exc", [JenkinsError("boom"), ValueError("Jenkins not configured")]
)
def test_since_failed_download_still_prints_the_finding(
    make_harness: MakeHarness, exc: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness = make_harness(since=120.0)
    harness.jenkins.builds = [
        make_build(10, status="failure", minutes_ago=40, minutes=10)
    ]

    def fail(job_path: str, number: int) -> str:
        del job_path, number
        raise exc

    def source_fail(job_path: str, number: int) -> str:
        del job_path, number
        raise JenkinsError("unavailable")

    harness.watch.fetch_log = fail
    # The jenkins source reads the same log into the shared cache.
    monkeypatch.setattr(harness.jenkins, "get_console_output", source_fail)

    harness.start()

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(f"unresolved mcp_coder #43: {JOB} #10 failure"),
        f"  log download failed: {exc}",
        ts(f"RESULT: unresolved 1{LISTED}"),
    ]
    assert not harness.options.log_dir.exists()


def test_wc95_github_failure_label_is_your_turn(make_harness: MakeHarness) -> None:
    harness = make_harness(since=120.0)
    harness.cache.set_issue(labels=[FAILED])
    harness.jenkins.builds = [
        make_build(11, status="success", minutes_ago=25, minutes=5)
    ]

    harness.start()

    assert harness.exit_code == 0
    assert harness.lines() == [
        since_line(START - timedelta(minutes=120), 1),
        ts("next: /check_branch_status"),
        ts(f"RESULT: your-turn {FAILED}; {ref(11)}{LISTED}"),
    ]
    assert not harness.options.log_dir.exists()


def test_wc95_label_without_failure_gives_no_result(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(since=120.0)
    harness.cache.set_issue(labels=[REVIEW])
    harness.jenkins.builds = [
        make_build(11, status="success", minutes_ago=25, minutes=5)
    ]

    harness.start()
    for _ in range(3):
        harness.advance(MINUTE)

    assert harness.exit_code is None
    assert harness.lines() == [
        since_line(START - timedelta(minutes=120), 1),
        ts("watching all builds; 1 builds known"),
    ]


def test_wc118_no_idle_on_an_old_build_list(make_harness: MakeHarness) -> None:
    harness = make_harness(idle=timedelta(minutes=5))
    harness.jenkins.builds = [make_build(7, status="success")]
    harness.start()
    harness.freeze_list()
    harness.advance(3 * MINUTE)
    harness.advance(10 * MINUTE)
    assert harness.exit_code is None
    harness.thaw_list()
    harness.advance()

    harness.jenkins.error = "down"
    for _ in range(3):  # shorter than the 5 min error window
        harness.advance()
    last_old = harness.clock()
    harness.jenkins.error = None

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"newest {line('success')}"),
        WATCHING_ONE,
        ts("Jenkins build list is old: listed HH:MM:SS"),
        ts("Jenkins build list is fresh again: listed HH:MM:SS"),
        ts("Jenkins error: down"),
        ts(f"RESULT: idle; newest {line('success')}{LISTED}"),
    ]
    assert harness.clock() - last_old == timedelta(minutes=5)
