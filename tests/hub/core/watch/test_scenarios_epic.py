"""Watch contract scenarios "Epic (epic)" (``docs/hub/watch-contract.md``).

Setting: ``--epic 40``; epic #40 of section ``mcp_coder`` with the open
sub-issues 43 and 44, entries named by their number. Every test checks that
each key set the watch asks for holds the epic's key.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest

from mcp_coder.hub.core.model import Fact, IssueKey
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.watch.options import Entry, WatchOptions
from mcp_coder.jenkins_operations.models import ExecutorSummary
from mcp_coder.utils import watch_follow
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import make_ref
from tests.hub.core.watch.harness import (
    JOB,
    MCP_CODER,
    MINUTE,
    OTHER,
    START,
    WatchHarness,
    make_build,
    waiting_since,
)

MakeHarness = Callable[..., WatchHarness]

EPIC = (MCP_CODER, 40)
K43 = (MCP_CODER, 43)
K44 = (MCP_CODER, 44)
K12 = (OTHER, 12)

PLANNING = "status-03:planning"
PLAN_REVIEW = "status-04:plan-review"
PLAN_READY = "status-05:plan-ready"
IMPL = "status-06:implementing"
READY_PR = "status-08:ready-pr"
PR_CREATED = "status-10:pr-created"
MERGED = "status-99:merged"
LISTED = "; listed HH:MM:SS"
LONG = timedelta(minutes=30)
STUCK = "(no build running, label is stuck)"
QUIET = "[HH:MM:SS] still watching"

OPEN_PR = PrHealth(43, branch="43-x", branch_status="linked", pr_number=7)
NO_PR = PrHealth(43, branch="43-x", branch_status="linked")


def ts(text: str) -> str:
    """Return ``text`` with the contract's time-stamp placeholder."""
    return f"[HH:MM:SS] {text}"


def event(text: str) -> str:
    """Return the normalised ``EVENT:`` line of ``text``."""
    return ts(f"EVENT: {text}{LISTED}")


def line43(status: str, number: int = 1, step: str = "implement") -> str:
    """Return the build line (without time stamp) of ``mcp_coder - #43``."""
    return f"{status:<8} #{number}  mcp_coder - #43 - {step} - #{number}"


def line44(status: str, number: int = 2, step: str = "implement") -> str:
    """Return the build line (without time stamp) of ``mcp_coder - #44``."""
    return f"{status:<8} #{number}  mcp_coder - #44 - {step} - #{number}"


def saved_name(log_dir: Path, issue: int, number: int) -> str:
    """Return a saved log's normalised path."""
    name = f"jenkins_log_{issue}_implement_{number}"
    return f"{log_dir / name}_<YYYY-MM-DD_HH-MM-SS>.txt"


def set_epic(
    harness: WatchHarness,
    children: Sequence[IssueKey] = (K43, K44),
    *,
    state: str = "open",
    fields: bool = True,
) -> None:
    """Put epic #40 into the cache with ``children`` as its ``sub_issues`` refs.

    ``fields=False`` leaves the ``sub_issues`` field out (an old cache).
    """
    harness.cache.set_issue(40, [], state=state)
    if fields:
        epic = cast(dict[str, Any], harness.cache.issues["mcp_coder"][40])
        epic["sub_issues"] = [make_ref(repo, number) for repo, number in children]


def set_pr(harness: WatchHarness, health: PrHealth) -> None:
    """Script the PR fact of #43."""
    harness.pr_health.result = SourceResult(facts={K43: Fact(health, harness.clock())})


def run_for(
    harness: WatchHarness, duration: timedelta, step: timedelta = MINUTE
) -> None:
    """Advance by ``step`` for ``duration``; the watch must not end."""
    end = harness.clock() + duration
    while harness.clock() < end:
        harness.advance(step)
        assert harness.exit_code is None, harness.lines()


def wait_count(
    harness: WatchHarness, text: str, count: int, step: timedelta = MINUTE
) -> None:
    """Advance by ``step`` until ``count`` stdout lines contain ``text``."""
    end = harness.clock() + LONG
    while sum(text in line for line in harness.out) < count:
        assert harness.exit_code is None and harness.clock() < end, harness.lines()
        harness.advance(step)


