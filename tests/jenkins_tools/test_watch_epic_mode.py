"""Unit tests for the watcher's epic mode (--epic; client, reads and clock faked)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo, JenkinsClient, JenkinsError
from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools import watch_epic, watch_output
from mcp_coder.jenkins_tools.watch_issues import Entry, Repo, WatchList
from mcp_coder.jenkins_tools.watch_labels import IssueReads, issue_read
from tests.jenkins_tools.test_watch import FakeClock, client_listing, growing_log
from tests.jenkins_tools.test_watch_list import BUILD_END, WAITING, list_clock, owned

HOME = "owner/repo"
PREFIX = "mcp_coder"
EPIC = 1
IMPL = "status-06:implementing"
HUMAN = "status-04:plan-review"
PICKUP = "status-08:ready-pr"
OTHER_PICKUP = "status-02:awaiting-planning"


class Stop(Exception):
    """Raised by the fake sleep to end a watch that would go on."""


def stopping(clock: FakeClock, polls: int) -> Callable[[float], None]:
    """Sleep that advances the clock and raises Stop instead of the poll after ``polls``."""
    calls: list[float] = []

    def sleep(seconds: float) -> None:
        if len(calls) >= polls:
            raise Stop
        calls.append(seconds)
        clock.sleep(seconds)

    return sleep


def raw(number: int, *labels: str, **fields: Any) -> dict[str, Any]:
    """A raw cached issue, open, updated after the builds ended."""
    return {
        "number": number,
        "labels": list(labels),
        "state": "open",
        "updated_at": BUILD_END.isoformat(),
        **fields,
    }


def refs(*numbers: int) -> list[dict[str, Any]]:
    """The epic's ``sub_issues`` refs to open issues of its repo."""
    return [{"repo_full_name": HOME, "number": n, "state": "open"} for n in numbers]


def cache(*subs: tuple[int, str]) -> list[dict[str, Any]]:
    """The cached epic with sub-issues ``(number, label)``, and those sub-issues."""
    numbers = [n for n, _ in subs]
    return [raw(EPIC, sub_issues=refs(*numbers)), *(raw(n, label) for n, label in subs)]


def sub(issue_number: int, number: int, status: str) -> BuildInfo:
    return owned(PREFIX, issue_number, number, status)


class EpicReads:
    """The epic repo's read: ``caches`` in turn, then the last forever; sets repo.last.

    Each read appends "read <seconds>" to ``log``.
    """

    def __init__(
        self, clock: FakeClock, caches: list[list[dict[str, Any]]], log: list[str]
    ) -> None:
        self.clock = clock
        self.caches = list(caches)
        self.log = log
        self.repo: Repo | None = None

    def __call__(self) -> dict[int, Any]:
        assert self.repo is not None
        self.log.append(f"read {self.clock.now:g}")
        cached = self.caches.pop(0) if len(self.caches) > 1 else self.caches[0]
        read_at = self.clock.utc()
        by_number = {issue["number"]: issue for issue in cached}
        asked = [*self.repo.always, *(e.issue for e in self.repo.entries)]
        reads = {
            n: issue_read(by_number[n], read_at) if n in by_number else None
            for n in dict.fromkeys(asked)
        }
        self.repo.last = IssueReads(reads, list(cached), read_at)
        return reads


