"""Watch contract scenarios "Epic (epic)" (``docs/hub/watch-contract.md``).

The ongoing events of an epic watch; how it ends is in
``test_scenarios_epic_end.py``. Setting: ``--epic 40``; epic #40 of section
``mcp_coder`` with the open sub-issues 43 and 44, entries named by their number.
Every test checks that each key set the watch asks for holds the epic's key.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from mcp_coder.jenkins_operations.models import ExecutorSummary
from mcp_coder.utils import watch_follow
from tests.hub.core.watch.epic_helpers import (
    IMPL,
    K43,
    LONG,
    PLAN_READY,
    PLAN_REVIEW,
    PLANNING,
    QUIET,
    READY_PR,
    STUCK,
    MakeHarness,
    event,
    line43,
    line44,
    run_for,
    saved_name,
    set_epic,
    ts,
    wait_count,
    write_run_toml,
)
from tests.hub.core.watch.epic_helpers import (
    fixture_make_harness as fixture_make_harness,
)
from tests.hub.core.watch.harness import (
    JOB,
    MCP_CODER,
    MINUTE,
    OTHER,
    START,
    WatchHarness,
    make_build,
    normalise,
    waiting_since,
)


def empty_block(log_dir: Path, number: int, issue: int) -> str:
    """Return the ``log:`` header of a saved empty log (an unscripted download)."""
    return (
        f"  log: {saved_name(log_dir, issue, number)} (0 lines; no command section, "
        "whole log scanned; error 0, decision 0, warning 0)"
    )


def _wc71_scenario(make_harness: MakeHarness) -> WatchHarness:
    """Run WC-71: #43's build logs a label change, then a read confirms it."""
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
    return harness


def test_wc71_log_label_then_read_gives_an_event(make_harness: MakeHarness) -> None:
    harness = _wc71_scenario(make_harness)

    assert harness.lines() == [
        ts(line43("running", step="create-plan")),
        ts(f"43 label: {PLANNING}"),
        ts("watching 43; 1 builds known"),
        ts(line43("success", step="create-plan")),
        f"  label: {PLANNING} → {PLAN_REVIEW}",
        ts("43 next: /plan_review_supervisor"),
        event(f"your-turn 43 {PLAN_REVIEW}"),
        event("nothing-left 43,44"),
        QUIET,
    ]


def test_noise_hides_the_running_label_and_quiet_lines(
    make_harness: MakeHarness,
) -> None:
    # watch_follow.NOISE must keep matching what the watcher prints, or
    # --important-only lets the noise through.
    harness = _wc71_scenario(make_harness)

    assert [
        normalise(line) for line in harness.out if not watch_follow.NOISE.match(line)
    ] == [
        ts("watching 43; 1 builds known"),
        ts(line43("success", step="create-plan")),
        ts("43 next: /plan_review_supervisor"),
        event(f"your-turn 43 {PLAN_REVIEW}"),
        event("nothing-left 43,44"),
    ]