@pytest.fixture(name="make_harness")
def fixture_make_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MakeHarness]:
    """Return a factory of mode-``epic`` harnesses (Launch bot on); stop them after.

    After the test, every key set the watch asked for must hold the epic.
    """
    made: list[WatchHarness] = []

    def make(**overrides: Any) -> WatchHarness:
        options = WatchOptions(mode="epic", epic=EPIC, log_dir=tmp_path / "logs")
        harness = WatchHarness(
            tmp_path,
            monkeypatch,
            replace(options, **overrides),
            hub_json={"launch": {"bot": True}},
        )
        made.append(harness)
        return harness

    yield make
    for harness in made:
        harness.stop()
        assert all(EPIC in keys for keys in harness.key_sets)


def test_wc71_log_label_then_read_gives_an_event(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [PLANNING])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    harness.jenkins.builds = [
        make_build(1, status="running", step="create-plan", minutes_ago=10)
    ]
    harness.start()
    harness.wait_for("watching", LONG)
    harness.jenkins.finish(
        1,
        "success",
        harness.clock(),
        f"Successfully updated issue #43 label: {PLANNING} → {PLAN_REVIEW}\n",
    )
    harness.cache.set_issue(43, [PLAN_REVIEW])
    harness.wait_for("EVENT:", LONG)
    run_for(harness, LONG)

    assert harness.lines() == [
        ts(line43("running", step="create-plan")),
        ts(f"43 label: {PLANNING}"),
        ts("watching 43; 1 builds known"),
        ts(line43("success", step="create-plan")),
        f"  label: {PLANNING} → {PLAN_REVIEW}",
        ts("43 next: /plan_review_supervisor"),
        event(f"your-turn 43 {PLAN_REVIEW}"),
        QUIET,
    ]


def test_wc72_failing_builds_give_one_event_each(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [IMPL])
    harness.jenkins.builds = [
        make_build(1, status="running", minutes_ago=20),
        make_build(2, status="running", issue=44, minutes_ago=10),
    ]
    harness.start()
    harness.wait_for("watching", LONG)
    harness.jenkins.finish(1, "failure", harness.clock())
    harness.jenkins.finish(2, "unstable", harness.clock())
    harness.wait_for("EVENT: problem 44", LONG)

    lines = harness.lines()
    log_dir = harness.options.log_dir
    assert lines[:5] == [
        ts(line43("running")),
        ts(line44("running")),
        ts(f"43 label: {IMPL}"),
        ts(f"44 label: {IMPL}"),
        ts("watching 43,44; 2 builds known"),
    ]
    assert ts(line43("failure")) in lines
    assert ts(line44("unstable")) in lines
    assert any(x.startswith(f"  log: {saved_name(log_dir, 43, 1)} (") for x in lines)
    assert any(x.startswith(f"  log: {saved_name(log_dir, 44, 2)} (") for x in lines)
    assert lines[-2:] == [event("problem 43"), event("problem 44")]

    harness.jenkins.put(
        replace(make_build(3, status="running"), timestamp=harness.clock())
    )
    harness.advance()
    harness.jenkins.finish(3, "failure", harness.clock() + MINUTE)
    wait_count(harness, "EVENT: problem 43", 2)
    assert harness.exit_code is None


