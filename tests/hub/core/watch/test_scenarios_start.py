"""Watch contract scenarios "Start and exit" (``docs/hub/watch-contract.md``), mode ``issue``."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.watch.options import WatchOptions
from tests.hub.core.watch.harness import (
    JOB,
    START,
    WatchHarness,
    issue_entry,
    make_build,
)
from tests.hub.fakes import FakeClock

MakeHarness = Callable[..., WatchHarness]

NEWEST = "[HH:MM:SS] newest {status:<8} #7  mcp_coder - #43 - implement - #7"
REVIEW = "status-07:code-review"
NEXT_REVIEW = "[HH:MM:SS] next: /implementation_review_supervisor"


def saved_name(log_dir: Path, number: int = 7) -> str:
    """Return a saved log's normalised path."""
    return f"{log_dir / f'jenkins_log_43_implement_{number}'}_<YYYY-MM-DD_HH-MM-SS>.txt"


def empty_block(log_dir: Path, number: int = 7) -> str:
    """Return the ``log:`` header of a saved empty log (an unscripted download)."""
    return (
        f"  log: {saved_name(log_dir, number)} (0 lines; no command section, "
        "whole log scanned; error 0, decision 0, warning 0)"
    )


@pytest.fixture(name="make_harness")
def fixture_make_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MakeHarness]:
    """Return a factory of mode-``issue`` harnesses for issue 43; stop them after."""
    made: list[WatchHarness] = []

    def make(**overrides: Any) -> WatchHarness:
        options = WatchOptions(
            mode="issue", entries=(issue_entry(),), log_dir=tmp_path / "logs"
        )
        harness = WatchHarness(tmp_path, monkeypatch, replace(options, **overrides))
        made.append(harness)
        return harness

    yield make
    for harness in made:
        harness.stop()


@pytest.mark.parametrize("status", ["failure", "unstable", "aborted"])
def test_wc01_failed_newest_build_before_start_is_a_problem(
    make_harness: MakeHarness, status: str
) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=["status-06:implementing"])
    harness.jenkins.builds = [make_build(7, status=status)]

    harness.start()

    assert harness.run(timedelta(minutes=5)) == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == [
        NEWEST.format(status=status),
        empty_block(log_dir),
        "[HH:MM:SS] label: status-06:implementing",
        "[HH:MM:SS] RESULT: problem",
    ]
    assert len(list(log_dir.iterdir())) == 1


def test_start_check_block_prints_the_log_label_change(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=[REVIEW])
    harness.jenkins.builds = [make_build(7, status="unstable")]
    change = f"status-06:implementing → {REVIEW}"
    harness.jenkins.logs[(JOB, 7)] = f"Successfully updated issue #43 label: {change}\n"

    harness.start()

    assert harness.run(timedelta(minutes=5)) == 0
    assert harness.lines() == [
        NEWEST.format(status="unstable"),
        f"  log: {saved_name(harness.options.log_dir)} (1 lines; no command "
        "section, whole log scanned; error 0, decision 1, warning 0)",
        f"  label: {change}",
        f"       1: Successfully updated issue #43 label: {change}",
        f"[HH:MM:SS] label: {REVIEW}",
        "[HH:MM:SS] RESULT: problem",
    ]


@pytest.mark.parametrize("with_build", [True, False])
def test_wc02_read_at_start_decides_after_a_successful_build(
    make_harness: MakeHarness, with_build: bool
) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=[REVIEW])
    if with_build:
        harness.jenkins.builds = [make_build(7, status="success")]

    harness.start()

    assert harness.run(timedelta(minutes=5)) == 0
    newest = [NEWEST.format(status="success")] if with_build else []
    assert harness.lines() == newest + [
        f"[HH:MM:SS] label: {REVIEW}",
        NEXT_REVIEW,
        f"[HH:MM:SS] RESULT: your-turn {REVIEW}",
    ]


