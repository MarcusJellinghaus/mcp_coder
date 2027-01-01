"""Watch contract scenarios "List (issues)" (``docs/hub/watch-contract.md``).

WC-63 and WC-70 (argument and config errors before the engine starts) are
the CLI's (``tests/cli/commands/test_watch.py``); WC-69 here covers the
engine side of the already resolved entries.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.model import Fact
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.watch.options import Entry, WatchOptions
from mcp_coder.jenkins_operations.models import ExecutorSummary
from mcp_coder.workflows.pr_health.assess import PrHealth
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

E43 = Entry("43", (MCP_CODER, 43))
E12 = Entry("owner/repo#12", (OTHER, 12))
BOTH = (E43, E12)

PLANNING = "status-03:planning"
PLAN_REVIEW = "status-04:plan-review"
REVIEW = "status-07:code-review"
PLAN_READY = "status-05:plan-ready"
IMPL = "status-06:implementing"
READY_PR = "status-08:ready-pr"
PR_CREATED = "status-10:pr-created"
MERGED = "status-99:merged"
LISTED = "; listed HH:MM:SS"
WAITING_IDLE = "waiting: nothing running or queued"
SINCE_START = waiting_since(START)
LONG = timedelta(minutes=30)

OPEN_PR = PrHealth(12, branch="12-x", branch_status="linked", pr_number=7)
NO_PR = PrHealth(12, branch="12-x", branch_status="linked")
AMBIGUOUS = PrHealth(12, branch_status="ambiguous")


def ts(text: str) -> str:
    """Return ``text`` with the contract's time-stamp placeholder."""
    return f"[HH:MM:SS] {text}"


def line43(status: str, number: int = 1, step: str = "implement") -> str:
    """Return the build line (without time stamp) of ``mcp_coder - #43``."""
    return f"{status:<8} #{number}  mcp_coder - #43 - {step} - #{number}"


def line12(status: str, number: int = 2, step: str = "implement") -> str:
    """Return the build line (without time stamp) of ``other - #12``."""
    return f"{status:<8} #{number}  other - #12 - {step} - #{number}"


def build12(number: int = 2, **build: Any) -> Any:
    """Return a build of issue 12 of section ``other``."""
    return make_build(number, issue=12, repo="other", **build)


def saved_name(log_dir: Path, issue: int, number: int) -> str:
    """Return a saved log's normalised path."""
    name = f"jenkins_log_{issue}_implement_{number}"
    return f"{log_dir / name}_<YYYY-MM-DD_HH-MM-SS>.txt"


def empty_block(log_dir: Path, number: int, issue: int) -> str:
    """Return the ``log:`` header of a saved empty log (an unscripted download)."""
    return (
        f"  log: {saved_name(log_dir, issue, number)} (0 lines; no command section, "
        "whole log scanned; error 0, decision 0, warning 0)"
    )


@pytest.fixture(name="make_harness")
def fixture_make_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MakeHarness]:
    """Return a factory of mode-``issues`` harnesses (Launch bot on); stop them after."""
    made: list[WatchHarness] = []

    def make(**overrides: Any) -> WatchHarness:
        options = WatchOptions(mode="issues", entries=BOTH, log_dir=tmp_path / "logs")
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


def set_pr(harness: WatchHarness, health: PrHealth) -> None:
    """Script the PR fact of #12."""
    harness.pr_health.result = SourceResult(
        facts={E12.key: Fact(health, harness.clock())}
    )


def start_pr_created(make_harness: MakeHarness) -> WatchHarness:
    """Start watching ``owner/repo#12`` at ``status-10`` with its PR #7 open."""
    harness = make_harness(entries=(E12,))
    harness.cache.set_issue(12, [PR_CREATED], section="other")
    set_pr(harness, OPEN_PR)
    harness.start()
    assert harness.lines() == PR_CREATED_START
    return harness


PR_CREATED_START = [
    ts(f"owner/repo#12 label: {PR_CREATED}"),
    ts("owner/repo#12 PR created"),
    ts("watching owner/repo#12; 0 builds known"),
]


def test_wc49_log_label_then_read_names_the_entry(make_harness: MakeHarness) -> None:
    harness = make_harness()
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [PLANNING], section="other")
    harness.jenkins.builds = [
        make_build(1, status="running", minutes_ago=20),
        build12(status="running", step="create-plan", minutes_ago=10),
    ]
    harness.start()
    harness.jenkins.finish(
        2,
        "success",
        harness.clock(),
        f"Successfully updated issue #12 label: {PLANNING} → {PLAN_REVIEW}\n",
    )
    harness.cache.set_issue(12, [PLAN_REVIEW], section="other")

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(line43("running")),
        ts(line12("running", step="create-plan")),
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {PLANNING}"),
        ts("watching 43,owner/repo#12; 2 builds known"),
        ts(line12("success", step="create-plan")),
        f"  label: {PLANNING} → {PLAN_REVIEW}",
        ts("owner/repo#12 next: /plan_review_supervisor"),
        ts(f"RESULT: your-turn owner/repo#12 {PLAN_REVIEW}{LISTED}"),
    ]