def test_wc72_failing_build_joins_a_candidate_at_a_human_label(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    harness.jenkins.builds = [
        make_build(1, status="running", minutes_ago=20),
        make_build(2, status="running", issue=44, minutes_ago=10),
    ]
    harness.start()
    harness.wait_for("watching", LONG)
    assert ts("watching 43; 2 builds known") in harness.lines()
    harness.jenkins.finish(2, "failure", harness.clock())

    harness.wait_for("EVENT: problem 44", LONG)
    assert harness.exit_code is None


def test_wc72_build_that_ended_before_its_issue_became_a_candidate(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(45, [IMPL])
    harness.jenkins.builds = [
        make_build(1, status="running", minutes_ago=20),
        make_build(4, status="running", issue=45, minutes_ago=10),
    ]
    harness.start()
    harness.wait_for("watching", LONG)
    harness.jenkins.finish(4, "failure", harness.clock())
    run_for(harness, 5 * MINUTE)
    set_epic(harness, (K43, (MCP_CODER, 45)))
    harness.wait_for("45 label:", LONG)
    run_for(harness, 5 * MINUTE)

    lines = harness.lines()
    assert not any("#45 - implement - #4" in line for line in lines)
    assert not any("problem 45" in line for line in lines)


def test_wc96_running_line_of_a_new_candidate_waits_for_the_build_name(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(45, [IMPL])
    unnamed = replace(
        make_build(4, status="running", issue=45, minutes_ago=0), display_name="#4"
    )
    harness.jenkins.builds = [make_build(1, status="running", minutes_ago=0), unnamed]
    harness.start()
    harness.wait_for("watching", LONG)
    set_epic(harness, (K43, (MCP_CODER, 45)))
    harness.wait_for("45 label:", LONG)
    run_for(harness, 3 * MINUTE)
    named = "mcp_coder - #45 - implement - #4"
    assert not any(named in line for line in harness.lines())

    harness.jenkins.put(replace(unnamed, display_name=named))
    run_for(harness, 3 * MINUTE)

    lines = harness.lines()
    assert [line for line in lines if named in line] == [ts(f"running  #4  {named}")]


def test_wc73_quiet_logs_give_one_stalled_event_each(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [IMPL])
    harness.jenkins.builds = [
        make_build(1, status="running", minutes_ago=0),
        make_build(2, status="running", issue=44, minutes_ago=0),
    ]
    harness.jenkins.progress[(JOB, 1)] = ("step 1\n", 7)
    harness.jenkins.progress[(JOB, 2)] = ("step 1\n", 7)
    harness.start()
    harness.wait_for("EVENT: stalled 44", timedelta(minutes=75))
    run_for(harness, 10 * MINUTE)

    log_dir = harness.options.log_dir
    assert harness.lines() == [
        ts(line43("running")),
        ts(line44("running")),
        ts(f"43 label: {IMPL}"),
        ts(f"44 label: {IMPL}"),
        ts("watching 43,44; 2 builds known"),
        *[QUIET] * 2,
        ts(f"no new log output for 60 min: {line43('running')}"),
        f"  log: {saved_name(log_dir, 43, 1)} (last 20 lines, not scanned)",
        event("stalled 43"),
        ts(f"no new log output for 60 min: {line44('running')}"),
        f"  log: {saved_name(log_dir, 44, 2)} (last 20 lines, not scanned)",
        event("stalled 44"),
    ]


def _grow(harness: WatchHarness, until: timedelta, step: timedelta) -> None:
    """Advance by ``step`` until ``until`` after ``START``; #1's log keeps growing."""
    size = 0
    while harness.clock() - START < until:
        size += 1
        harness.jenkins.progress[(JOB, 1)] = ("more\n", size)
        harness.advance(step)
        assert harness.exit_code is None


def test_wc74_heartbeat_once_per_interval(make_harness: MakeHarness) -> None:
    harness = make_harness(report=timedelta(minutes=120))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.jenkins.builds = [make_build(1, status="running", minutes_ago=0)]
    harness.start()
    _grow(harness, timedelta(minutes=245), 5 * MINUTE)

    assert harness.lines() == [
        ts(line43("running")),
        ts(f"43 label: {IMPL}"),
        ts("watching 43; 1 builds known"),
        *[QUIET] * 4,
        ts(f"still {line43('running')}"),
        event("heartbeat 43"),
        *[QUIET] * 4,
        ts(f"still {line43('running')}"),
        event("heartbeat 43"),
    ]


def test_wc74_build_older_than_report_gets_its_event_at_once(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(report=timedelta(minutes=120))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.jenkins.builds = [make_build(1, status="running", minutes_ago=130)]
    harness.start()
    harness.wait_for("watching", LONG)
    harness.advance()

    assert harness.lines()[2:5] == [
        ts("watching 43; 1 builds known"),
        ts(f"still {line43('running')}"),
        event("heartbeat 43"),
    ]


WAITING_IDLE = "waiting: nothing running or queued"


def test_wc75_waiting_event_once_per_wait(make_harness: MakeHarness) -> None:
    harness = make_harness(idle=timedelta(minutes=5))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [READY_PR])
    harness.start()
    harness.wait_for("EVENT: waiting", LONG)
    run_for(harness, 10 * MINUTE)

    assert harness.lines() == [
        ts(f"43 label: {READY_PR}"),
        ts("watching 43; 0 builds known"),
        ts(f"43 {WAITING_IDLE}{waiting_since(START)}"),
        event(f"waiting 43 {READY_PR} ({WAITING_IDLE})"),
    ]

    harness.cache.set_issue(43, [PLAN_READY])
    harness.wait_for(f"43 label: {PLAN_READY}", LONG)
    harness.cache.set_issue(43, [READY_PR])
    wait_count(harness, f"EVENT: waiting 43 {READY_PR}", 2)


def test_wc76_waiting_event_names_busy_executors(make_harness: MakeHarness) -> None:
    harness = make_harness(idle=timedelta(minutes=5))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [READY_PR])
    harness.jenkins.summary = ExecutorSummary(
        2, 2, 1, queued_labels=("other - #99 - implement",)
    )
    harness.start()
    harness.wait_for("EVENT: waiting", LONG)

    busy = "waiting: executors busy 2/2; queue: 1"
    expected = [
        ts(f"43 label: {READY_PR}"),
        ts("watching 43; 0 builds known"),
        ts(f"43 {busy}{waiting_since(START)}"),
        event(f"waiting 43 {READY_PR} ({busy})"),
    ]
    assert harness.lines() == expected

    harness.jenkins.summary = ExecutorSummary(
        2, 2, 2, queued_labels=("other - #99 - implement", "other - #98 - implement")
    )
    run_for(harness, 10 * MINUTE)

    assert harness.lines() == expected


def _wait_after_a_long_build(
    make_harness: MakeHarness,
) -> tuple[WatchHarness, datetime]:
    """43's #1 runs 90 min; 30 min in, 43 turns to ``status-08``; #1 ends ``success``.

    Returns:
        The harness, stepped up to #1's end, and #1's end.
    """
    harness = make_harness(idle=timedelta(minutes=5))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.jenkins.builds = [make_build(1, status="running", minutes_ago=0)]
    harness.start()
    harness.wait_for("watching", LONG)
    _grow(harness, timedelta(minutes=30), MINUTE)
    harness.cache.set_issue(43, [READY_PR])
    harness.wait_for(f"43 label: {READY_PR}", LONG)
    _grow(harness, timedelta(minutes=90), MINUTE)
    end = harness.clock()
    harness.jenkins.finish(1, "success", end)
    return harness, end


def test_wc98_no_waiting_event_right_after_a_long_build(
    make_harness: MakeHarness,
) -> None:
    harness, end = _wait_after_a_long_build(make_harness)
    wait_count(harness, f"EVENT: waiting 43 {READY_PR}", 1)

    assert harness.clock() - end >= timedelta(minutes=5)
    lines = harness.lines()
    assert ts(line43("success")) in lines
    assert [line for line in lines if "43 waiting:" in line] == [
        ts(f"43 {WAITING_IDLE}{waiting_since(end)}")
    ]
    assert lines[-1] == event(f"waiting 43 {READY_PR} ({WAITING_IDLE})")


def test_wc98_build_leaving_the_list_gives_no_second_waiting_event(
    make_harness: MakeHarness,
) -> None:
    harness, _ = _wait_after_a_long_build(make_harness)
    wait_count(harness, f"EVENT: waiting 43 {READY_PR}", 1)
    harness.jenkins.remove(1)
    run_for(harness, LONG)

    lines = harness.lines()
    assert sum("EVENT: waiting 43" in line for line in lines) == 1
    assert sum("43 waiting:" in line for line in lines) == 1


def test_wc77_stuck_event_and_the_entry_stays(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.start()
    harness.wait_for("EVENT: stuck", LONG)
    run_for(harness, 10 * MINUTE)

    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts("watching 43; 0 builds known"),
        event(f"stuck 43 {IMPL} {STUCK}"),
    ]


def test_wc78_since_findings_of_open_candidates(make_harness: MakeHarness) -> None:
    harness = make_harness(since=120.0)
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    harness.jenkins.builds = [
        make_build(1, status="failure", minutes_ago=15, minutes=5),
        make_build(2, status="failure", issue=44, minutes_ago=40, minutes=10),
    ]
    harness.start()
    harness.wait_for("watching", LONG)

    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts(f"unresolved 43: {JOB} #1 failure"),
        ts(f"unresolved 44: {JOB} #2 failure"),
        event("unresolved 43"),
        event("unresolved 44"),
        ts("watching 43; 2 builds known"),
    ]


def test_wc79_one_event_per_state(make_harness: MakeHarness) -> None:
    step = 2 * MINUTE  # every step reads the issue
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.start()
    harness.wait_for("watching", LONG, step)
    for label in (PLAN_REVIEW, IMPL, PLAN_REVIEW):
        harness.cache.set_issue(43, [label])
        harness.advance(step)
    run_for(harness, 2 * step, step)

    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts("watching 43; 0 builds known"),
        ts(f"43 label: {PLAN_REVIEW}"),
        ts("43 next: /plan_review_supervisor"),
        event(f"your-turn 43 {PLAN_REVIEW}"),
        ts(f"43 label: {IMPL}"),
        ts(f"43 label: {PLAN_REVIEW}"),
    ]


