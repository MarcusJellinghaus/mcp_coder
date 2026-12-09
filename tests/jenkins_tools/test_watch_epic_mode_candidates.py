"""Epic-mode watch tests: candidates joining and leaving, rebuild, done, --since."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo, JenkinsClient
from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools.watch_issues import Entry
from tests.jenkins_tools.test_watch import client_listing, growing_log
from tests.jenkins_tools.test_watch_epic_mode import (
    EPIC,
    HUMAN,
    IMPL,
    cache,
    lines_with,
    raw,
    refs,
    run_epic,
    sub,
)
from tests.jenkins_tools.test_watch_list import list_clock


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
