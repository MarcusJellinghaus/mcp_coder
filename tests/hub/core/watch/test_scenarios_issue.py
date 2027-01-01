"""Watch contract scenarios "Single issue (issue)" (``docs/hub/watch-contract.md``)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.model import Fact
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.sources.sessions import SessionPart
from mcp_coder.hub.core.watch.options import Entry, WatchOptions
from mcp_coder.jenkins_operations.models import ExecutorSummary
from mcp_coder.utils import watch_follow
from tests.hub.core.watch.harness import (
    JOB,
    KEY,
    MCP_CODER,
    MINUTE,
    START,
    WatchHarness,
    issue_entry,
    make_build,
    waiting_since,
)
from tests.hub.session_fixtures import make_assessment, make_session

MakeHarness = Callable[..., WatchHarness]

IMPL = "status-06:implementing"
REVIEW = "status-07:code-review"
PLAN_READY = "status-05:plan-ready"
READY_PR = "status-08:ready-pr"
PR_CREATING = "status-09:pr-creating"
PR_CREATED = "status-10:pr-created"
COMMENTS = "status-91:pr-review-comments"
FAILED = "status-06f:implementing-failed"
NEXT_REVIEW = "[HH:MM:SS] next: /implementation_review_supervisor"
WAITING_IDLE = "waiting: nothing running or queued"
LONG = timedelta(minutes=30)


def ts(text: str) -> str:
    """Return ``text`` with the contract's time-stamp placeholder."""
    return f"[HH:MM:SS] {text}"


def build_line(status: str, number: int = 7, step: str = "implement") -> str:
    """Return the build line of ``mcp_coder - #43 - <step> - #<n>``."""
    return ts(f"{status:<8} #{number}  mcp_coder - #43 - {step} - #{number}")


def started(label: str, step: str = "implement") -> list[str]:
    """Return the start lines of a watch with build #7 running and ``label``."""
    return [
        build_line("running", step=step),
        ts(f"label: {label}"),
        ts("watching 43; 1 builds known"),
    ]


def label_log(before: str, after: str) -> str:
    """Return a console log whose last line changes the label."""
    return f"Successfully updated issue #43 label: {before} → {after}\n"


def saved_name(log_dir: Path, number: int = 7) -> str:
    """Return a saved log's normalised path."""
    return f"{log_dir / f'jenkins_log_43_implement_{number}'}_<YYYY-MM-DD_HH-MM-SS>.txt"


@pytest.fixture(name="make_harness")
def fixture_make_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MakeHarness]:
    """Return a factory of mode-``issue`` harnesses for issue 43; stop them after."""
    made: list[WatchHarness] = []

    def make(hub_json: dict[str, Any] | None = None, **overrides: Any) -> WatchHarness:
        options = WatchOptions(
            mode="issue", entries=(issue_entry(),), log_dir=tmp_path / "logs"
        )
        harness = WatchHarness(
            tmp_path, monkeypatch, replace(options, **overrides), hub_json=hub_json
        )
        made.append(harness)
        return harness

    yield make
    for harness in made:
        harness.stop()


def start_running(
    make_harness: MakeHarness, label: str, step: str = "implement", **overrides: Any
) -> WatchHarness:
    """Start a watch of issue 43 at ``label`` with build #7 of ``step`` running."""
    harness = make_harness(**overrides)
    harness.cache.set_issue(labels=[label])
    harness.jenkins.builds = [make_build(7, status="running", step=step)]
    harness.start()
    assert harness.lines() == started(label, step)
    return harness


def start_idle(
    make_harness: MakeHarness, labels: list[str], **issue: Any
) -> WatchHarness:
    """Start a watch of issue 43 with ``labels`` and no build."""
    harness = make_harness()
    harness.cache.set_issue(labels=labels, **issue)
    harness.start()
    return harness


def test_wc18_log_label_then_read_gives_your_turn(make_harness: MakeHarness) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, "success", harness.clock(), label_log(IMPL, REVIEW))
    harness.cache.set_issue(labels=[REVIEW])

    assert harness.run(LONG) == 0
    assert harness.lines() == started(IMPL) + [
        build_line("success"),
        f"  label: {IMPL} → {REVIEW}",
        NEXT_REVIEW,
        ts(f"RESULT: your-turn {REVIEW}"),
    ]
    assert not harness.options.log_dir.exists()


def test_wc97_no_label_line_when_the_log_repeats_the_label(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness, REVIEW)
    harness.jenkins.finish(7, "success", harness.clock(), label_log(IMPL, REVIEW))

    assert harness.run(LONG) == 0
    lines = harness.lines()
    assert build_line("success") in lines
    assert not [text for text in lines if text.startswith("  label: ")], lines


