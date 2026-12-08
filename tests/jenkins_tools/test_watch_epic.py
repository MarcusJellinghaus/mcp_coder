"""Unit tests for mcp_coder.jenkins_tools.watch_epic (config, git and GitHub faked)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_tools import watch_epic, watch_issues
from mcp_coder.jenkins_tools.watch_issues import Entry, Repo
from mcp_coder.jenkins_tools.watch_labels import IssueReads, load_labels
from tests.jenkins_tools.test_watch_issues import Fakes
from tests.jenkins_tools.test_watch_issues import fixture_fakes as fixture_fakes

HOME = "me/mcp_coder"


@pytest.fixture(name="epic_fakes")
def fixture_epic_fakes(fakes: Fakes, monkeypatch: pytest.MonkeyPatch) -> Fakes:
    """The fakes of setup_issues, plus the GitHub token setup_epic checks."""
    monkeypatch.setattr(watch_epic, "get_github_token", lambda: "token")
    return fakes


def ref(number: int, state: str = "open", repo: str = HOME) -> dict[str, Any]:
    return {"repo_full_name": repo, "number": number, "state": state}


def issue(number: int, **fields: Any) -> dict[str, Any]:
    return {"number": number, **fields}


def child(number: int, parent: int = 1, repo: str = HOME) -> dict[str, Any]:
    return issue(number, parent={"repo": repo, "number": parent})


@pytest.mark.parametrize(
    ("cached", "extra", "expected"),
    [
        pytest.param([issue(1)], [], {}, id="sub_issues missing"),
        pytest.param([issue(1, sub_issues=None)], [], {}, id="sub_issues None"),
        pytest.param([issue(1, sub_issues=[])], [], {}, id="sub_issues empty"),
        pytest.param([], [], {}, id="epic not cached"),
        pytest.param(
            [issue(1, sub_issues=[ref(5), ref(3, "closed")])],
            [],
            {(HOME, 5): "open", (HOME, 3): "closed"},
            id="refs of the epic's repo in order",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5, repo="x/y"), ref(6)])],
            [],
            {(HOME, 6): "open"},
            id="other-repo ref ignored",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5, repo="Me/MCP_Coder")])],
            [],
            {(HOME, 5): "open"},
            id="repo name case differs",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5)]), child(7), child(5)],
            [],
            {(HOME, 5): "open", (HOME, 7): None},
            id="parent fallback, listed ref not repeated",
        ),
        pytest.param(
            [
                issue(1),
                child(7, repo="x/y"),
                child(8, parent=2),
                child(9, repo="ME/mcp_coder"),
            ],
            [],
            {(HOME, 9): None},
            id="parent in another repo or another epic ignored",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5)])],
            [("X/Y", 3), (HOME, 4), (HOME, 5)],
            {(HOME, 5): "open", ("x/y", 3): None, (HOME, 4): None},
            id="extras added, incl. another repo",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(1)]), child(1)],
            [(HOME, 1)],
            {},
            id="the epic itself never a candidate",
        ),
    ],
)
def test_candidates(
    cached: list[dict[str, Any]],
    extra: list[tuple[str, int]],
    expected: dict[tuple[str, int], str | None],
) -> None:
    found = watch_epic.candidates(cached, "Me/MCP_coder", 1, extra)
    assert found == expected
    assert list(found) == list(expected)


def setup(
    issues: str | None = None, repo: str | None = None
) -> tuple[watch_epic.Epic, watch_issues.WatchList, list[str]]:
    return watch_epic.setup_epic(1500, issues, repo, "A/Executor", Path("."))


@pytest.mark.usefixtures("epic_fakes")
def test_bare_epic_resolves_to_the_origin_section() -> None:
    epic, watch_list, notes = setup()
    assert epic.number == 1500
    assert epic.repo.name == "me/mcp_coder"
    assert epic.prefix == "mcp_coder"
    assert epic.extras == {}
    assert watch_list.entries == []
    assert watch_list.repos == [epic.repo]
    assert epic.repo.always == [1500]
    assert epic.repo.entries == []
    assert notes == []


@pytest.mark.usefixtures("epic_fakes")
def test_bare_epic_resolves_to_the_repo_section() -> None:
    epic, _, _ = setup(repo="other")
    assert epic.repo.name == "owner/other"
    assert epic.prefix == "other"


def test_extras_get_their_repos_and_always(epic_fakes: Fakes) -> None:
    epic, watch_list, notes = setup("owner/Other#12,me/mcp_coder#7,x/y#3")
    assert [r.name for r in watch_list.repos] == ["me/mcp_coder", "owner/Other", "x/y"]
    assert all(r.entries == [] for r in watch_list.repos)
    assert [r.always for r in watch_list.repos] == [[1500, 7], [12], [3]]
    assert {key: (e.name, e.prefix) for key, e in epic.extras.items()} == {
        ("owner/other", 12): ("owner/Other#12", "other"),
        ("me/mcp_coder", 7): ("me/mcp_coder#7", "mcp_coder"),
        ("x/y", 3): ("x/y#3", None),
    }
    assert notes == [
        "note: x/y#3: no [coordinator.repos.*] section for x/y; "
        "watching its GitHub labels only"
    ]
    watch_list.repos[0].read()
    assert epic_fakes.reads[0][2] == [1500, 7]


@pytest.mark.usefixtures("epic_fakes")
def test_no_github_token_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watch_epic, "get_github_token", lambda: None)
    with pytest.raises(ValueError, match="--epic: needs a GitHub token"):
        setup()


@pytest.mark.usefixtures("epic_fakes")
def test_setup_issues_errors_propagate() -> None:
    with pytest.raises(ValueError, match="--issues: invalid entry"):
        setup("abc")


LABELS = load_labels()
BOT = "status-06:implementing"
PICKUP = "status-05:plan-ready"
PR = "status-10:pr-created"
HUMAN = "status-04:plan-review"
MERGED = "status-99:merged"
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)  # every cached issue's update time
NOW = 100.0
PARENT = {"repo": HOME, "number": 1}


def cached(
    number: int, *labels: str, state: str = "open", **fields: Any
) -> dict[str, Any]:
    """Return a raw cached issue updated at T0."""
    return {
        "number": number,
        "labels": list(labels),
        "state": state,
        "updated_at": T0.isoformat(),
        **fields,
    }


def epic_issue(*subs: dict[str, Any], state: str = "open") -> dict[str, Any]:
    """Return the cached epic #1 with the given sub-issue refs."""
    return cached(1, state=state, sub_issues=list(subs))


