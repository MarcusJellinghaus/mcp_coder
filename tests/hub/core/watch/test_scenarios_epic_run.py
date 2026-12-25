"""Watch contract scenarios "Epic (epic)": decision events and ``status.md``.

``docs/hub/watch-contract.md``, sections Run folder and Decision events
(WC-100, WC-103, WC-107 to WC-110, WC-114). Setting: ``--epic 40``; epic #40 of section
``mcp_coder`` with the open sub-issues 43 and 44, entries named by their
number; the run folder is the harness's ``log_dir``.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from mcp_coder.hub.core.model import Fact
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.watch.epic_watch import NOTHING_LEFT_HOLD, EpicWatch
from mcp_coder.utils import watch_follow
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.core.watch.epic_helpers import (
    IMPL,
    K43,
    K44,
    LONG,
    MERGED,
    OPEN_PR,
    PLAN_REVIEW,
    PLANNING,
    PR_CREATED,
    QUIET,
    MakeHarness,
    event,
    run_for,
    set_epic,
    set_pr,
    ts,
    write_run_toml,
)
from tests.hub.core.watch.epic_helpers import (
    fixture_make_harness as fixture_make_harness,
)
from tests.hub.core.watch.harness import (
    MCP_CODER,
    OTHER,
    START,
    WatchHarness,
    make_build,
)
from tests.hub.fakes import FakeClock

CREATED = "status-01:created"
AWAITING = "status-01b:analysed-awaiting-blocker"
K9 = (OTHER, 9)

READY_PR_44 = PrHealth(
    44,
    branch="44-x",
    branch_status="linked",
    pr_number=7,
    draft=False,
    mergeable_state="clean",
    ci_status="completed",
    ci_conclusion="success",
    alerts=(),
    alerts_final=True,
    trusted_feedback=False,
)
"""A merge-ready PR #7 of 44."""


def _count(harness: WatchHarness, text: str) -> int:
    """Return how many stdout lines contain ``text``."""
    return sum(text in line for line in harness.out)


def _status(harness: WatchHarness) -> str:
    """Return the run folder's ``status.md`` text."""
    return (harness.options.log_dir / "status.md").read_text(encoding="utf-8")


def _rows(harness: WatchHarness) -> dict[str, list[str]]:
    """Return the ``status.md`` table rows by entry, each as its cells.

    Cells: ``#``, ``entry``, ``status``, ``blockers``, ``PR``, ``rank``,
    ``next``, ``notes``.
    """
    rows: dict[str, list[str]] = {}
    for line in _status(harness).splitlines():
        if not line.startswith("| ") or line.startswith("| # |"):
            continue
        cells = [cell.strip() for cell in line.strip()[1:-1].split("|")]
        rows[cells[1]] = cells
    return rows


def _start(harness: WatchHarness) -> WatchHarness:
    """Start the harness and step until the start gate opened."""
    harness.start()
    harness.wait_for("watching", LONG)
    return harness


def _created_43(make_harness: MakeHarness) -> WatchHarness:
    """Return an unstarted harness: epic with 43 only, 43 at ``status-01``."""
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [CREATED])
    return harness


def test_wc109_analyse_once_while_the_state_holds(make_harness: MakeHarness) -> None:
    harness = _start(_created_43(make_harness))
    harness.wait_for("EVENT: analyse 43", LONG)
    run_for(harness, LONG)

    assert harness.lines() == [
        ts("watching none; 0 builds known"),
        event("analyse 43"),
        QUIET,
    ]


def test_wc109_restart_sends_the_current_state_again(
    make_harness: MakeHarness,
) -> None:
    first = _start(_created_43(make_harness))
    first.wait_for("EVENT: analyse 43", LONG)
    first.stop()

    second = _start(_created_43(make_harness))
    second.wait_for("EVENT: analyse 43", LONG)
    assert _count(second, "EVENT: analyse 43") == 1