def test_wc19_two_reads_without_status_label(make_harness: MakeHarness) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, "success", harness.clock())
    harness.cache.set_issue(labels=[])

    assert harness.run(LONG) == 0
    assert harness.lines() == started(IMPL) + [
        build_line("success"),
        ts("label: none"),
        ts("RESULT: your-turn none"),
    ]


def test_wc20_ignore_label_gives_your_turn_without_next(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, "success", harness.clock())
    harness.cache.set_issue(labels=[IMPL, "Blocked"])

    assert harness.run(LONG) == 0
    assert harness.lines() == started(IMPL) + [
        build_line("success"),
        ts(f"RESULT: your-turn {IMPL} (Blocked)"),
    ]


def test_wc21_open_blocker_gives_your_turn(make_harness: MakeHarness) -> None:
    label = "status-02:awaiting-planning"
    harness = start_idle(make_harness, [label], blocked_by_open=1)

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"label: {label}"),
        ts(f"RESULT: your-turn {label} (blocked by dependency)"),
    ]


def test_wc22_two_status_labels(make_harness: MakeHarness) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, "success", harness.clock())
    harness.cache.set_issue(labels=[IMPL, REVIEW])

    assert harness.run(LONG) == 0
    assert harness.lines() == started(IMPL) + [
        build_line("success"),
        ts(f"label: {IMPL},{REVIEW}"),
        ts(f"RESULT: your-turn {IMPL},{REVIEW}"),
    ]


def test_wc23_unknown_status_label(make_harness: MakeHarness) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, "success", harness.clock())
    harness.cache.set_issue(labels=["status-42:unknown"])

    assert harness.run(LONG) == 0
    assert harness.lines() == started(IMPL) + [
        build_line("success"),
        ts("label: status-42:unknown"),
        ts("RESULT: your-turn status-42:unknown"),
    ]


def test_wc24_merged_label_is_done(make_harness: MakeHarness) -> None:
    harness = start_idle(make_harness, ["status-99:merged"])

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts("label: status-99:merged"),
        ts("RESULT: done status-99:merged"),
    ]


def test_wc25_closed_issue_is_done(make_harness: MakeHarness) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, "success", harness.clock())
    harness.cache.set_issue(labels=[IMPL], state="closed")

    assert harness.run(LONG) == 0
    assert harness.lines() == started(IMPL) + [
        build_line("success"),
        ts("RESULT: done closed"),
    ]


def test_wc26_busy_label_after_the_build_ended_is_stuck(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, "success", harness.clock())

    assert harness.run(LONG) == 0
    lines = [re.sub(r" \d\d:\d\d\)$", " HH:MM)", line) for line in harness.lines()]
    assert lines == started(IMPL) + [
        build_line("success"),
        ts(
            f"RESULT: stuck {IMPL} (no build running, label is stuck; "
            "last implement build #7 ended success HH:MM)"
        ),
    ]


@pytest.mark.parametrize(
    ("bot", "suffix"),
    [(True, ""), (False, "; Launch bot off: dispatch only by the scheduled job")],
    ids=["wc27-launch-bot-on", "wc28-launch-bot-off"],
)
def test_wc27_wc28_pickup_label_waits_then_idle(
    make_harness: MakeHarness, bot: bool, suffix: str
) -> None:
    hub_json: dict[str, Any] = {"launch": {"bot": True}}
    if not bot:
        hub_json["repos"] = {"mcp_coder": {"bot": False}}
    harness = make_harness(hub_json=hub_json)
    harness.cache.set_issue(labels=[READY_PR])
    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"label: {READY_PR}"),
        ts("watching 43; 0 builds known"),
        ts(f"{WAITING_IDLE}{suffix}{waiting_since(START)}"),
        ts("RESULT: idle"),
    ]
    assert harness.clock() - START == timedelta(minutes=20)


def test_wc29_dispatch_label_after_its_build_ended_is_stuck(
    make_harness: MakeHarness,
) -> None:
    step = 2 * MINUTE  # every step reads the issue, so the read after the end is M3's
    harness = make_harness()
    harness.cache.set_issue(labels=[PLAN_READY])
    harness.jenkins.summary = ExecutorSummary(
        1, 4, 1, queued_labels=("mcp_coder - #43 - implement",)
    )
    harness.start()
    assert harness.lines() == [
        ts(f"label: {PLAN_READY}"),
        ts("watching 43; 0 builds known"),
    ]

    harness.jenkins.summary = ExecutorSummary(1, 4, 0)
    harness.jenkins.put(
        replace(make_build(7, status="running"), timestamp=harness.clock())
    )
    harness.advance(step)
    harness.jenkins.finish(7, "success", harness.clock())

    assert harness.run(LONG, step) == 0
    assert harness.lines()[2:] == [
        build_line("running"),
        build_line("success"),
        ts(
            f"RESULT: stuck {PLAN_READY} "
            f"(build #7 ended success, label still {PLAN_READY})"
        ),
    ]