def make_repo(name: str, *issues: Mapping[str, Any]) -> Repo:
    """Return a repo whose last read cached ``issues``."""
    repo = Repo(name, dict, None, [])
    repo.last = IssueReads({}, list(issues), T0 + timedelta(minutes=1))
    return repo


class World:
    """Epic #1 of HOME, its repo and the watched entries."""

    def __init__(
        self,
        *issues: Mapping[str, Any],
        extras: dict[watch_epic.Key, Entry] | None = None,
    ) -> None:
        self.repo = make_repo(HOME, *issues)
        self.repos = [self.repo]
        self.epic = watch_epic.Epic(1, self.repo, "mcp_coder", extras or {})
        self.entries: list[Entry] = []

    def set_cache(self, *issues: Mapping[str, Any]) -> None:
        self.repo.last = IssueReads({}, list(issues), T0 + timedelta(minutes=1))

    def rebuild(self) -> watch_epic.Rebuilt:
        return watch_epic.rebuild(self.epic, self.entries, self.repos, LABELS, NOW)

    def known(self, number: int) -> Entry:
        return self.epic.known[(HOME, number)]


def build(issue_number: int, number: int = 12, start: datetime = T0) -> BuildInfo:
    """Return a running Executor build of issue ``issue_number`` of mcp_coder."""
    return BuildInfo(
        job_path="Windows-Agents/Executor",
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status="running",
        timestamp=start,
        duration_ms=None,
        url="",
        display_name=f"mcp_coder - #{issue_number} - implement - #{number}",
    )


@pytest.mark.parametrize("label", [BOT, PICKUP, PR])
def test_rebuild_joins_at_a_bot_or_follow_up_label(label: str) -> None:
    world = World(epic_issue(ref(5)), cached(5, label))
    rebuilt = world.rebuild()
    entry = world.known(5)
    assert rebuilt.joined == [entry]
    assert world.entries == [entry]
    assert world.repo.entries == [entry]
    assert (entry.name, entry.issue, entry.prefix) == ("5", 5, "mcp_coder")
    assert entry.last_read is not None and entry.last_read.names == [label]
    assert entry.last_active == NOW
    assert not entry.missing
    assert world.epic.open == [entry]