def test_wc110_held_member_gets_no_decision_until_released(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [CREATED])
    harness.cache.set_issue(44, [IMPL])
    harness.jenkins.builds = [make_build(2, status="running", issue=44)]
    write_run_toml(harness, 'held = ["43"]\n')
    _start(harness)
    run_for(harness, LONG)

    assert _count(harness, "EVENT: analyse") == 0
    row = _rows(harness)["43"]
    assert (row[6], row[7]) == ("", "held")

    write_run_toml(harness, "")
    harness.wait_for("EVENT: analyse 43", LONG)
    run_for(harness, 10 * timedelta(minutes=1))

    assert _count(harness, "EVENT: analyse 43") == 1
    assert event("analyse 43") in harness.lines()
    row = _rows(harness)["43"]
    assert (row[6], row[7]) == ("analyse", "")


def test_wc110_held_again_then_released_fires_again(
    make_harness: MakeHarness,
) -> None:
    harness = _start(_created_43(make_harness))
    harness.wait_for("EVENT: analyse 43", LONG)
    write_run_toml(harness, 'held = ["43"]\n')
    run_for(harness, 5 * timedelta(minutes=1))
    assert _count(harness, "EVENT: analyse 43") == 1

    write_run_toml(harness, "")
    run_for(harness, 5 * timedelta(minutes=1))
    assert _count(harness, "EVENT: analyse 43") == 2


def test_wc104_run_toml_gone_mid_run_keeps_the_member_held(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [CREATED])
    harness.cache.set_issue(44, [IMPL])
    harness.jenkins.builds = [make_build(2, status="running", issue=44)]
    write_run_toml(harness, 'held = ["43"]\n')
    _start(harness)
    run_for(harness, timedelta(minutes=2))

    (harness.options.log_dir / "run.toml").unlink()
    run_for(harness, LONG)

    assert _count(harness, "EVENT: analyse 43") == 0
    assert _count(harness, "note: run.toml: missing; keeping the last good values") == 1
    assert _rows(harness)["43"][7] == "held"


def test_wc109_final_round_without_an_open_blocker(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [AWAITING], blocked_by_open=0)
    _start(harness)
    run_for(harness, LONG)

    assert [line for line in harness.lines() if "EVENT:" in line] == [
        event("final-round 43")
    ]


def test_wc109_close_blocker_when_every_open_blocker_is_merged(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [AWAITING], blocked_by=[(MCP_CODER, 44, "open")])
    harness.cache.set_issue(44, [MERGED])
    _start(harness)
    run_for(harness, LONG)

    assert [line for line in harness.lines() if "EVENT:" in line] == [
        event("close-blocker 43")
    ]


def test_wc84_merge_once_a_readiness_change_is_no_new_event(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [PR_CREATED])
    set_pr(harness, OPEN_PR)
    _start(harness)
    harness.wait_for("EVENT: merge 43", LONG)
    assert _rows(harness)["43"][4] == "#7 unknown"

    set_pr(
        harness,
        PrHealth(
            43,
            branch="43-x",
            branch_status="linked",
            pr_number=7,
            mergeable_state="behind",
        ),
    )
    end = harness.clock() + LONG
    while "not ready" not in _rows(harness)["43"][4]:
        assert harness.clock() < end, _status(harness)
        harness.advance()
    run_for(harness, 5 * timedelta(minutes=1))

    assert [line for line in harness.lines() if "EVENT: merge" in line] == [
        event("merge 43 PR #7 unknown")
    ]


def test_wc107_outside_blocker_event_once_after_it_is_cached(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    harness.jenkins.builds = [make_build(1, status="running")]
    _start(harness)

    harness.cache.set_issue(43, [IMPL], blocked_by=[(OTHER, 9, "open")])
    end = harness.clock() + LONG
    while not harness.key_sets or K9 not in harness.key_sets[-1]:
        assert harness.clock() < end, harness.key_sets
        harness.advance()
    run_for(harness, 3 * timedelta(minutes=1))
    assert _count(harness, "outside-blocker") == 0
    assert _rows(harness)["owner/repo#9"][7] == "outside (pending)"

    harness.cache.set_issue(9, [], section="other")
    harness.wait_for("EVENT: outside-blocker", LONG)
    run_for(harness, 10 * timedelta(minutes=1))

    assert [line for line in harness.lines() if "owner/repo#9" in line] == [
        event("outside-blocker owner/repo#9 (blocks 43)")
    ]
    assert _rows(harness)["owner/repo#9"][7] == "outside"
    assert harness.exit_code is None


def test_wc107_declined_outside_blocker_gets_no_event(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL], blocked_by=[(OTHER, 9, "open")])
    harness.cache.set_issue(9, [], section="other")
    harness.jenkins.builds = [make_build(1, status="running")]
    write_run_toml(harness, 'declined = ["owner/repo#9"]\n')
    _start(harness)
    run_for(harness, 10 * timedelta(minutes=1))

    assert _count(harness, "outside-blocker") == 0
    assert _rows(harness)["owner/repo#9"][7] == "outside, declined"