def run_epic(
    client: MagicMock,
    tmp_path: Path,
    clock: FakeClock,
    caches: list[list[dict[str, Any]]],
    polls: int = 10,
    idle: float = 20,
    stall: float = 600,
    report: float = 600,
    prefix: str | None = PREFIX,
    watch_only: bool = False,
    since: float | None = None,
    log: list[str] | None = None,
    watched: list[Entry] | None = None,
    waiting: Callable[[JenkinsClient], bool] | None = None,
) -> tuple[str | None, watch_epic.Epic]:
    """Run an epic watch; the result, None when the watch went on until Stop.

    ``log`` collects the reads; ``watched`` is the watch list's entries;
    ``waiting`` is the repo's executor-wait check.
    """
    reads = EpicReads(clock, caches, log if log is not None else [])
    repo = Repo(HOME, reads, waiting, [], always=[EPIC])
    reads.repo = repo
    epic = watch_epic.Epic(EPIC, repo, prefix, {})
    entries: list[Entry] = watched if watched is not None else []
    options = watch_output.Options(
        job="Windows-Agents/Executor",
        pattern=None,
        limit=30,
        interval=60,
        idle=idle,
        stall=stall,
        report=report,
        log_dir=tmp_path / "logs",
        watch_only=watch_only,
        since=since,
    )
    try:
        result: str | None = jenkins_watch.watch(
            client,
            options,
            sleep=stopping(clock, polls),
            now=clock.time,
            utcnow=clock.utc,
            issues=WatchList(entries, [repo]),
            epic=epic,
        )
    except Stop:
        result = None
    return result, epic


def lines_with(out: str, text: str) -> list[str]:
    return [line.split("] ", 1)[1] for line in out.splitlines() if text in line]


def job_client(builds: list[BuildInfo], job_listings: list[Any]) -> MagicMock:
    """Client listing ``builds`` for the epic pattern; the executor job's own
    listing (name_pattern None) returns ``job_listings`` in turn, raising an
    exception item, then the last forever."""
    client = MagicMock(spec=JenkinsClient)
    queue = list(job_listings)

    def listing(**kwargs: Any) -> list[BuildInfo]:
        if kwargs["name_pattern"] is not None:
            return builds
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return list(item)

    client.get_recent_builds.side_effect = listing
    client.get_console_output.return_value = ""
    return client


JOB_BUILDS = [sub(90, 7, "running"), sub(91, 8, "running"), sub(92, 9, "success")]


def test_your_turn_is_an_event_once_and_the_watch_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    working, human = cache((10, IMPL)), cache((10, HUMAN))
    result, epic = run_epic(
        client_listing([]), tmp_path, clock, [working, human], polls=14
    )
    assert result is None
    out = capsys.readouterr().out
    events = lines_with(out, "EVENT:")
    assert len(events) == 1
    assert events[0].startswith(f"EVENT: your-turn 10 {HUMAN}; listed ")
    lines = out.splitlines()
    index = next(i for i, line in enumerate(lines) if "EVENT:" in line)
    assert lines[index - 1].endswith("10 next: /plan_review_supervisor")
    assert len(lines_with(out, "next:")) == 1
    assert "RESULT:" not in out
    assert not epic.repo.entries  # left after its your-turn


def test_a_new_failing_build_gives_a_second_problem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    client = client_listing(
        [sub(10, 1, "running")],
        [sub(10, 1, "failure")],
        [sub(10, 2, "running"), sub(10, 1, "failure")],
        [sub(10, 2, "failure"), sub(10, 1, "failure")],
    )
    result, _ = run_epic(client, tmp_path, clock, [cache((10, IMPL))], polls=6)
    assert result is None
    out = capsys.readouterr().out
    assert len(lines_with(out, "EVENT: problem 10; listed ")) == 2
    assert "RESULT:" not in out