@pytest.mark.parametrize(
    "issues",
    [
        pytest.param([cached(5, HUMAN)], id="human label"),
        pytest.param([cached(5, BOT, state="closed")], id="closed"),
        pytest.param([cached(5, BOT, PICKUP)], id="several status labels"),
        pytest.param([cached(5)], id="no status label"),
        pytest.param([], id="not cached"),
    ],
)
def test_rebuild_does_not_join(issues: list[dict[str, Any]]) -> None:
    world = World(epic_issue(ref(5)), *issues)
    assert world.rebuild().joined == []
    assert world.entries == []
    assert world.repo.entries == []


def test_no_rejoin_at_the_label_it_left_at() -> None:
    world = World(epic_issue(ref(5)), cached(5, BOT))
    world.rebuild()
    entry = world.known(5)
    entry.shown = [BOT]
    world.epic.left.append(entry)
    assert world.rebuild().joined == []
    assert world.entries == []
    assert world.repo.entries == []
    assert world.epic.left == []
    assert entry.shown == [BOT]
    assert world.epic.open == [entry]
    world.set_cache(epic_issue(ref(5)), cached(5, PICKUP))
    assert world.rebuild().joined == [entry]
    assert world.known(5) is entry


def test_a_non_candidate_leaves_silently() -> None:
    world = World(epic_issue(ref(5), ref(6)), cached(5, BOT), cached(6, BOT))
    world.rebuild()
    five, six = world.known(5), world.known(6)
    five.shown = [BOT]
    world.set_cache(epic_issue(ref(6)), cached(5, BOT), cached(6, BOT))
    assert world.rebuild().joined == []
    assert world.entries == [six]
    assert world.repo.entries == [six]
    assert five.shown is None
    assert world.epic.open == [six]


@pytest.mark.parametrize(
    ("log_end", "joins"),
    [
        pytest.param(T0 + timedelta(seconds=30), False, id="read lags the log"),
        pytest.param(T0 - timedelta(minutes=5), True, id="read newer than the log"),
    ],
)
def test_a_read_lagging_behind_the_log_label_does_not_rejoin(
    log_end: datetime, joins: bool
) -> None:
    world = World(epic_issue(ref(5)), cached(5, BOT))
    entry = Entry("5", 5, prefix="mcp_coder", log_label=HUMAN, log_end=log_end)
    world.epic.known[(HOME, 5)] = entry
    assert world.rebuild().joined == ([entry] if joins else [])


@pytest.mark.parametrize(
    ("ref_state", "state", "is_open"),
    [("closed", "open", True), ("open", "closed", False)],
)
def test_the_cached_state_wins_over_the_ref_state(
    ref_state: str, state: str, is_open: bool
) -> None:
    world = World(epic_issue(ref(5, ref_state)), cached(5, BOT, state=state))
    rebuilt = world.rebuild()
    entry = world.known(5)
    assert world.epic.open == ([entry] if is_open else [])
    assert rebuilt.joined == ([entry] if is_open else [])


def test_the_pattern_covers_the_open_candidates() -> None:
    world = World(
        epic_issue(ref(5), ref(6), ref(7, "closed")), cached(5, HUMAN), cached(6, BOT)
    )
    pattern = world.rebuild().pattern
    assert pattern.search("mcp_coder - #5 - implement - #12")
    assert pattern.search("mcp_coder - #6 - implement - #13")
    assert not pattern.search("mcp_coder - #7 - implement - #14")
    assert not pattern.search("other - #5 - implement - #15")


def test_no_open_candidate_gives_never() -> None:
    rebuilt = World(epic_issue(ref(5, "closed"))).rebuild()
    assert rebuilt.pattern is watch_epic.NEVER
    assert not rebuilt.pattern.search("mcp_coder - #5 - implement - #12")
    assert not rebuilt.pattern.search("")


@pytest.mark.parametrize(
    ("issues", "end"),
    [
        pytest.param(
            [epic_issue(ref(5), state="closed"), cached(5, BOT)], True, id="epic closed"
        ),
        pytest.param(
            [epic_issue(ref(5), ref(6)), cached(5, state="closed"), cached(6, MERGED)],
            True,
            id="all closed or merged",
        ),
        pytest.param([epic_issue(ref(5, "closed"))], True, id="closed ref, not cached"),
        pytest.param(
            [epic_issue(ref(5), ref(6)), cached(5, state="closed"), cached(6, PR)],
            False,
            id="one still open",
        ),
        pytest.param([epic_issue()], False, id="zero candidates"),
    ],
)
def test_end(issues: list[dict[str, Any]], end: bool) -> None:
    assert World(*issues).rebuild().end is end