def test_wc79_child_no_longer_a_sub_issue_leaves_silently(
    make_harness: MakeHarness,
) -> None:
    step = 2 * MINUTE
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [IMPL])
    harness.start()
    harness.wait_for("watching", LONG, step)
    set_epic(harness, (K43,))
    harness.advance(step)
    harness.cache.set_issue(44, [PLAN_REVIEW])
    run_for(harness, 3 * step, step)

    lines = harness.lines()
    assert not any(line.startswith(ts(f"44 label: {PLAN_REVIEW}")) for line in lines)
    assert not any("EVENT: your-turn 44" in line for line in lines)


def test_wc80_watch_only_decides_on_the_first_read_after_start(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(watch_only=True)
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL, "Epic"])
    harness.cache.set_issue(44, [IMPL], blocked_by_open=1)
    harness.start()
    harness.wait_for("watching", LONG)
    assert not any("EVENT:" in line for line in harness.lines())
    harness.wait_for("EVENT: your-turn 44", LONG)

    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts(f"44 label: {IMPL}"),
        ts("watching 43,44; 0 builds known"),
        event(f"your-turn 43 {IMPL} (Epic)"),
        event(f"your-turn 44 {IMPL} (blocked by dependency)"),
    ]


def test_wc80_without_watch_only_events_follow_the_start(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL, "Epic"])
    harness.cache.set_issue(44, [IMPL], blocked_by_open=1)
    harness.start()
    harness.wait_for("watching", LONG)

    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts(f"44 label: {IMPL}"),
        ts("watching 43,44; 0 builds known"),
        event(f"your-turn 43 {IMPL} (Epic)"),
        event(f"your-turn 44 {IMPL} (blocked by dependency)"),
    ]