def test_wc50_failing_builds_of_one_snapshot_name_each_entry_once(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.jenkins.builds = [
        make_build(1, status="running", minutes_ago=20),
        build12(status="running", minutes_ago=10),
        make_build(3, status="running", minutes_ago=5),
        make_build(5, status="running", issue=44, minutes_ago=4),
    ]
    harness.start()
    harness.jenkins.finish(1, "failure", harness.clock())
    harness.jenkins.finish(2, "unstable", harness.clock())
    harness.jenkins.finish(3, "failure", harness.clock())
    harness.jenkins.finish(5, "failure", harness.clock())

    assert harness.run(LONG) == 0
    lines = harness.lines()
    log_dir = harness.options.log_dir
    assert lines[:6] == [
        ts(line43("running")),
        ts(line12("running")),
        ts(line43("running", 3)),
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts("watching 43,owner/repo#12; 3 builds known"),
    ]
    assert ts(line43("failure")) in lines
    assert ts(line12("unstable")) in lines
    assert any(x.startswith(f"  log: {saved_name(log_dir, 43, 1)} (") for x in lines)
    assert any(x.startswith(f"  log: {saved_name(log_dir, 12, 2)} (") for x in lines)
    assert not any("#44" in x for x in lines)
    assert lines[-1] == ts(f"RESULT: problem 43,owner/repo#12{LISTED}")


def test_wc51_quiet_log_is_stalled_for_its_entry(make_harness: MakeHarness) -> None:
    harness = make_harness()
    harness.cache.set_issue(43, [READY_PR])
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.jenkins.builds = [build12(status="running")]
    harness.jenkins.progress[(JOB, 2)] = ("step 1\n", 7)
    harness.start()

    assert harness.run(timedelta(minutes=70)) == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == [
        ts(line12("running")),
        ts(f"43 label: {READY_PR}"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts("watching 43,owner/repo#12; 1 builds known"),
        ts(f"43 {WAITING_IDLE}{SINCE_START}"),
        ts(f"no new log output for 60 min: {line12('running')}"),
        f"  log: {saved_name(log_dir, 12, 2)} (last 20 lines, not scanned)",
        ts(f"RESULT: stalled owner/repo#12{LISTED}"),
    ]


def test_wc52_closed_issue_is_done(make_harness: MakeHarness) -> None:
    harness = make_harness(entries=(E43,))
    harness.cache.set_issue(43, [IMPL], state="closed")

    harness.start()

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts(f"RESULT: done 43 closed{LISTED}"),
    ]


def test_wc53_no_label_result_while_the_entry_build_runs(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(43, [IMPL], state="closed")
    harness.cache.set_issue(12, [IMPL], section="other", state="closed")
    harness.jenkins.builds = [make_build(1, status="running")]

    harness.start()

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(line43("running")),
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts(f"RESULT: done owner/repo#12 closed{LISTED}"),
    ]


def test_wc54_each_entry_has_its_own_timer(make_harness: MakeHarness) -> None:
    harness = make_harness(idle=timedelta(minutes=3))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.jenkins.builds = [make_build(1, status="running")]
    harness.start()

    size = 0
    while harness.exit_code is None:  # 43's log keeps growing
        assert harness.clock() - START < LONG
        size += 1
        harness.jenkins.progress[(JOB, 1)] = ("more\n", size)
        harness.advance()

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(line43("running")),
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts("watching 43,owner/repo#12; 1 builds known"),
        ts(
            f"RESULT: stuck owner/repo#12 {IMPL} "
            f"(no build running, label is stuck){LISTED}"
        ),
    ]


def test_wc55_pr_created_holds_and_never_times_out(make_harness: MakeHarness) -> None:
    harness = start_pr_created(make_harness)
    for _ in range(30):
        harness.advance()
    assert harness.exit_code is None
    harness.cache.set_issue(12, [MERGED], section="other")

    assert harness.run(LONG) == 0
    assert harness.lines() == PR_CREATED_START + [
        ts(f"owner/repo#12 label: {MERGED}"),
        ts(f"RESULT: done owner/repo#12 {MERGED}{LISTED}"),
    ]


@pytest.mark.parametrize(
    ("health", "reason"),
    [(NO_PR, "no open PR"), (AMBIGUOUS, "PR lookup ambiguous")],
    ids=["wc56-wc57-no-open-pr", "wc58-ambiguous"],
)
def test_wc56_wc57_wc58_pr_reason_is_your_turn(
    make_harness: MakeHarness, health: PrHealth, reason: str
) -> None:
    harness = start_pr_created(make_harness)
    set_pr(harness, health)

    assert harness.run(LONG) == 0
    assert harness.lines() == PR_CREATED_START + [
        ts(f"RESULT: your-turn owner/repo#12 {PR_CREATED} ({reason}){LISTED}"),
    ]