def test_no_read_yet_no_end_and_no_note() -> None:
    world = World()
    world.repo.last = None
    assert world.rebuild() == watch_epic.Rebuilt([], watch_epic.NEVER, False, None)


def test_parent_children_gone_from_the_cache_end_the_epic() -> None:
    world = World(
        cached(1), cached(5, BOT, parent=PARENT), cached(6, HUMAN, parent=PARENT)
    )
    first = world.rebuild()
    assert not first.end
    assert first.note is None
    world.set_cache(cached(1))
    second = world.rebuild()
    assert second.end
    assert second.note is None
    assert world.epic.open == []
    assert world.entries == []


def test_a_known_child_still_cached_but_unlinked_is_not_gone() -> None:
    world = World(cached(1), cached(5, HUMAN, parent=PARENT))
    world.rebuild()
    world.set_cache(cached(1), cached(5, HUMAN, parent={"repo": HOME, "number": 2}))
    assert not world.rebuild().end


def test_the_no_candidates_note_prints_once() -> None:
    world = World(epic_issue())
    assert world.rebuild().note == "note: epic #1: no sub-issues found; watching on"
    assert world.rebuild().note is None


def test_the_no_candidates_note_names_a_cache_without_sub_issue_fields() -> None:
    assert World(cached(1), cached(5)).rebuild().note == (
        "note: epic #1: no sub-issues found; watching on; the issue cache has no "
        "sub_issues / parent fields (mcp-workspace older than #453?)"
    )


def test_an_extra_of_another_repo_joins_through_its_repo() -> None:
    extra = Entry("x/y#3", 3)
    world = World(epic_issue(), extras={("x/y", 3): extra})
    other = make_repo("x/y", cached(3, BOT))
    world.repos.append(other)
    rebuilt = world.rebuild()
    assert rebuilt.joined == [extra]
    assert other.entries == [extra]
    assert world.repo.entries == []
    assert world.epic.known[("x/y", 3)] is extra
    assert rebuilt.note is None


def test_join_builds_joins_an_open_candidate_with_a_build() -> None:
    world = World(
        epic_issue(ref(5), ref(6)), cached(5, HUMAN), cached(6, BOT), cached(7, BOT)
    )
    world.rebuild()
    five, six = world.known(5), world.known(6)
    assert world.entries == [six]
    builds = [build(6), build(7), build(5), build(5, 13)]
    joined = watch_epic.join_builds(
        world.epic, world.entries, world.repos, builds, [], 200.0
    )
    assert joined == [five]
    assert world.entries == [six, five]
    assert world.repo.entries == [six, five]
    assert five.last_active == 200.0
    assert six.last_active == NOW
    assert five.last_read is None


def test_join_builds_ignores_a_status_change_of_a_listed_build() -> None:
    world = World(epic_issue(ref(5)), cached(5, HUMAN))
    world.rebuild()
    finished = replace(build(5), status="failure")
    joined = watch_epic.join_builds(
        world.epic, world.entries, world.repos, [finished], [build(5)], 200.0
    )
    assert joined == []
    assert world.entries == []
    assert world.repo.entries == []


def test_fresh() -> None:
    entry = Entry("5", 5)
    assert watch_epic.fresh(entry, ("problem", (), 12))
    assert not watch_epic.fresh(entry, ("problem", (), 12))
    assert watch_epic.fresh(entry, ("problem", (), 13))


@pytest.mark.parametrize(
    ("shown", "newest", "again"),
    [
        pytest.param([BOT], 12, False, id="same state again"),
        pytest.param([BOT], 13, True, id="new newest build"),
        pytest.param([PICKUP], 12, True, id="new label"),
    ],
)
def test_report_once_per_entry_state(
    shown: list[str], newest: int, again: bool
) -> None:
    epic = World().epic
    entry = Entry("5", 5, shown=[BOT])
    assert watch_epic.report(epic, "problem", [entry], lambda e: 12) == [entry]
    entry.shown = shown
    second = watch_epic.report(epic, "problem", [entry], lambda e: newest)
    assert second == ([entry] if again else [])