def test_wc108_added_blocker_gets_decisions_also_after_its_link_is_gone(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [PLAN_REVIEW], blocked_by=[(OTHER, 9, "open")])
    harness.cache.set_issue(9, [CREATED], section="other")
    write_run_toml(harness, 'added = ["owner/repo#9"]\n')
    _start(harness)
    harness.wait_for("EVENT: analyse owner/repo#9", LONG)

    assert harness.lines() == [
        ts("watching none; 0 builds known"),
        event("analyse owner/repo#9"),
    ]
    harness.cache.set_issue(43, [PLAN_REVIEW])
    run_for(harness, 5 * timedelta(minutes=1))
    harness.cache.set_issue(9, [AWAITING], section="other", blocked_by_open=0)
    harness.wait_for("EVENT: final-round owner/repo#9", LONG)

    assert _count(harness, "outside-blocker") == 0
    assert _rows(harness)["owner/repo#9"][7] == "added"


def test_wc71_nothing_left_once_at_human_labels(make_harness: MakeHarness) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [PLAN_REVIEW])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    _start(harness)
    harness.wait_for("EVENT: nothing-left", LONG)
    run_for(harness, LONG)

    assert [line for line in harness.lines() if "EVENT:" in line] == [
        event("nothing-left 43,44")
    ]


def _nothing_left_since(harness: WatchHarness) -> datetime | None:
    """Return when the epic watch first saw nothing left in the current spell."""
    watch = harness.watch
    assert isinstance(watch, EpicWatch)
    return watch._nothing_left_since  # pylint: disable=protected-access


def _events(harness: WatchHarness) -> list[str]:
    """Return the normalised ``EVENT:`` lines."""
    return [line for line in harness.lines() if "EVENT:" in line]


def test_wc114_no_nothing_left_during_a_label_change(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness, (K43,))
    harness.cache.set_issue(43, [IMPL])
    _start(harness)

    harness.cache.set_issue(43, [])
    end = harness.clock() + LONG
    while _nothing_left_since(harness) is None:
        assert harness.clock() < end, harness.lines()
        harness.advance(timedelta(seconds=5))
    harness.cache.set_issue(43, [PLANNING])
    run_for(harness, LONG)

    assert _count(harness, "nothing-left") == 0, harness.lines()


def test_wc114_no_nothing_left_while_a_closed_blockers_count_lags(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [AWAITING], blocked_by=[(MCP_CODER, 44, "open")])
    harness.cache.set_issue(44, [IMPL])
    _start(harness)

    harness.cache.set_issue(
        43, [AWAITING], blocked_by=[(MCP_CODER, 44, "closed")], blocked_by_open=1
    )
    harness.cache.set_issue(44, [IMPL], state="closed")
    harness.wait_for("EVENT: done 44", LONG)
    assert _nothing_left_since(harness) is not None  # the race read was seen
    harness.cache.set_issue(
        43, [AWAITING], blocked_by=[(MCP_CODER, 44, "closed")], blocked_by_open=0
    )
    harness.wait_for("EVENT: final-round 43", LONG)
    run_for(harness, LONG)

    events = _events(harness)
    assert event("final-round 43") in events
    assert not any("nothing-left" in line for line in events), events


def test_wc114_nothing_left_waits_for_the_hold_and_a_newer_read(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [PLAN_REVIEW])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    harness.cache.clock = FakeClock(START)  # every read stamped START: none newer
    _start(harness)
    first = _nothing_left_since(harness)
    assert first is not None

    run_for(harness, 5 * timedelta(minutes=1))
    assert _count(harness, "nothing-left") == 0, harness.lines()

    harness.cache.clock = harness.clock
    harness.wait_for("EVENT: nothing-left", LONG)

    assert harness.clock() - first >= NOTHING_LEFT_HOLD
    assert _events(harness) == [event("nothing-left 43,44")]


