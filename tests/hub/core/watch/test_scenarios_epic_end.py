"""Watch contract scenarios "Epic (epic)" (``docs/hub/watch-contract.md``): the end.

How an epic watch ends and its special cases. Setting: ``--epic 40``; epic #40
of section ``mcp_coder`` with the open sub-issues 43 and 44, entries named by
their number. Every test checks that each key set the watch asks for holds the
epic's key.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.watch.options import Entry
from mcp_coder.utils import watch_follow
from tests.hub.core.watch.epic_helpers import (
    IMPL,
    K12,
    K43,
    LISTED,
    LONG,
    MERGED,
    NO_PR,
    OPEN_PR,
    PLAN_REVIEW,
    PR_CREATED,
    QUIET,
    MakeHarness,
    event,
    line43,
    run_for,
    saved_name,
    set_epic,
    set_pr,
    ts,
)
from tests.hub.core.watch.epic_helpers import (
    fixture_make_harness as fixture_make_harness,
)
from tests.hub.core.watch.harness import MINUTE, WatchHarness, make_build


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