def test_wc30_label_ahead_of_the_running_build_is_stuck(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness, IMPL)
    harness.cache.set_issue(labels=[REVIEW])

    assert harness.run(LONG) == 0
    assert harness.lines() == started(IMPL) + [
        ts(f"label: {REVIEW}"),
        ts(
            f"RESULT: stuck {REVIEW} "
            f"(build #7 implement still running, label already {REVIEW})"
        ),
    ]


def test_wc31_build_waiting_for_an_agent_counts_as_queued(
    make_harness: MakeHarness, tmp_path: Path
) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=[IMPL])
    unnamed = replace(make_build(9, status="running"), display_name="#9", label=None)
    harness.jenkins.builds = [unnamed]
    harness.start()
    for _ in range(5):  # the 3-min M1 grace passes while #9 waits
        harness.advance()
    assert harness.exit_code is None

    harness.jenkins.put(
        replace(unnamed, display_name="mcp_coder - #43 - implement - #9")
    )
    harness.advance()
    harness.jenkins.finish(9, "failure", harness.clock())

    assert harness.run(LONG) == 0
    lines = harness.lines()
    assert lines[:4] == [
        ts(f"label: {IMPL}"),
        ts("watching 43; 0 builds known"),
        build_line("running", 9),
        build_line("failure", 9),
    ]
    assert lines[4].startswith(f"  log: {saved_name(tmp_path / 'logs', 9)} (")
    assert lines[-1] == ts("RESULT: problem")


def test_wc96_running_line_waits_for_the_build_name(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=[IMPL])
    harness.start()
    unnamed = replace(
        make_build(9, status="running"), display_name="#9", timestamp=harness.clock()
    )
    harness.jenkins.put(unnamed)
    for _ in range(3):
        harness.advance()
    head = [ts(f"label: {IMPL}"), ts("watching 43; 0 builds known")]
    assert harness.lines() == head

    harness.jenkins.put(
        replace(unnamed, display_name="mcp_coder - #43 - implement - #9")
    )
    for _ in range(3):
        harness.advance()

    assert harness.exit_code is None
    assert harness.lines() == [*head, build_line("running", 9)]


SCANNED_LOG = (
    "Started\n"
    "command execution ===\n"
    "mcp_coder - ERROR - implementation failed\n"
    f"Successfully updated issue #43 label: {IMPL} → {FAILED}\n"
    "archive after execution ===\n"
    "Finished: FAILURE\n"
)


@pytest.mark.parametrize("status", ["failure", "unstable", "aborted"])
def test_wc32_failed_build_prints_its_log_block_and_saves_the_log(
    make_harness: MakeHarness, status: str
) -> None:
    harness = start_running(make_harness, IMPL)
    harness.jenkins.finish(7, status, harness.clock(), SCANNED_LOG)

    assert harness.run(LONG) == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == started(IMPL) + [
        build_line(status),
        f"  log: {saved_name(log_dir)} (6 lines; command section: lines 2-5; "
        "error 1, decision 1, warning 0)",
        f"  label: {IMPL} → {FAILED}",
        "       3: mcp_coder - ERROR - implementation failed",
        f"       4: Successfully updated issue #43 label: {IMPL} → {FAILED}",
        ts("RESULT: problem"),
    ]
    (saved,) = log_dir.iterdir()
    assert saved.read_bytes() == harness.log_cache.path(JOB, 7).read_bytes()


def test_failed_build_whose_log_cannot_be_saved_is_still_a_problem(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness, IMPL)
    harness.options.log_dir.write_text("a file, not a folder", encoding="utf-8")
    harness.jenkins.finish(7, "failure", harness.clock(), SCANNED_LOG)

    assert harness.run(LONG) == 0
    lines = harness.lines()
    assert lines[:4] == started(IMPL) + [build_line("failure")]
    assert lines[4].startswith("  log download failed: ")
    assert lines[5:] == [f"  label: {IMPL} → {FAILED}", ts("RESULT: problem")]