def test_wc114_read_error_after_nothing_left_sends_it_once(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [PLAN_REVIEW])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    _start(harness)
    harness.wait_for("EVENT: nothing-left", LONG)

    harness.cache.failed_repos.add("mcp_coder")
    harness.wait_for("GitHub check failed", LONG)
    harness.cache.failed_repos.clear()
    harness.wait_for("GitHub check works again", LONG)
    run_for(harness, LONG)

    assert _count(harness, "nothing-left") == 1, harness.lines()


def test_wc114_new_member_list_after_nothing_left_waits_for_a_newer_read(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [PLAN_REVIEW])
    harness.cache.set_issue(44, [PLAN_REVIEW])
    _start(harness)
    harness.wait_for("EVENT: nothing-left", LONG)
    first = _nothing_left_since(harness)

    harness.cache.clock = FakeClock(harness.clock())  # no read newer than now
    harness.cache.set_issue(44, [PLAN_REVIEW], state="closed")
    end = harness.clock() + LONG
    while _nothing_left_since(harness) == first:
        assert harness.clock() < end, harness.lines()
        harness.advance()
    changed = _nothing_left_since(harness)
    assert changed is not None
    run_for(harness, 5 * timedelta(minutes=1))
    assert _events(harness) == [event("nothing-left 43,44")]

    harness.cache.clock = harness.clock
    end = harness.clock() + LONG
    while _events(harness)[-1] != event("nothing-left 43"):
        assert harness.clock() < end, harness.lines()
        harness.advance()

    assert harness.clock() - changed >= NOTHING_LEFT_HOLD
    assert _events(harness)[-1] == event("nothing-left 43")


def test_wc100_jenkins_down_at_start_still_gives_decisions_and_status(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [CREATED])
    harness.cache.set_issue(44, [IMPL], state="closed")
    harness.jenkins.error = "down"
    harness.start()
    harness.wait_for("EVENT: analyse 43", LONG)

    assert _rows(harness)["43"][6] == "analyse"
    assert not any("watching" in line for line in harness.out if QUIET not in line)
    assert all(watch_follow.EVENT.match(text) for text in harness.out), harness.out

    run_for(harness, timedelta(minutes=60), 5 * timedelta(minutes=1))
    harness.jenkins.error = None
    harness.wait_for("watching", LONG)
    run_for(harness, 5 * timedelta(minutes=1))

    assert [line for line in harness.lines() if line != QUIET] == [
        ts("Jenkins error: down"),
        ts("EVENT: analyse 43"),
        ts("jenkins-down: down"),
        ts("jenkins-back"),
        ts("watching none; 0 builds known"),
    ]


def test_wc103_status_file_follows_labels_and_run_toml(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    set_epic(harness)
    harness.cache.set_issue(43, [CREATED])
    harness.cache.set_issue(44, [PR_CREATED])
    harness.pr_health.result = SourceResult(
        facts={K44: Fact(READY_PR_44, harness.clock())}
    )
    write_run_toml(harness, 'held = ["44"]\n')
    _start(harness)
    harness.wait_for("EVENT: analyse 43", LONG)

    assert _status(harness).splitlines()[:3] == ["# Epic run 40", "", "merge: config"]
    rows = _rows(harness)
    assert rows["43"][:3] == ["1", "43", CREATED]
    assert rows["43"][6:] == ["analyse", ""]
    assert rows["44"][:3] == ["2", "44", PR_CREATED]
    assert rows["44"][4:] == ["#7 ready", "", "", "held"]
    assert _count(harness, "EVENT: merge") == 0

    path = harness.options.log_dir / "status.md"
    os.utime(path, ns=(1_000_000_000, 1_000_000_000))
    run_for(harness, 5 * timedelta(minutes=1))
    assert path.stat().st_mtime_ns == 1_000_000_000

    write_run_toml(harness, "merge = true\n")
    harness.wait_for("EVENT: merge 44", LONG)

    assert event("merge 44 PR #7 ready") in harness.lines()
    assert _status(harness).splitlines()[2] == "merge: on"
    assert _rows(harness)["44"][6:] == ["merge", ""]
    assert not (harness.options.log_dir / "status.md.tmp").exists()