@pytest.mark.parametrize(
    ("name", "leaves"),
    [("your-turn", True), ("done", True), ("problem", False), ("stuck", False)],
)
def test_report_leaves_after_your_turn_and_done(name: str, leaves: bool) -> None:
    epic = World().epic
    entry = Entry("5", 5, shown=[HUMAN])
    assert watch_epic.report(epic, name, [entry], lambda e: None) == [entry]
    assert epic.left == ([entry] if leaves else [])
    # Rejoined, back at the same label with no new build: suppressed, still leaves.
    epic.left.clear()
    assert watch_epic.report(epic, name, [entry], lambda e: None) == []
    assert epic.left == ([entry] if leaves else [])
    watch_epic.report(epic, name, [entry, entry], lambda e: None)
    assert epic.left == ([entry] if leaves else [])


def test_event_line() -> None:
    line = watch_epic.event_line("stuck", Entry("1650", 1650), f" {BOT} (reason)")
    assert line == "EVENT: stuck 1650 status-06:implementing (reason)"


@pytest.mark.parametrize(
    ("ran", "expected"),
    [(9, None), (10, ("heartbeat", 12, 1)), (25, ("heartbeat", 12, 2))],
)
def test_heartbeat_key(ran: float, expected: tuple[object, ...] | None) -> None:
    started = build(5, start=T0 - timedelta(minutes=ran))
    assert watch_epic.heartbeat_key(started, T0, 10) == expected


@pytest.mark.parametrize(
    ("reason", "shown", "first_seen", "minutes"),
    [
        pytest.param(None, [PICKUP], T0, 30, id="no wait reason"),
        pytest.param("waits", None, T0, 30, id="no shown"),
        pytest.param("waits", [PICKUP], None, 30, id="no first seen"),
        pytest.param("waits", [PICKUP], T0, 9, id="under --idle"),
    ],
)
def test_waiting_key_not_due(
    reason: str | None,
    shown: list[str] | None,
    first_seen: datetime | None,
    minutes: float,
) -> None:
    entry = Entry(
        "5", 5, shown=shown, wait_reason=reason, status_first_seen_at=first_seen
    )
    assert watch_epic.waiting_key(entry, T0 + timedelta(minutes=minutes), 10) is None


def test_waiting_key_once_per_wait() -> None:
    entry = Entry("5", 5, shown=[PICKUP], wait_reason="waits", status_first_seen_at=T0)
    key = watch_epic.waiting_key(entry, T0 + timedelta(minutes=10), 10)
    assert key == ("waiting", PICKUP, T0)
    assert key is not None
    assert entry.reported == set()
    entry.reported.add(key)
    assert watch_epic.waiting_key(entry, T0 + timedelta(minutes=30), 10) is None
    later = T0 + timedelta(hours=1)
    entry.status_first_seen_at = later
    again = watch_epic.waiting_key(entry, later + timedelta(minutes=10), 10)
    assert again == ("waiting", PICKUP, later)


def test_waiting_detail() -> None:
    entry = Entry("5", 5, shown=[PICKUP], wait_reason="a build waits for an agent")
    assert watch_epic.waiting_detail(entry, 2, 3) == (
        f" {PICKUP} (a build waits for an agent; running builds: epic 2, executor job 3)"
    )


def test_unseen() -> None:
    other_job = replace(build(5, 12), job_path="Other/Executor")
    previous = [build(5, 12), build(6, 13)]
    current = [build(6, 13), build(5, 14), other_job]
    assert watch_epic.unseen(previous, current) == [build(5, 14), other_job]


def test_no_news_keeps_new_builds_the_old_pattern_matched() -> None:
    listed_at = T0 + timedelta(minutes=10)
    later = listed_at + timedelta(seconds=5)
    before = re.compile(r"^mcp_coder - #5 - ")
    new_of_5 = build(5, 14, start=later)  # news: matched and started after the listing
    new_of_6 = build(6, 15, start=later)  # a candidate new to the pattern
    old_of_5 = build(5, 11)  # outside the old window, e.g. under a narrower pattern
    previous = [build(5, 12)]
    current = [new_of_5, new_of_6, build(5, 12), old_of_5]
    assert watch_epic.no_news(previous, current, before, listed_at) == [
        new_of_6,
        old_of_5,
    ]
    unknown = watch_epic.no_news(previous, current, None, None)
    assert unknown == [new_of_5, new_of_6, old_of_5]