def run_to_pr_created(make_harness: MakeHarness) -> WatchHarness:
    """Run WC-33 up to its ``PR created`` line."""
    harness = start_running(make_harness, PR_CREATING, step="create-pr")
    harness.jenkins.finish(
        7, "success", harness.clock(), label_log(PR_CREATING, PR_CREATED)
    )
    harness.cache.set_issue(labels=[PR_CREATED])
    harness.wait_for("PR created", LONG)
    assert harness.lines() == started(PR_CREATING, step="create-pr") + [
        build_line("success", step="create-pr"),
        f"  label: {PR_CREATING} → {PR_CREATED}",
        ts("PR created"),
    ]
    return harness


def test_wc33_pr_created_then_review_comments(make_harness: MakeHarness) -> None:
    harness = run_to_pr_created(make_harness)
    before = harness.lines()
    harness.cache.set_issue(labels=[COMMENTS])

    assert harness.run(LONG) == 0
    assert harness.lines() == before + [
        ts(f"label: {COMMENTS}"),
        ts("next: /pr_comment_triage"),
        ts(f"RESULT: your-turn {COMMENTS}"),
    ]
    assert not harness.options.log_dir.exists()


def test_wc34_follow_up_label_unchanged_for_ten_minutes(
    make_harness: MakeHarness,
) -> None:
    harness = run_to_pr_created(make_harness)
    before = harness.lines()
    printed = harness.clock()

    assert harness.run(LONG) == 0
    assert harness.lines() == before + [ts(f"RESULT: your-turn {PR_CREATED}")]
    assert harness.clock() - printed == timedelta(minutes=10)


def test_wc35_build_waiting_for_an_agent_restarts_the_timer(
    make_harness: MakeHarness,
) -> None:
    harness = run_to_pr_created(make_harness)
    before = harness.lines()
    unnamed = replace(make_build(9, status="running"), display_name="#9", label=None)
    harness.jenkins.put(unnamed)
    harness.wait_for("executor build waits", LONG)
    harness.jenkins.remove(9)

    assert harness.run(LONG) == 0
    assert harness.lines() == before + [
        ts("executor build waits for an agent; timer restarted"),
        ts(f"RESULT: your-turn {PR_CREATED}"),
    ]


def test_wc36_quiet_log_is_stalled(make_harness: MakeHarness) -> None:
    harness = make_harness(stall=timedelta(minutes=30))
    harness.cache.set_issue(labels=[IMPL])
    harness.jenkins.builds = [make_build(7, status="running")]
    harness.jenkins.progress[(JOB, 7)] = ("step 1\nstep 2\n", 14)
    harness.start()

    assert harness.run(timedelta(minutes=40)) == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == started(IMPL) + [
        ts(f"no new log output for 30 min: {build_line('running')[11:]}"),
        f"  log: {saved_name(log_dir)} (last 20 lines, not scanned)",
        ts("RESULT: stalled"),
    ]
    assert harness.clock() - START == timedelta(minutes=30)
    (saved,) = log_dir.iterdir()
    # The fake returns the same text on every check, so the tail repeats it.
    assert saved.read_text(encoding="utf-8").endswith("step 1\nstep 2\n")


def test_stalled_build_whose_tail_cannot_be_saved_is_still_stalled(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(stall=timedelta(minutes=30))
    harness.options.log_dir.write_text("a file, not a folder", encoding="utf-8")
    harness.cache.set_issue(labels=[IMPL])
    harness.jenkins.builds = [make_build(7, status="running")]
    harness.jenkins.progress[(JOB, 7)] = ("step 1\nstep 2\n", 14)
    harness.start()

    assert harness.run(timedelta(minutes=40)) == 0
    lines = harness.lines()
    assert lines[:4] == started(IMPL) + [
        ts(f"no new log output for 30 min: {build_line('running')[11:]}")
    ]
    assert lines[4].startswith("  log download failed: ")
    assert lines[5:] == [ts("RESULT: stalled")]


def test_wc37_build_running_for_report_minutes_is_a_heartbeat(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness, IMPL)
    size = 0
    while harness.exit_code is None:  # the log keeps growing
        assert harness.clock() - START < timedelta(minutes=130)
        size += 1
        harness.jenkins.progress[(JOB, 7)] = ("more\n", size)
        harness.advance(5 * MINUTE)

    assert harness.exit_code == 0
    assert harness.lines() == started(IMPL) + [
        ts(f"still {build_line('running')[11:]}"),
        ts("RESULT: heartbeat"),
    ]
    assert harness.clock() - START == timedelta(minutes=120)
    assert not harness.options.log_dir.exists()


def test_wc38_failure_within_the_m2_grace_is_a_problem(
    make_harness: MakeHarness,
) -> None:
    harness = start_running(make_harness, REVIEW)
    harness.jenkins.finish(7, "unstable", harness.clock())

    assert harness.run(LONG) == 0
    lines = harness.lines()
    assert lines[:4] == started(REVIEW) + [build_line("unstable")]
    assert lines[4].startswith(f"  log: {saved_name(harness.options.log_dir)} (")
    assert lines[5:] == [ts("RESULT: problem")]


def test_wc39_engine_side_unnamed_entry_at_a_human_label(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(entries=(Entry("", (MCP_CODER, 43)),))
    harness.cache.set_issue(labels=[REVIEW])
    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"label: {REVIEW}"),
        NEXT_REVIEW,
        ts(f"RESULT: your-turn {REVIEW}"),
    ]