def test_problems_of_two_entries_in_one_poll_are_two_events(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    client = client_listing(
        [sub(10, 1, "running"), sub(11, 2, "running")],
        [sub(10, 1, "failure"), sub(11, 2, "unstable")],
    )
    run_epic(client, tmp_path, clock, [cache((10, IMPL), (11, IMPL))], polls=1)
    events = lines_with(capsys.readouterr().out, "EVENT:")
    assert [e.split("; listed ")[0] for e in events] == [
        "EVENT: problem 10",
        "EVENT: problem 11",
    ]


def test_two_stalled_builds_are_two_events_each_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    client = client_listing([sub(10, 1, "running"), sub(11, 2, "running")])
    result, _ = run_epic(
        client, tmp_path, clock, [cache((10, IMPL), (11, IMPL))], polls=25, stall=10
    )
    assert result is None
    out = capsys.readouterr().out
    assert len(lines_with(out, "EVENT: stalled 10; listed ")) == 1
    assert len(lines_with(out, "EVENT: stalled 11; listed ")) == 1
    assert len(lines_with(out, "no new log output")) == 2


def test_heartbeat_once_per_report_interval_from_the_build_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()  # 6 min after the build started
    client = client_listing([sub(10, 1, "running")])
    client.get_console_output.side_effect = growing_log()
    result, _ = run_epic(
        client, tmp_path, clock, [cache((10, IMPL))], polls=10, report=5
    )
    assert result is None
    out = capsys.readouterr().out
    # Build minutes 6..16: intervals 1 (at once), 2 (minute 10) and 3 (minute 15).
    assert len(lines_with(out, "EVENT: heartbeat 10; listed ")) == 3
    assert len(lines_with(out, "still ")) == 3
    assert "RESULT:" not in out


def test_waiting_once_per_wait_with_both_running_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    waits, other = cache((10, PICKUP)), cache((10, OTHER_PICKUP))
    client = job_client([], [JOB_BUILDS])
    # Reads: start, 2, 4, 6 min at PICKUP; 8 min the other label; from 10 min
    # PICKUP again: a new wait.
    result, _ = run_epic(
        client, tmp_path, clock, [waits] * 4 + [other, waits], polls=17, idle=5
    )
    assert result is None
    out = capsys.readouterr().out
    expected = (
        f"EVENT: waiting 10 {PICKUP} ({WAITING}; running builds: epic 0, "
        "executor job 2); listed "
    )
    events = lines_with(out, "EVENT:")
    assert len(events) == 2
    assert all(e.startswith(expected) for e in events)
    job_calls = [
        c
        for c in client.get_recent_builds.call_args_list
        if c.kwargs["name_pattern"] is None
    ]
    assert len(job_calls) == 2
    assert "RESULT:" not in out


def test_failed_job_listing_skips_waiting_and_the_poll_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    start = cache((10, PICKUP), (11, IMPL))
    later = cache((10, PICKUP), (11, HUMAN))
    client = job_client([], [JenkinsError("down"), JOB_BUILDS])
    # Waiting is due at the 6-min read, where 11 turns human; it fails there.
    result, _ = run_epic(
        client, tmp_path, clock, [start] * 3 + [later], polls=10, idle=5
    )
    assert result is None
    out = capsys.readouterr().out
    assert "Jenkins error" not in out
    events = lines_with(out, "EVENT:")
    names = [e.split(" ", 3)[1] + " " + e.split(" ", 3)[2] for e in events]
    assert names.index("your-turn 11") < names.index("waiting 10")
    assert names.count("waiting 10") == 1


def test_job_listing_failing_for_long_is_no_jenkins_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    client = job_client([], [JenkinsError("down")])
    result, _ = run_epic(
        client, tmp_path, clock, [cache((10, PICKUP))], polls=20, idle=1
    )
    assert result is None
    out = capsys.readouterr().out
    assert "EVENT: waiting" not in out
    assert "Jenkins error" not in out
    assert "RESULT:" not in out


def test_no_idle_or_unwatched_result_in_epic_mode(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    # No section: the entry is watched by its labels only; it then leaves the
    # cache (still a sub-issue), which in list mode would be unwatched.
    gone = [raw(EPIC, sub_issues=refs(10))]
    result, _ = run_epic(
        client_listing([]),
        tmp_path,
        clock,
        [cache((10, IMPL)), gone],
        polls=10,
        idle=1,
        report=1,
        prefix=None,
    )
    assert result is None
    out = capsys.readouterr().out
    assert "note: 10: no [coordinator.repos.*] section" in out
    assert "RESULT:" not in out


def test_jenkins_error_still_ends_the_epic_watch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    client = client_listing([])
    calls: list[int] = []

    def listing(**_: Any) -> list[BuildInfo]:
        calls.append(1)
        if len(calls) > 1:
            raise JenkinsError("down")
        return []

    client.get_recent_builds.side_effect = listing
    result, _ = run_epic(client, tmp_path, clock, [cache((10, IMPL))], polls=20)
    assert result == "jenkins-error"
    assert lines_with(capsys.readouterr().out, "RESULT:")[-1].startswith(
        "RESULT: jenkins-error"
    )


def pattern_client(builds: list[BuildInfo]) -> MagicMock:
    """Client listing the ``builds`` its name pattern matches (all for None)."""
    client = MagicMock(spec=JenkinsClient)

    def listing(**kwargs: Any) -> list[BuildInfo]:
        pattern = kwargs["name_pattern"]
        return [b for b in builds if pattern is None or pattern.search(b.display_name)]

    client.get_recent_builds.side_effect = listing
    client.get_console_output.return_value = ""
    return client


def labels_of(out: str) -> list[str]:
    return lines_with(out, " label: ")


@pytest.mark.parametrize("watch_only", [False, True])
@pytest.mark.parametrize("subs", [[(10, IMPL)], []])
def test_repos_are_read_before_the_first_listing(
    tmp_path: Path, watch_only: bool, subs: list[tuple[int, str]]
) -> None:
    clock = list_clock()
    log: list[str] = []
    client = client_listing([])

    def listing(**_: Any) -> list[BuildInfo]:
        log.append("list")
        return []

    client.get_recent_builds.side_effect = listing
    run_epic(
        client, tmp_path, clock, [cache(*subs)], polls=0, watch_only=watch_only, log=log
    )
    assert log[:2] == ["read 0", "list"]


def test_a_read_joins_a_candidate_without_a_restart(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    result, epic = run_epic(
        client_listing([]),
        tmp_path,
        clock,
        [cache((10, HUMAN)), cache((10, IMPL))],
        polls=3,
    )
    assert result is None
    out = capsys.readouterr().out
    assert labels_of(out) == [f"10 label: {IMPL}"]
    assert "EVENT:" not in out
    assert [e.name for e in epic.repo.entries] == ["10"]


@pytest.mark.parametrize("quiet_listings", [0, 1])
def test_a_new_failing_build_of_a_candidate_joins_it_as_a_problem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], quiet_listings: int
) -> None:
    # 0: the build shows in the first main-loop listing, which is not baselined.
    clock = list_clock()
    listings: list[list[BuildInfo]] = [[]] * (1 + quiet_listings)
    client = client_listing(*listings, [sub(10, 1, "failure")])
    result, _ = run_epic(
        client, tmp_path, clock, [cache((10, HUMAN))], polls=1 + quiet_listings
    )
    assert result is None
    assert lines_with(capsys.readouterr().out, "EVENT: problem 10; listed ")


def test_an_entry_leaves_after_your_turn_and_rejoins_at_a_bot_label(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    working, human = cache((10, IMPL)), cache((10, HUMAN))
    # Reads at 0, 2, 4 and 6 min.
    result, epic = run_epic(
        client_listing([]), tmp_path, clock, [working, human, human, working], polls=7
    )
    assert result is None
    out = capsys.readouterr().out
    assert [e.split("; listed ")[0] for e in lines_with(out, "EVENT:")] == [
        f"EVENT: your-turn 10 {HUMAN}"
    ]
    assert labels_of(out) == [
        f"10 label: {IMPL}",
        f"10 label: {HUMAN}",
        f"10 label: {IMPL}",
    ]
    assert [e.name for e in epic.repo.entries] == ["10"]


def test_a_rejoined_entry_back_at_the_same_human_label_leaves_silently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    working, human = cache((10, IMPL)), cache((10, HUMAN))
    watched: list[Entry] = []
    # Reads at 0, 2, 4 and 6 min; no build, so the second your-turn is the same state.
    result, epic = run_epic(
        client_listing([]),
        tmp_path,
        clock,
        [working, human, working, human],
        polls=6,
        watched=watched,
    )
    assert result is None
    out = capsys.readouterr().out
    assert len(lines_with(out, "EVENT: your-turn 10")) == 1
    assert len(lines_with(out, "next:")) == 1
    assert len(labels_of(out)) == 4
    assert not watched
    assert not epic.repo.entries


def held_back() -> list[dict[str, Any]]:
    """Two bot-label sub-issues, one with an ignore label, one with an open blocker."""
    return [
        raw(EPIC, sub_issues=refs(10, 11)),
        raw(10, IMPL, "Overview"),
        raw(11, IMPL, blocked_by_open=1),
    ]


def test_watch_only_start_shows_joined_labels_without_deciding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    result, _ = run_epic(
        client_listing([]), tmp_path, clock, [held_back()], polls=1, watch_only=True
    )
    assert result is None
    out = capsys.readouterr().out
    assert labels_of(out) == [f"10 label: {IMPL}", f"11 label: {IMPL}"]
    assert "EVENT:" not in out


def test_watch_only_decides_the_joined_labels_at_the_first_due_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    run_epic(
        client_listing([]), tmp_path, clock, [held_back()], polls=2, watch_only=True
    )
    events = lines_with(capsys.readouterr().out, "EVENT:")
    assert [e.split(" ", 3)[:3] for e in events] == [
        ["EVENT:", "your-turn", "10"],
        ["EVENT:", "your-turn", "11"],
    ]


def test_start_without_watch_only_decides_the_joined_labels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    run_epic(client_listing([]), tmp_path, clock, [held_back()], polls=0)
    events = lines_with(capsys.readouterr().out, "EVENT:")
    assert [e.split(" ", 3)[:3] for e in events] == [
        ["EVENT:", "your-turn", "10"],
        ["EVENT:", "your-turn", "11"],
    ]


def test_an_entry_no_longer_a_candidate_leaves_silently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    # At 2 min, 10 is no sub-issue any more; 11 stays a candidate (no note).
    dropped = [*cache((11, HUMAN)), raw(10, IMPL)]
    watched: list[Entry] = []
    result, _ = run_epic(
        client_listing([]),
        tmp_path,
        clock,
        [cache((10, IMPL), (11, HUMAN)), dropped],
        polls=3,
        watched=watched,
    )
    assert result is None
    out = capsys.readouterr().out
    assert not watched
    assert "EVENT:" not in out
    assert "note:" not in out
    assert "RESULT:" not in out


def test_events_of_current_entries_come_before_the_rebuild(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    caches = [cache((10, IMPL), (11, HUMAN)), cache((10, HUMAN), (11, IMPL))]
    run_epic(client_listing([]), tmp_path, clock, caches, polls=2)
    lines = capsys.readouterr().out.splitlines()
    your_turn = next(i for i, line in enumerate(lines) if "EVENT: your-turn 10" in line)
    joined = next(i for i, line in enumerate(lines) if f"11 label: {IMPL}" in line)
    assert your_turn < joined


def test_reads_when_due_while_every_entry_has_a_running_build(tmp_path: Path) -> None:
    clock = list_clock()
    log: list[str] = []
    client = client_listing([sub(10, 1, "running")])
    client.get_console_output.side_effect = growing_log()
    run_epic(client, tmp_path, clock, [cache((10, IMPL))], polls=5, log=log)
    assert log == ["read 0", "read 120", "read 240"]


def test_an_old_failure_entering_the_listing_with_a_new_pattern_is_no_problem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    old = sub(11, 5, "failure")
    client = pattern_client([old])
    # 11 becomes a sub-issue at the 2-min read; the 3-min listing first shows #5.
    caches = [cache((10, IMPL)), cache((10, IMPL), (11, IMPL))]
    result, _ = run_epic(client, tmp_path, clock, caches, polls=4)
    assert result is None
    assert client.get_recent_builds.call_args.kwargs["name_pattern"].search(
        old.display_name
    )
    out = capsys.readouterr().out
    assert "EVENT: problem" not in out
    assert f"11 label: {IMPL}" in out


def test_no_candidates_list_with_a_pattern_matching_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    client = client_listing([])
    result, _ = run_epic(client, tmp_path, clock, [cache()], polls=5)
    assert result is None
    patterns = [
        c.kwargs["name_pattern"] for c in client.get_recent_builds.call_args_list
    ]
    assert patterns
    assert all(
        p is not None and p.search(sub(10, 1, "failure").display_name) is None
        for p in patterns
    )
    out = capsys.readouterr().out
    assert len(lines_with(out, "note: epic #1: no sub-issues found")) == 1
    assert "RESULT:" not in out


def test_done_when_the_epic_closes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    closed = [raw(EPIC, state="closed", sub_issues=refs(10)), raw(10, IMPL)]
    result, _ = run_epic(
        client_listing([]), tmp_path, clock, [cache((10, IMPL)), closed]
    )
    assert result == "done"
    last = lines_with(capsys.readouterr().out, "RESULT:")[-1]
    assert last.startswith("RESULT: done 1; listed ")


def test_done_when_every_candidate_is_closed_or_merged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    finished = [
        raw(EPIC, sub_issues=refs(10, 11)),
        raw(10, "status-99:merged"),
        raw(11, IMPL, state="closed"),
    ]
    result, _ = run_epic(
        client_listing([]), tmp_path, clock, [cache((10, IMPL), (11, IMPL)), finished]
    )
    assert result == "done"
    out = capsys.readouterr().out
    assert lines_with(out, "RESULT:")[-1].startswith("RESULT: done 1; listed ")
    assert len(lines_with(out, "RESULT:")) == 1


def test_since_findings_are_unresolved_events_and_the_watch_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    # 11 is an open candidate at a human label, not a watched entry.
    client = client_listing([sub(10, 1, "failure"), sub(11, 2, "failure")])
    result, _ = run_epic(
        client,
        tmp_path,
        clock,
        [cache((10, IMPL), (11, HUMAN))],
        polls=2,
        since=30,
    )
    assert result is None
    out = capsys.readouterr().out
    events = [e.split("; listed ")[0] for e in lines_with(out, "EVENT: unresolved")]
    assert events == ["EVENT: unresolved 10", "EVENT: unresolved 11"]
    assert "RESULT:" not in out


def test_since_names_matching_no_open_candidate_print_no_result(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(jenkins_watch, "found_names", lambda _lines, _found: ["999"])
    clock = list_clock()
    client = client_listing([sub(10, 1, "failure")])
    result, _ = run_epic(
        client, tmp_path, clock, [cache((10, IMPL))], polls=2, since=30
    )
    assert result is None  # the watch went on until Stop
    out = capsys.readouterr().out
    assert "RESULT:" not in out
    assert "EVENT: unresolved" not in out


def test_a_status_change_of_a_left_candidates_build_does_not_rejoin_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    # 10 carries an ignore label: your-turn at start while #1 runs; it leaves at
    # the first poll's rebuild, then #1 (listed before) fails.
    ignored = [raw(EPIC, sub_issues=refs(10)), raw(10, IMPL, "Overview")]
    client = client_listing(
        [sub(10, 1, "running")], [sub(10, 1, "running")], [sub(10, 1, "failure")]
    )
    result, epic = run_epic(client, tmp_path, clock, [ignored], polls=3)
    assert result is None
    out = capsys.readouterr().out
    assert "EVENT: problem" not in out
    assert not epic.repo.entries
    lines = out.splitlines()
    failed = next(i for i, line in enumerate(lines) if "failure  #1" in line)
    assert not [line for line in lines[failed:] if "EVENT:" in line]