def test_wc03_watch_only_decides_on_the_first_read_after_start(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(watch_only=True)
    harness.cache.set_issue(labels=[REVIEW])
    harness.jenkins.builds = [make_build(7, status="failure")]

    harness.start()
    assert harness.lines() == ["[HH:MM:SS] watching 43; 1 builds known"]

    assert harness.run(timedelta(minutes=5)) == 0
    assert harness.lines() == [
        "[HH:MM:SS] watching 43; 1 builds known",
        f"[HH:MM:SS] label: {REVIEW}",
        NEXT_REVIEW,
        f"[HH:MM:SS] RESULT: your-turn {REVIEW}",
    ]


def test_wc13_jenkins_failing_from_the_first_poll_ends_after_five_minutes(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=["status-06:implementing"])
    harness.jenkins.error = "down"

    harness.start()

    assert harness.run(timedelta(minutes=10)) == 3
    assert harness.lines() == [
        "[HH:MM:SS] label: status-06:implementing",
        "[HH:MM:SS] Jenkins error: down",
        "[HH:MM:SS] Jenkins error: down",
        "[HH:MM:SS] RESULT: jenkins-error",
    ]
    assert harness.clock() - START == timedelta(minutes=5)


RUNNING = "[HH:MM:SS] running  #7  mcp_coder - #43 - implement - #7"
WATCHING = "[HH:MM:SS] watching 43; 1 builds known"


def start_unrefreshed(make_harness: MakeHarness) -> WatchHarness:
    """Start with build #7 running; the issue (no label) is never read again."""
    harness = make_harness()
    harness.cache.set_issue(labels=[])
    harness.cache.clock = FakeClock(START)  # last_fetched stays: no new read
    harness.jenkins.builds = [make_build(7, status="running")]
    harness.start()
    assert harness.lines() == [RUNNING, WATCHING]
    return harness


def test_wc11_jenkins_failing_for_five_minutes_ends_with_jenkins_error(
    make_harness: MakeHarness,
) -> None:
    harness = start_unrefreshed(make_harness)
    harness.jenkins.error = "down"

    assert harness.run(timedelta(minutes=10)) == 3
    assert harness.lines() == [
        RUNNING,
        WATCHING,
        "[HH:MM:SS] Jenkins error: down",
        "[HH:MM:SS] Jenkins error: down",
        "[HH:MM:SS] RESULT: jenkins-error",
    ]


def test_wc12_short_jenkins_outage_keeps_the_failure(
    make_harness: MakeHarness,
) -> None:
    harness = start_unrefreshed(make_harness)
    harness.jenkins.error = "blip"
    harness.advance()
    harness.advance()
    harness.jenkins.finish(7, "failure", harness.clock())
    harness.jenkins.error = None

    assert harness.run(timedelta(minutes=10)) == 0
    lines = harness.lines()
    assert lines[:4] == [
        RUNNING,
        WATCHING,
        "[HH:MM:SS] Jenkins error: blip",
        "[HH:MM:SS] failure  #7  mcp_coder - #43 - implement - #7",
    ]
    saved = harness.options.log_dir / "jenkins_log_43_implement_7"
    assert lines[4].startswith(f"  log: {saved}_<YYYY-MM-DD_HH-MM-SS>.txt (")
    assert lines[-1] == "[HH:MM:SS] RESULT: problem"


def test_wc14_failed_issue_read_waits_for_the_next_one(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=["status-06:implementing"])
    harness.jenkins.builds = [make_build(7, status="running")]
    harness.start()
    harness.jenkins.finish(7, "success", harness.clock())
    harness.cache.error = "API rate limit exceeded"
    harness.wait_for("GitHub check failed", timedelta(minutes=10))
    harness.cache.error = None
    harness.cache.set_issue(labels=[REVIEW])

    assert harness.run(timedelta(minutes=30)) == 0
    assert harness.lines() == [
        RUNNING,
        "[HH:MM:SS] label: status-06:implementing",
        WATCHING,
        "[HH:MM:SS] success  #7  mcp_coder - #43 - implement - #7",
        "[HH:MM:SS] GitHub check failed: API rate limit exceeded; "
        "watching the builds only",
        "[HH:MM:SS] GitHub check works again",
        f"[HH:MM:SS] label: {REVIEW}",
        NEXT_REVIEW,
        f"[HH:MM:SS] RESULT: your-turn {REVIEW}",
    ]


def test_wc15_failing_issue_cache_opens_the_gate_and_ends_idle(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.error = "down"

    harness.start()

    assert harness.run(timedelta(minutes=30)) == 0
    assert harness.lines() == [
        "[HH:MM:SS] GitHub check failed: down; watching the builds only",
        "[HH:MM:SS] watching 43; 0 builds known",
        "[HH:MM:SS] RESULT: idle",
    ]
    assert harness.clock() - START == timedelta(minutes=20)
    assert harness.err == []


def test_entry_not_in_the_issue_cache_exits_2(make_harness: MakeHarness) -> None:
    harness = make_harness()
    harness.cache.issues["mcp_coder"] = {}

    harness.start()

    assert harness.run(timedelta(minutes=5)) == 2
    assert harness.out == []
    assert harness.err == ["me/mcp_coder#43: not in the issue cache"]