def test_wc89_ignore_status_label_on_a_context_row(make_harness: MakeHarness) -> None:
    harness = start_idle(make_harness, [REVIEW, "Epic"])

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"label: {REVIEW}"),
        ts(f"RESULT: your-turn {REVIEW} (Epic)"),
    ]


def test_wc90_assignment_to_someone_else_is_ignored(make_harness: MakeHarness) -> None:
    harness = start_idle(make_harness, [REVIEW], assignees=["x"])

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"label: {REVIEW}"),
        NEXT_REVIEW,
        ts(f"RESULT: your-turn {REVIEW}"),
    ]


def test_wc91_live_session_is_ignored(make_harness: MakeHarness) -> None:
    harness = make_harness()
    harness.cache.set_issue(labels=[REVIEW])
    session = make_session(43, repo=MCP_CODER)
    part = SessionPart(session, make_assessment(session["folder"]), False)
    harness.sessions.result = SourceResult(facts={KEY: Fact((part,), START)})
    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"label: {REVIEW}"),
        NEXT_REVIEW,
        ts(f"RESULT: your-turn {REVIEW}"),
    ]


def test_wc115_no_idle_on_an_old_build_list(make_harness: MakeHarness) -> None:
    harness = make_harness(hub_json={"launch": {"bot": True}})
    harness.cache.set_issue(labels=[READY_PR])
    harness.start()
    harness.freeze_list()
    harness.advance(30 * MINUTE)
    assert harness.exit_code is None
    last_old = harness.clock()
    harness.thaw_list()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"label: {READY_PR}"),
        ts("watching 43; 0 builds known"),
        ts(f"{WAITING_IDLE}{waiting_since(START)}"),
        ts("RESULT: idle"),
    ]
    assert harness.clock() - last_old == timedelta(minutes=20)


def test_wc117_follow_up_timer_waits_for_a_fresh_build_list(
    make_harness: MakeHarness,
) -> None:
    harness = start_idle(make_harness, [PR_CREATED])
    before = [
        ts(f"label: {PR_CREATED}"),
        ts("PR created"),
        ts("watching 43; 0 builds known"),
    ]
    assert harness.lines() == before
    harness.freeze_list()
    harness.advance(3 * MINUTE)
    harness.advance(15 * MINUTE)
    assert harness.exit_code is None
    harness.thaw_list()
    harness.advance()

    assert harness.exit_code == 0
    assert harness.lines() == before + [
        ts("Jenkins build list is old: listed HH:MM:SS"),
        ts("Jenkins build list is fresh again: listed HH:MM:SS"),
        ts(f"RESULT: your-turn {PR_CREATED}"),
    ]


def test_wc119_old_build_list_is_reported_once(make_harness: MakeHarness) -> None:
    # A running build keeps every other result away.
    harness = start_running(make_harness, IMPL)
    before = harness.lines()
    old = ts("Jenkins build list is old: listed HH:MM:SS")
    fresh = ts("Jenkins build list is fresh again: listed HH:MM:SS")
    harness.freeze_list()
    # The first step on the old list comes after a gap, as after a sleep.
    harness.advance(30 * MINUTE)
    for _ in range(4):
        harness.advance()
    assert harness.lines() == before
    harness.advance()
    assert harness.lines() == before + [old]
    for _ in range(10):
        harness.advance()
    assert harness.lines() == before + [old]
    assert harness.exit_code is None

    harness.thaw_list()
    harness.advance()
    harness.advance()

    assert harness.lines() == before + [old, fresh]
    # --important-only must show both lines.
    said = [line for line in harness.out if "Jenkins build list" in line]
    assert len(said) == 2
    assert not any(watch_follow.NOISE.match(line) for line in said)