def test_wc59_pr_check_failure_then_recovery(make_harness: MakeHarness) -> None:
    harness = start_pr_created(make_harness)
    harness.pr_health.result = RuntimeError("API rate limit exceeded")
    harness.wait_for("GitHub check failed", LONG)
    set_pr(harness, NO_PR)

    assert harness.run(LONG) == 0
    assert harness.lines() == PR_CREATED_START + [
        ts("GitHub check failed: API rate limit exceeded; watching the builds only"),
        ts("GitHub check works again"),
        ts(f"RESULT: your-turn owner/repo#12 {PR_CREATED} (no open PR){LISTED}"),
    ]


def test_wc60_waiting_pickup_entries_do_not_hold_idle(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(idle=timedelta(minutes=5))
    harness.cache.set_issue(43, [READY_PR])
    harness.cache.set_issue(12, [PLAN_READY], section="other")
    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"43 label: {READY_PR}"),
        ts(f"owner/repo#12 label: {PLAN_READY}"),
        ts("watching 43,owner/repo#12; 0 builds known"),
        ts(f"43 {WAITING_IDLE}{SINCE_START}"),
        ts(f"owner/repo#12 {WAITING_IDLE}{SINCE_START}"),
        ts(f"RESULT: idle{LISTED}"),
    ]
    assert harness.clock() - START == timedelta(minutes=5)


def test_wc60_pr_created_entry_holds_idle(make_harness: MakeHarness) -> None:
    harness = make_harness(idle=timedelta(minutes=5))
    harness.cache.set_issue(43, [READY_PR])
    harness.cache.set_issue(12, [PR_CREATED], section="other")
    set_pr(harness, OPEN_PR)
    harness.start()
    for _ in range(10):
        harness.advance()

    assert harness.exit_code is None


def test_wc61_heartbeat_names_no_entry(make_harness: MakeHarness) -> None:
    harness = make_harness(report=timedelta(minutes=120))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [PR_CREATED], section="other")
    set_pr(harness, OPEN_PR)
    harness.jenkins.builds = [make_build(1, status="running")]
    harness.start()

    size = 0
    while harness.exit_code is None:  # 43's log keeps growing
        assert harness.clock() - START < timedelta(minutes=130)
        size += 1
        harness.jenkins.progress[(JOB, 1)] = ("more\n", size)
        harness.advance(5 * MINUTE)

    assert harness.exit_code == 0
    assert harness.lines() == [
        ts(line43("running")),
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {PR_CREATED}"),
        ts("owner/repo#12 PR created"),
        ts("watching 43,owner/repo#12; 1 builds known"),
        ts(f"still {line43('running')}"),
        ts(f"RESULT: heartbeat{LISTED}"),
    ]
    assert harness.clock() - START == timedelta(minutes=120)


def test_wc62_since_names_the_unresolved_entries(make_harness: MakeHarness) -> None:
    harness = make_harness(since=120.0)
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.jenkins.builds = [
        make_build(1, status="failure", minutes_ago=15, minutes=5),
        build12(status="failure", minutes_ago=40, minutes=10),
    ]

    harness.start()

    assert harness.exit_code == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == [
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts(f"unresolved 43: {JOB} #1 failure"),
        empty_block(log_dir, 1, 43),
        ts(f"unresolved owner/repo#12: {JOB} #2 failure"),
        empty_block(log_dir, 2, 12),
        ts(f"RESULT: unresolved 43,owner/repo#12{LISTED}"),
    ]


E77 = Entry("owner/repo#77", (OTHER, 77))


def test_wc64_entry_not_in_the_issue_cache_exits_2(make_harness: MakeHarness) -> None:
    harness = make_harness(entries=(E43, E77))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [IMPL], section="other")

    harness.start()

    assert harness.exit_code == 2
    assert harness.lines() == [ts(f"43 label: {IMPL}")]
    assert harness.err == ["owner/repo#77: not in the issue cache"]


def test_wc65_not_in_cache_check_waits_for_a_successful_poll(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(entries=(E43, E77))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.error = "down"
    harness.start()
    assert harness.exit_code is None
    harness.cache.error = None

    assert harness.run(LONG) == 2
    assert harness.lines() == [
        ts("GitHub check failed: down; watching the builds only"),
        ts("watching 43,owner/repo#77; 0 builds known"),
        ts("GitHub check works again"),
        ts(f"43 label: {IMPL}"),
    ]
    assert harness.err == ["owner/repo#77: not in the issue cache"]


def test_wc66_failed_repo_read_watches_the_builds_only(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(idle=timedelta(minutes=5))
    harness.cache.set_issue(43, [READY_PR])
    harness.cache.failed_repos.add("other")
    harness.start()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"43 label: {READY_PR}"),
        ts(
            "GitHub check failed: other: issue cache build failed; "
            "watching the builds only"
        ),
        ts("watching 43,owner/repo#12; 0 builds known"),
        ts(f"43 {WAITING_IDLE}{SINCE_START}"),
        ts(f"RESULT: idle{LISTED}"),
    ]
    assert harness.err == []