def _start_running_43(make_harness: MakeHarness) -> WatchHarness:
    """Start watching 43 at ``status-06`` with its build #1 running."""
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.jenkins.builds = [make_build(1, status="running")]
    harness.start()
    harness.wait_for("watching", LONG)
    return harness


RUNNING_43_START = [
    ts(line43("running")),
    ts(f"43 label: {IMPL}"),
    ts("watching 43; 1 builds known"),
]


def test_wc81_closed_epic_is_done(make_harness: MakeHarness) -> None:
    harness = _start_running_43(make_harness)
    set_epic(harness, (K43,), state="closed")

    assert harness.run(LONG) == 0
    assert harness.lines() == RUNNING_43_START + [ts(f"RESULT: done 40{LISTED}")]


def test_wc82_every_candidate_finished_is_done(make_harness: MakeHarness) -> None:
    step = 2 * MINUTE
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [IMPL])
    harness.start()
    harness.wait_for("watching", LONG)
    harness.cache.set_issue(43, [MERGED])
    harness.cache.set_issue(44, [IMPL], state="closed")

    assert harness.run(LONG, step) == 0
    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts(f"44 label: {IMPL}"),
        ts("watching 43,44; 0 builds known"),
        ts(f"43 label: {MERGED}"),
        event(f"done 43 {MERGED}"),
        event("done 44 closed"),
        ts(f"RESULT: done 40{LISTED}"),
    ]


def test_wc82_children_gone_from_the_cache_is_done(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [IMPL])
    harness.start()
    harness.wait_for("watching", LONG)
    del harness.cache.issues["mcp_coder"][43]
    del harness.cache.issues["mcp_coder"][44]

    assert harness.run(LONG, 2 * MINUTE) == 0
    assert harness.lines()[-1] == ts(f"RESULT: done 40{LISTED}")


def test_wc83_jenkins_error_ends_the_epic_watch(make_harness: MakeHarness) -> None:
    harness = _start_running_43(make_harness)
    harness.jenkins.error = "down"

    assert harness.run(LONG) == 3
    assert harness.lines() == RUNNING_43_START + [
        ts("Jenkins error: down"),
        ts("Jenkins error: down"),
        ts(f"RESULT: jenkins-error{LISTED}"),
    ]


PR_CREATED_START = [
    ts(f"43 label: {PR_CREATED}"),
    ts("43 PR created"),
    ts("watching 43; 0 builds known"),
]


def _start_pr_created(make_harness: MakeHarness, **overrides: Any) -> WatchHarness:
    """Start watching 43 at ``status-10`` with its PR #7 open."""
    harness = make_harness(**overrides)
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [PR_CREATED])
    set_pr(harness, OPEN_PR)
    harness.start()
    harness.wait_for("watching", LONG)
    return harness