def test_start_check_problem_prints_the_log_block(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    harness.jenkins.builds = [make_build(1, status="failure", minutes_ago=40)]
    harness.start()
    harness.wait_for("EVENT: problem 43", LONG)

    lines = harness.lines()
    log_dir = harness.options.log_dir
    at = lines.index(ts(f"newest {line43('failure')}"))
    assert lines[at + 1] == empty_block(log_dir, 1, 43)
    assert lines.index(event("problem 43")) > at + 1
    assert len(list(log_dir.glob("jenkins_log_*"))) == 1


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


def _wc74_scenario(make_harness: MakeHarness) -> WatchHarness:
    """Run WC-74: #43's build runs for 245 min with a growing log."""
    harness = make_harness(report=timedelta(minutes=120))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.jenkins.builds = [make_build(1, status="running", minutes_ago=0)]
    harness.start()
    _grow(harness, timedelta(minutes=245), 5 * MINUTE)
    return harness


def test_wc74_heartbeat_once_per_interval(make_harness: MakeHarness) -> None:
    harness = _wc74_scenario(make_harness)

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


def test_wc96_unnamed_build_gets_no_heartbeat_or_stalled_line(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(report=timedelta(minutes=30))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    unnamed = replace(make_build(1, status="running", minutes_ago=0), display_name="#1")
    harness.jenkins.builds = [unnamed]
    harness.jenkins.progress[(JOB, 1)] = ("step 1\n", 7)
    harness.start()
    harness.wait_for("watching", LONG)
    run_for(harness, timedelta(minutes=70), 5 * MINUTE)

    held = harness.lines()
    for word in ("still running", "heartbeat", "stalled", "no new log output"):
        assert not any(word in line for line in held), held

    named = "mcp_coder - #43 - implement - #1"
    harness.jenkins.put(replace(unnamed, display_name=named))
    harness.wait_for("EVENT: heartbeat 43", LONG)

    naming = [line for line in harness.lines()[len(held) :] if named in line]
    assert naming[0] == ts(line43("running"))
    assert ts(f"still {line43('running')}") in naming


WAITING_IDLE = "waiting: nothing running or queued"


def _wc75_scenario(make_harness: MakeHarness) -> WatchHarness:
    """Run WC-75 up to its first wait: #43 at a ready-pr label, nothing running."""
    harness = make_harness(idle=timedelta(minutes=5))
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [READY_PR])
    harness.start()
    harness.wait_for("EVENT: waiting", LONG)
    run_for(harness, 10 * MINUTE)
    return harness


def test_wc75_waiting_event_once_per_wait(make_harness: MakeHarness) -> None:
    harness = _wc75_scenario(make_harness)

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


def _is_still(line: str) -> bool:
    return normalise(line).startswith(ts("still "))


def _is_waiting(line: str) -> bool:
    # ``EVENT: waiting … (waiting: …)`` quotes the reason; only the
    # ``waiting:`` line itself counts.
    return "waiting:" in line and "EVENT: " not in line


@pytest.mark.parametrize(
    ("scenario", "hidden"),
    [
        pytest.param(_wc74_scenario, _is_still, id="heartbeat"),
        pytest.param(_wc75_scenario, _is_waiting, id="waiting"),
    ],
)
def test_noise_hides_still_and_waiting_lines_but_not_their_events(
    make_harness: MakeHarness,
    scenario: Callable[[MakeHarness], WatchHarness],
    hidden: Callable[[str], bool],
) -> None:
    # watch_follow.NOISE must keep matching the watcher's ``still …`` and
    # ``waiting:`` lines while every EVENT: line passes.
    harness = scenario(make_harness)
    raw = harness.out
    shown = [line for line in raw if not watch_follow.NOISE.match(line)]

    assert any(hidden(line) and watch_follow.NOISE.match(line) for line in raw), raw
    assert not any(_is_still(line) or _is_waiting(line) for line in shown), shown
    events = [line for line in raw if "EVENT: " in line]
    assert events
    assert [line for line in shown if "EVENT: " in line] == events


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
        event("nothing-left 43"),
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


def test_label_results_follow_the_start(make_harness: MakeHarness) -> None:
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


UNWATCHED_NOTE = (
    "note: nobody/else#3: repo without a [coordinator.repos.*] section; "
    "watched, not offered"
)
CHILDREN_BODY = """Intro

## Children in other repos

- owner/repo#12
- nobody/else#3

## Related

- owner/repo#13
"""


def test_wc105_child_under_children_in_other_repos_is_a_member(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (), body=CHILDREN_BODY)
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.cache.set_issue(13, [IMPL], section="other")
    harness.jenkins.builds = [
        make_build(2, status="running", issue=12, repo="other", minutes_ago=10),
        make_build(3, status="running", issue=13, repo="other", minutes_ago=10),
    ]
    harness.start()
    harness.wait_for("watching", LONG)
    harness.jenkins.finish(2, "failure", harness.clock())
    harness.jenkins.finish(3, "failure", harness.clock())
    harness.wait_for("EVENT: problem owner/repo#12", LONG)
    run_for(harness, 5 * MINUTE)

    lines = harness.lines()
    assert lines.count(ts(UNWATCHED_NOTE)) == 1
    assert [line for line in lines if UNWATCHED_NOTE not in line][:3] == [
        ts("running  #2  other - #12 - implement - #2"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts("watching owner/repo#12; 1 builds known"),
    ]
    assert not any("#13" in line for line in lines), lines
    assert all((OTHER, 13) not in keys for keys in harness.key_sets)


def test_wc108_added_issue_stays_a_member_without_its_blocker_link(
    make_harness: MakeHarness,
) -> None:
    k9 = (OTHER, 9)
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [PLAN_REVIEW], blocked_by=[(OTHER, 9, "open")])
    harness.cache.set_issue(9, [IMPL], section="other")
    write_run_toml(harness, 'added = ["owner/repo#9"]\n')
    harness.start()
    harness.wait_for("watching", LONG)

    assert harness.lines() == [
        ts(f"owner/repo#9 label: {IMPL}"),
        ts("watching owner/repo#9; 0 builds known"),
    ]
    harness.cache.set_issue(43, [PLAN_REVIEW])
    run_for(harness, 5 * MINUTE)
    harness.cache.set_issue(9, [PLAN_REVIEW], section="other")
    harness.wait_for("EVENT: your-turn owner/repo#9", LONG)

    assert ts(f"owner/repo#9 label: {PLAN_REVIEW}") in harness.lines()
    assert k9 in harness.key_sets[-1]
    assert not any("outside" in line for line in harness.lines())


def test_wc107_outside_blocker_joins_the_scope_and_an_epic_is_not_offered(
    make_harness: MakeHarness,
) -> None:
    k9 = (OTHER, 9)
    note = "note: owner/repo#9: an epic; watched, not offered"
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.start()
    harness.wait_for("watching", LONG)
    assert all(k9 not in keys for keys in harness.key_sets)

    harness.cache.set_issue(43, [IMPL], blocked_by=[(OTHER, 9, "open")])
    end = harness.clock() + LONG
    while not harness.key_sets or k9 not in harness.key_sets[-1]:
        assert harness.clock() < end, harness.key_sets
        harness.advance()
    run_for(harness, 3 * MINUTE)
    assert not any("owner/repo#9" in line for line in harness.lines())

    harness.cache.set_issue(9, ["Epic"], section="other")
    harness.wait_for(note, LONG)
    run_for(harness, 10 * MINUTE)

    lines = harness.lines()
    assert lines.count(ts(note)) == 1
    assert [line for line in lines if "owner/repo#9" in line] == [ts(note)]
    assert k9 in harness.key_sets[-1]