def test_wc66_label_read_before_the_failure_does_not_hold_idle(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness(idle=timedelta(minutes=5))
    harness.cache.set_issue(43, [READY_PR])
    harness.cache.set_issue(12, [PR_CREATED], section="other")
    set_pr(harness, OPEN_PR)
    harness.start()
    harness.cache.failed_repos.add("other")

    assert harness.run(LONG) == 0
    lines = harness.lines()
    assert (
        lines.count(
            ts(
                "GitHub check failed: other: issue cache build failed; "
                "watching the builds only"
            )
        )
        == 1
    )
    assert lines[-1] == ts(f"RESULT: idle{LISTED}")
    assert harness.err == []


def test_wc67_builds_of_no_entry_print_nothing(make_harness: MakeHarness) -> None:
    harness = make_harness(entries=(E43,), idle=timedelta(minutes=5))
    harness.cache.set_issue(43, [READY_PR])
    harness.jenkins.summary = ExecutorSummary(1, 2, 0)
    harness.jenkins.builds = [make_build(5, status="running", issue=44)]
    harness.start()
    harness.jenkins.finish(5, "failure", harness.clock())
    harness.jenkins.summary = ExecutorSummary(0, 2, 0)

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(f"43 label: {READY_PR}"),
        ts("watching 43; 0 builds known"),
        ts(f"43 {WAITING_IDLE}{SINCE_START}"),
        ts(f"RESULT: idle{LISTED}"),
    ]
    assert not harness.options.log_dir.exists()


def test_wc68_start_check_result_waits_for_the_issue_read(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [IMPL], section="other")
    harness.jenkins.builds = [
        make_build(1, status="failure", minutes_ago=40),
        build12(status="success", minutes_ago=30),
    ]

    harness.start()

    assert harness.exit_code == 0
    log_dir = harness.options.log_dir
    assert harness.lines() == [
        ts(f"newest {line43('failure')}"),
        empty_block(log_dir, 1, 43),
        ts(f"newest {line12('success')}"),
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {IMPL}"),
        ts(f"RESULT: problem 43{LISTED}"),
    ]
    assert len(list(log_dir.iterdir())) == 1


def test_wc69_entries_keep_their_spelling(make_harness: MakeHarness) -> None:
    spelled = Entry("Owner/Repo#12", (OTHER, 12))
    harness = make_harness(entries=(E43, spelled))
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [IMPL], section="other")

    harness.start()

    assert harness.run(LONG) == 0
    lines = harness.lines()
    assert lines[:3] == [
        ts(f"43 label: {IMPL}"),
        ts(f"Owner/Repo#12 label: {IMPL}"),
        ts("watching 43,Owner/Repo#12; 0 builds known"),
    ]
    assert lines[-1].startswith(ts("RESULT: stuck 43,Owner/Repo#12 "))


def test_wc116_no_stuck_or_waiting_on_an_old_build_list(
    make_harness: MakeHarness,
) -> None:
    harness = make_harness()
    harness.cache.set_issue(43, [IMPL])
    harness.cache.set_issue(12, [READY_PR], section="other")
    harness.jenkins.builds = [make_build(1, status="running")]
    harness.start()
    harness.freeze_list()
    harness.advance(3 * MINUTE)
    harness.cache.set_issue(43, [REVIEW])
    harness.cache.set_issue(12, [PLAN_READY], section="other")
    for _ in range(10):
        harness.advance()
    assert harness.exit_code is None
    assert not [x for x in harness.lines() if "waiting:" in x or "stuck" in x]
    harness.thaw_list()

    assert harness.run(LONG) == 0
    assert harness.lines() == [
        ts(line43("running")),
        ts(f"43 label: {IMPL}"),
        ts(f"owner/repo#12 label: {READY_PR}"),
        ts("watching 43,owner/repo#12; 1 builds known"),
        ts(f"43 label: {REVIEW}"),
        ts(f"owner/repo#12 label: {PLAN_READY}"),
        ts("Jenkins build list is old: listed HH:MM:SS"),
        ts("Jenkins build list is fresh again: listed HH:MM:SS"),
        ts(
            f"RESULT: stuck 43 {REVIEW} "
            f"(build #1 implement still running, label already {REVIEW}){LISTED}"
        ),
    ]