def test_wc84_no_idle_result_in_epic_mode(make_harness: MakeHarness) -> None:
    harness = _start_pr_created(make_harness, idle=timedelta(minutes=1))
    run_for(harness, timedelta(hours=3), 10 * MINUTE)

    # with 10-min steps a quiet line falls 30 min after the last line
    assert harness.lines() == PR_CREATED_START + [QUIET] * 6
    raw = harness.out[-1]
    assert watch_follow.EVENT.match(raw)
    assert "EVENT:" not in raw


@pytest.mark.parametrize(
    ("fields", "suffix"),
    [
        (
            False,
            "; the issue cache has no sub_issues / parent fields "
            "(mcp-workspace older than #453?)",
        ),
        (True, ""),
    ],
    ids=["old-cache", "no-sub-issues"],
)
def test_wc85_no_sub_issues_note_prints_once(
    make_harness: MakeHarness, fields: bool, suffix: str
) -> None:
    harness = make_harness()
    set_epic(harness, (), fields=fields)
    harness.start()
    harness.wait_for("watching", LONG)
    run_for(harness, 10 * MINUTE)

    assert harness.lines() == [
        ts(f"note: epic #40: no sub-issues found; watching on{suffix}"),
        ts("watching none; 0 builds known"),
    ]


def test_wc86_sub_issue_of_another_repo(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness, (K12,))
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.jenkins.builds = [
        make_build(2, status="running", issue=12, repo="other", minutes_ago=10)
    ]
    harness.start()
    harness.wait_for("watching", LONG)
    harness.jenkins.finish(2, "failure", harness.clock())
    harness.wait_for("EVENT:", LONG)

    lines = harness.lines()
    log_dir = harness.options.log_dir
    assert lines[:4] == [
        ts("running  #2  other - #12 - implement - #2"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts("watching owner/repo#12; 1 builds known"),
        ts("failure  #2  other - #12 - implement - #2"),
    ]
    assert lines[4].startswith(f"  log: {saved_name(log_dir, 12, 2)} (")
    assert lines[-1] == event("problem owner/repo#12")
    assert harness.exit_code is None


def test_wc86_issues_add_entries_that_are_no_sub_issue(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(entries=(Entry("owner/repo#12", K12),))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [PLAN_REVIEW], section="other")
    harness.start()
    harness.wait_for("watching", LONG)

    lines = harness.lines()
    assert ts(f"43 label: {IMPL}") in lines
    assert ts(f"owner/repo#12 label: {PLAN_REVIEW}") in lines
    assert ts("watching 43,owner/repo#12; 0 builds known") in lines


def test_wc99_done_once_per_entry(make_harness: MakeHarness) -> None:
    harness = make_harness(entries=(Entry("owner/repo#12", K12),))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.start()
    harness.wait_for("watching", LONG)
    harness.cache.set_issue(12, [IMPL], section="other", state="closed")
    harness.wait_for("EVENT: done owner/repo#12", LONG)
    harness.cache.set_issue(12, [MERGED], section="other", state="closed")
    run_for(harness, LONG)

    lines = harness.lines()
    assert event("done owner/repo#12 closed") in lines
    assert ts(f"owner/repo#12 label: {MERGED}") in lines
    assert sum("EVENT: done owner/repo#12" in line for line in lines) == 1


def test_wc87_merged_pr_is_your_turn_once(make_harness: MakeHarness) -> None:
    harness = _start_pr_created(make_harness)
    set_pr(harness, NO_PR)
    harness.wait_for("EVENT:", LONG)
    run_for(harness, LONG)

    assert harness.lines() == PR_CREATED_START + [
        event(f"your-turn 43 {PR_CREATED} (no open PR)"),
        QUIET,
    ]


def test_wc88_problem_then_the_label_result(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL, "Epic"])
    harness.jenkins.builds = [make_build(1, status="running")]
    harness.start()
    harness.wait_for("watching", LONG)
    harness.jenkins.finish(1, "failure", harness.clock())
    harness.wait_for("EVENT: your-turn", LONG)

    lines = harness.lines()
    assert lines[:4] == [
        ts(line43("running")),
        ts(f"43 label: {IMPL}"),
        ts("watching 43; 1 builds known"),
        ts(line43("failure")),
    ]
    assert lines[4].startswith(f"  log: {saved_name(harness.options.log_dir, 43, 1)} (")
    assert lines[-2:] == [
        event("problem 43"),
        event(f"your-turn 43 {IMPL} (Epic)"),
    ]
