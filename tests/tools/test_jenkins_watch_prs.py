"""Unit tests for tools/jenkins_watch_prs.py (branch and PR caches faked)."""

from __future__ import annotations

import importlib
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

import pytest

import tests.tools.test_jenkins_watch  # noqa: F401  # puts tools/ on sys.path
from mcp_coder.mcp_workspace_github import (
    BranchLookup,
    BranchLookupError,
    GithubException,
    GitHubRateLimitError,
    IssueData,
)
from mcp_coder.workflow_utils.rate_limit import as_rate_limit
from tests.tools.test_jenkins_watch import FakeClock, client_listing
from tests.tools.test_jenkins_watch_list import (
    A_NAME,
    B_NAME,
    FakeReads,
    a,
    pair,
    result_line,
    run,
)
from tests.tools.test_jenkins_watch_list import issue as listed_issue

watch_prs = importlib.import_module("jenkins_watch_prs")
watch_labels = importlib.import_module("jenkins_watch_labels")
watch_issues = importlib.import_module("jenkins_watch_issues")
PrState = watch_prs.PrState
IssueRead = watch_labels.IssueRead

LABELS = watch_labels.load_labels()
PR_CREATED = "status-10:pr-created"
IMPLEMENTING = "status-06:implementing"
URL = "https://github.com/me/mcp_coder"
UPDATED = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


@dataclass
class FakeEntry:
    """The Entry fields the PR check uses."""

    name: str
    issue: int
    pr: Any = field(default_factory=PrState)


class Fakes:
    """Queued answers and recorded calls of the faked caches and manager."""

    def __init__(self) -> None:
        self.lookups: deque[BranchLookup | Exception] = deque()
        self.finds: deque[dict[str, Any] | None | Exception] = deque()
        self.pulls: deque[dict[str, Any] | Exception] = deque()
        self.looked_up: list[IssueData] = []
        self.found: list[str] = []
        self.pulled: list[int] = []
        self.saves: list[str] = []
        self.loads = 0
        self.constructor_error: Exception | None = None
        self.prs_load_error: Exception | None = None


def _answer(queue: deque[Any]) -> Any:
    """Pop the next queued answer; raise it if it is an exception."""
    value = queue.popleft()
    if isinstance(value, Exception):
        raise value
    return value


@pytest.fixture(name="fakes")
def fixture_fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    """Replace the caches and managers in jenkins_watch_prs with recording fakes."""
    fakes = Fakes()

    class FakeBranches:
        """BranchLookupCache stand-in."""

        @classmethod
        def load(cls, manager: Any) -> Self:  # pylint: disable=unused-argument
            """Return a fresh fake cache."""
            fakes.loads += 1
            return cls()

        def lookup(self, issue: IssueData) -> BranchLookup:
            """Record the issue and return the next queued lookup."""
            fakes.looked_up.append(issue)
            result: BranchLookup = _answer(fakes.lookups)
            return result

        def save(self) -> None:
            """Record the save."""
            fakes.saves.append("branches")

    class FakePrs:
        """PullRequestCache stand-in."""

        @classmethod
        def load(cls, manager: Any) -> Self:  # pylint: disable=unused-argument
            """Return a fresh fake cache, or raise the queued load error."""
            if fakes.prs_load_error is not None:
                raise fakes.prs_load_error
            return cls()

        def find_pr(self, branch: str) -> dict[str, Any] | None:
            """Record the branch and return the next queued PR."""
            fakes.found.append(branch)
            result: dict[str, Any] | None = _answer(fakes.finds)
            return result

        def save(self) -> None:
            """Record the save."""
            fakes.saves.append("prs")

    class FakeManager:
        """IssueBranchManager / PullRequestManager stand-in."""

        def __init__(self, repo_url: str) -> None:
            assert repo_url == URL
            if fakes.constructor_error is not None:
                raise fakes.constructor_error

        def get_pull_request(self, number: int) -> dict[str, Any]:
            """Record the number and return the next queued PR data."""
            fakes.pulled.append(number)
            result: dict[str, Any] = _answer(fakes.pulls)
            return result

    monkeypatch.setattr(watch_prs, "BranchLookupCache", FakeBranches)
    monkeypatch.setattr(watch_prs, "PullRequestCache", FakePrs)
    monkeypatch.setattr(watch_prs, "IssueBranchManager", FakeManager)
    monkeypatch.setattr(watch_prs, "PullRequestManager", FakeManager)
    return fakes


def read(
    label: str = PR_CREATED, closed: bool = False, updated: datetime | None = UPDATED
) -> Any:
    """An IssueRead with one status label."""
    return IssueRead([label, "enhancement"], closed, updated)


def open_pr(number: int = 7, branch: str = "1533-fix") -> dict[str, Any]:
    """An open PR as find_pr returns it."""
    return {"number": number, "head_branch": branch, "base_branch": "main"}


def check(
    entries: list[FakeEntry], now: float = 0.0, reads: dict[int, Any] | None = None
) -> list[str]:
    """Run check_prs with a status-10 read for every entry unless reads is given."""
    if reads is None:
        reads = {e.issue: read() for e in entries}
    result: list[str] = watch_prs.check_prs(URL, entries, reads, LABELS, now)
    return result


def remembered(number: int = 7, branch: str = "1533-fix") -> FakeEntry:
    """An entry whose open PR is already remembered."""
    return FakeEntry("1533", 1533, PrState(number=number, branch=branch))


def test_open_pr_found_is_remembered(fakes: Fakes) -> None:
    """A found branch with an open PR: number and branch remembered, no verdict."""
    entry = FakeEntry("1533", 1533)
    fakes.lookups.append(BranchLookup("found", "1533-fix"))
    fakes.finds.append(open_pr(12, "1533-fix"))
    assert not check([entry])
    assert entry.pr.verdict is None
    assert (entry.pr.number, entry.pr.branch, entry.pr.pending) == (
        12,
        "1533-fix",
        None,
    )
    assert fakes.found == ["1533-fix"]
    assert fakes.saves == ["branches", "prs"]


def test_remembered_pr_skips_lookup(fakes: Fakes) -> None:
    """A remembered PR is re-checked by its branch; still open clears pending."""
    entry = remembered()
    entry.pr.pending = (watch_prs.NO_PR, 0.0)
    fakes.finds.append(open_pr())
    assert not check([entry], now=100.0)
    assert not fakes.looked_up
    assert fakes.found == ["1533-fix"]
    assert entry.pr.verdict is None and entry.pr.pending is None


@pytest.mark.parametrize("base", ["main", "feature-x"])
def test_remembered_pr_merged(fakes: Fakes, base: str) -> None:
    """The remembered PR left the open list merged: done, with its base branch."""
    entry = remembered()
    fakes.finds.append(None)
    fakes.pulls.append({"merged": True, "state": "closed", "base_branch": base})
    assert not check([entry])
    assert entry.pr.verdict == ("done", f"merged #7 into {base}")
    assert fakes.pulled == [7]


def test_remembered_pr_closed_unmerged(fakes: Fakes) -> None:
    """The remembered PR was closed without merging: your-turn."""
    entry = remembered()
    fakes.finds.append(None)
    fakes.pulls.append({"merged": False, "state": "closed", "base_branch": "main"})
    check([entry])
    assert entry.pr.verdict == ("your-turn", f"{PR_CREATED} (PR #7 closed)")


def test_remembered_branch_has_another_pr(fakes: Fakes) -> None:
    """find_pr answers with another number: the remembered PR is read itself."""
    entry = remembered()
    fakes.finds.append(open_pr(8))
    fakes.pulls.append({"merged": True, "state": "closed", "base_branch": "main"})
    check([entry])
    assert fakes.pulled == [7]
    assert entry.pr.verdict == ("done", "merged #7 into main")


def test_open_pr_missing_from_snapshot_is_read_once(fakes: Fakes) -> None:
    """Still open but not in the open list: one PR read within the interval."""
    entry = remembered()
    fakes.finds.extend([None, None, None])
    fakes.pulls.append({"merged": False, "state": "open", "base_branch": "main"})
    for now in (0.0, 30.0, 59.0):
        assert not check([entry], now=now)
    assert fakes.pulled == [7]
    assert entry.pr.verdict is None


def test_open_pr_missing_from_snapshot_merges_later(fakes: Fakes) -> None:
    """A PR gone from the open list is re-read after the interval; a merge is done."""
    entry = remembered()
    fakes.finds.extend([None, None, None])
    fakes.pulls.extend(
        [
            {"merged": False, "state": "open", "base_branch": "main"},
            {"merged": True, "state": "closed", "base_branch": "feature-x"},
        ]
    )
    assert not check([entry], now=0.0)
    assert entry.pr.verdict is None
    assert not check([entry], now=30.0)
    assert fakes.pulled == [7]
    assert not check([entry], now=60.0)
    assert fakes.pulled == [7, 7]
    assert entry.pr.verdict == ("done", "merged #7 into feature-x")
    decision = watch_prs.pr_decision(LABELS, [PR_CREATED], (None, ""), entry.pr)
    assert decision == ("done", "merged #7 into feature-x")


def test_open_pr_back_in_snapshot_is_read_again_after_leaving(fakes: Fakes) -> None:
    """The PR back in the open list: its next departure is read again."""
    entry = remembered()
    fakes.finds.extend([None, open_pr(), None])
    fakes.pulls.extend(
        [
            {"merged": False, "state": "open", "base_branch": "main"},
            {"merged": True, "state": "closed", "base_branch": "main"},
        ]
    )
    check([entry])
    check([entry])
    check([entry])
    assert fakes.pulled == [7, 7]
    assert entry.pr.verdict == ("done", "merged #7 into main")


def test_unreadable_pr_fails_once_then_recovers(fakes: Fakes) -> None:
    """An empty PR read prints one failure line; recovery prints one line."""
    entry = remembered()
    entry.pr.pending = (watch_prs.NO_PR, 5.0)
    fakes.finds.extend([None, None, open_pr(), open_pr()])
    fakes.pulls.extend([{}, {}])
    assert check([entry]) == ["1533 PR check failed: PR #7 not readable"]
    assert not check([entry])
    assert entry.pr.verdict is None
    assert (entry.pr.number, entry.pr.branch) == (7, "1533-fix")
    assert entry.pr.pending == (watch_prs.NO_PR, 5.0)
    assert check([entry]) == ["1533 PR check works again"]
    assert not check([entry])


def test_no_open_pr_needs_sixty_seconds(fakes: Fakes) -> None:
    """not_found must be seen on two reads at least 60 s apart."""
    entry = FakeEntry("1533", 1533)
    fakes.lookups.extend([BranchLookup("not_found")] * 3)
    check([entry], now=0.0)
    assert entry.pr.verdict is None
    check([entry], now=30.0)
    assert entry.pr.verdict is None
    check([entry], now=60.0)
    assert entry.pr.verdict == ("your-turn", f"{PR_CREATED} (no open PR)")
    assert not fakes.found


@pytest.mark.parametrize(
    "issue, branch, accepted",
    [(1, "15-x", False), (1, "11-x", False), (1, "feature/1_x", True)],
)
def test_head_branch_guard(
    fakes: Fakes, issue: int, branch: str, accepted: bool
) -> None:
    """A branch of another issue counts as no open PR."""
    assert watch_prs.head_matches(issue, branch) is accepted
    entry = FakeEntry("x", issue)
    fakes.lookups.extend([BranchLookup("found", branch)] * 2)
    fakes.finds.extend([open_pr(3, branch)] * 2)
    check([entry], now=0.0)
    check([entry], now=60.0)
    if accepted:
        assert entry.pr.number == 3 and entry.pr.verdict is None
    else:
        assert entry.pr.number is None
        assert entry.pr.verdict == ("your-turn", f"{PR_CREATED} (no open PR)")
        assert not fakes.found


def test_ambiguous_lookup(fakes: Fakes) -> None:
    """ambiguous twice 60 s apart: your-turn; a switch of kind resets the time."""
    entry = FakeEntry("1533", 1533)
    fakes.lookups.extend([BranchLookup("ambiguous")] * 2)
    check([entry], now=0.0)
    check([entry], now=60.0)
    assert entry.pr.verdict == ("your-turn", f"{PR_CREATED} (PR lookup ambiguous)")

    other = FakeEntry("1533", 1533)
    fakes.lookups.extend([BranchLookup("ambiguous"), BranchLookup("not_found")])
    check([other], now=0.0)
    check([other], now=60.0)
    assert other.pr.verdict is None
    assert other.pr.pending == (watch_prs.NO_PR, 60.0)


def test_failed_lookup_keeps_pending_time(fakes: Fakes) -> None:
    """A BranchLookupError between two not_found reads leaves the time alone."""
    entry = FakeEntry("1533", 1533)
    fakes.lookups.extend(
        [
            BranchLookup("not_found"),
            BranchLookupError("timeline unavailable"),
            BranchLookup("not_found"),
        ]
    )
    check([entry], now=0.0)
    assert check([entry], now=30.0) == ["1533 PR check failed: timeline unavailable"]
    assert entry.pr.pending == (watch_prs.NO_PR, 0.0)
    assert check([entry], now=60.0) == ["1533 PR check works again"]
    assert entry.pr.verdict == ("your-turn", f"{PR_CREATED} (no open PR)")


def _raw_rate_limit() -> GithubException:
    """A raw GithubException that as_rate_limit recognises."""
    exc = GithubException(
        403, {"message": "API rate limit exceeded"}, {"x-ratelimit-remaining": "0"}
    )
    assert as_rate_limit(exc) is not None
    return exc


@pytest.mark.parametrize("where", ["lookup", "find_pr", "get_pull_request"])
def test_rate_limit_raises(fakes: Fakes, where: str) -> None:
    """A rate limit anywhere fails the whole read; both caches are still saved."""
    rate = GitHubRateLimitError("GitHub rate limit exhausted")
    if where == "lookup":
        entry = FakeEntry("1533", 1533)
        fakes.lookups.append(rate)
    elif where == "find_pr":
        entry = remembered()
        fakes.finds.append(rate)
    else:
        entry = remembered()
        fakes.finds.append(None)
        fakes.pulls.append(_raw_rate_limit())
    with pytest.raises(watch_labels.GitHubReadError, match="^PR check: "):
        check([entry])
    assert fakes.saves == ["branches", "prs"]
    assert not entry.pr.failing


def test_constructor_error_fails_each_due_entry_once(fakes: Fakes) -> None:
    """A manager that can't be built: one failure line per due entry, printed once."""
    fakes.constructor_error = ValueError("no token")
    entries = [FakeEntry("1533", 1533), FakeEntry("other#4", 4)]
    expected = [
        "1533 PR check failed: no token",
        "other#4 PR check failed: no token",
    ]
    assert check(entries) == expected
    assert not check(entries)
    assert not fakes.saves


def test_prs_load_error_still_saves_branch_cache(fakes: Fakes) -> None:
    """PullRequestCache.load fails after the branch cache loaded: only it is saved."""
    fakes.prs_load_error = RuntimeError("PR list unavailable")
    assert check([FakeEntry("1533", 1533)]) == [
        "1533 PR check failed: PR list unavailable"
    ]
    assert fakes.saves == ["branches"]


def test_failing_flag_resets_off_follow_up_label(fakes: Fakes) -> None:
    """Off the label the failure is forgotten: back at status-10 it reports anew."""
    entry = FakeEntry("1533", 1533)
    fakes.lookups.extend(
        [
            BranchLookupError("timeline unavailable"),
            BranchLookup("not_found"),
            BranchLookupError("timeline unavailable"),
            BranchLookup("not_found"),
        ]
    )
    failed = ["1533 PR check failed: timeline unavailable"]
    assert check([entry]) == failed
    assert not check([entry], reads={1533: read(IMPLEMENTING)})
    assert not entry.pr.failing
    assert not check([entry])  # success: no unmatched "works again"
    assert check([entry]) == failed
    assert check([entry]) == ["1533 PR check works again"]


def test_constructor_rate_limit_raises(fakes: Fakes) -> None:
    """A rate limit while building the managers fails the read."""
    fakes.constructor_error = GitHubRateLimitError("GitHub rate limit exhausted")
    with pytest.raises(watch_labels.GitHubReadError):
        check([FakeEntry("1533", 1533)])


@pytest.mark.parametrize(
    "issue_read", [read(IMPLEMENTING), read(closed=True)], ids=["status-06", "closed"]
)
def test_entry_not_at_follow_up_label_is_cleared(fakes: Fakes, issue_read: Any) -> None:
    """Off the follow-up label, stored verdict and pending go; nothing is loaded."""
    entry = remembered()
    entry.pr.verdict = ("done", "merged #7 into main")
    entry.pr.pending = (watch_prs.NO_PR, 0.0)
    assert not check([entry], reads={1533: issue_read})
    assert entry.pr.verdict is None and entry.pr.pending is None
    assert fakes.loads == 0
    assert not fakes.saves


def test_entry_without_read_is_left_alone(fakes: Fakes) -> None:
    """An entry without a read keeps its state and loads nothing."""
    entry = remembered()
    entry.pr.verdict = ("done", "merged #7 into main")
    assert not check([entry], reads={1533: None})
    assert entry.pr.verdict == ("done", "merged #7 into main")
    assert fakes.loads == 0


@pytest.mark.parametrize("updated", [UPDATED, None])
def test_lookup_gets_updated_at_fingerprint(
    fakes: Fakes, updated: datetime | None
) -> None:
    """lookup receives the issue number and the read's updated_at."""
    entry = FakeEntry("1533", 1533)
    fakes.lookups.append(BranchLookup("not_found"))
    check([entry], reads={1533: read(updated=updated)})
    issue = fakes.looked_up[0]
    assert issue["number"] == 1533
    assert issue["updated_at"] == (updated.isoformat() if updated else None)


def test_follow_up_label() -> None:
    """Only a single status label with bots_follow_up counts."""
    assert watch_prs.follow_up_label(LABELS, [PR_CREATED, "bug"]) == PR_CREATED
    assert watch_prs.follow_up_label(LABELS, [IMPLEMENTING]) is None
    assert watch_prs.follow_up_label(LABELS, [PR_CREATED, IMPLEMENTING]) is None
    assert watch_prs.follow_up_label(LABELS, []) is None


def test_pr_decision() -> None:
    """A verdict replaces keep-watching on a follow-up label, nothing else."""
    verdict = ("done", "merged #7 into main")
    state = PrState(verdict=verdict)
    keep: tuple[str | None, str] = (None, PR_CREATED)
    assert watch_prs.pr_decision(LABELS, [PR_CREATED], keep, state) == verdict
    assert watch_prs.pr_decision(LABELS, [PR_CREATED], ("done", "closed"), state) == (
        "done",
        "closed",
    )
    busy: tuple[str | None, str] = (None, IMPLEMENTING)
    assert watch_prs.pr_decision(LABELS, [IMPLEMENTING], busy, state) == busy
    assert watch_prs.pr_decision(LABELS, [PR_CREATED], keep, PrState()) == keep


# Watch-level tests: list mode with a faked Repo.prs.


class FakeCheck:
    """Repo.prs stand-in: records the entry names it gets, then runs ``act``."""

    def __init__(self, act: Callable[[list[Any]], list[str]]) -> None:
        self.act = act
        self.got: list[list[str]] = []

    def __call__(
        self, entries: list[Any], reads: dict[int, Any], labels: Any, now: float
    ) -> list[str]:
        """Record the entries and return what ``act`` returns."""
        del reads, labels, now
        self.got.append([e.name for e in entries])
        return self.act(entries)


def sets(result: str, detail: str) -> Callable[[list[Any]], list[str]]:
    """An act that stores the verdict on every entry it gets."""

    def act(entries: list[Any]) -> list[str]:
        for entry in entries:
            entry.pr.verdict = (result, detail)
        return []

    return act


def pr_repo(reads: FakeReads, fake: FakeCheck, *entries: Any) -> Any:
    """A list-mode repo whose PR check is ``fake``."""
    return watch_issues.Repo("owner/repo", reads, None, list(entries), prs=fake)


def created(clock: FakeClock, number: int = 1490, closed: bool = False) -> FakeReads:
    """Reads that show the issue at status-10 forever."""
    return FakeReads(clock, [{number: listed_issue(PR_CREATED, closed=closed)}])


def test_watch_merged_pr_is_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A merged-PR verdict ends a status-10 entry with done."""
    clock = FakeClock()
    entry_a, _ = pair()
    fake = FakeCheck(sets("done", "merged #7 into main"))
    repos = [pr_repo(created(clock), fake, entry_a)]
    assert run(client_listing([]), tmp_path, clock, [entry_a], repos) == "done"
    assert fake.got == [[A_NAME]]
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: done {A_NAME} merged #7 into main"
    )


def test_watch_no_open_pr_is_your_turn_without_next(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A your-turn verdict prints its detail and no next: line."""
    clock = FakeClock()
    entry_a, _ = pair()
    fake = FakeCheck(sets("your-turn", f"{PR_CREATED} (no open PR)"))
    repos = [pr_repo(created(clock), fake, entry_a)]
    assert run(client_listing([]), tmp_path, clock, [entry_a], repos) == "your-turn"
    out = capsys.readouterr().out
    assert "next:" not in out
    assert result_line(out).startswith(
        f"RESULT: your-turn {A_NAME} {PR_CREATED} (no open PR)"
    )


def test_watch_prints_pr_check_lines_and_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The returned lines are printed; the watch goes on to the next read."""
    clock = FakeClock()
    entry_a, _ = pair()
    calls: list[float] = []

    def act(entries: list[Any]) -> list[str]:
        calls.append(clock.now)
        if len(calls) == 1:
            return [f"{A_NAME} PR check failed: boom"]
        return sets("done", "merged #7 into main")(entries)

    repos = [pr_repo(created(clock), FakeCheck(act), entry_a)]
    assert run(client_listing([]), tmp_path, clock, [entry_a], repos) == "done"
    assert calls == [0, 120]
    out = capsys.readouterr().out
    assert out.count(f"{A_NAME} PR check failed: boom") == 1
    assert result_line(out).startswith(f"RESULT: done {A_NAME} merged #7 into main")


def test_watch_rate_limit_fails_the_repo_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHubReadError from the PR check takes the GitHub check failed path."""
    clock = FakeClock()
    entry_a, _ = pair()

    def act(_entries: list[Any]) -> list[str]:
        raise watch_labels.GitHubReadError("rate limit")

    repos = [pr_repo(created(clock), FakeCheck(act), entry_a)]
    result = run(client_listing([]), tmp_path, clock, [entry_a], repos, idle=5)
    assert result == "idle"
    out = capsys.readouterr().out
    assert out.count("owner/repo GitHub check failed: rate limit") == 1
    assert entry_a.last_read is None


def test_watch_entry_with_running_build_is_not_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An entry whose own build runs is not passed to the PR check."""
    clock = FakeClock()
    entry_a, entry_b = pair()
    reads = FakeReads(
        clock,
        [{1490: listed_issue(PR_CREATED), 12: listed_issue(PR_CREATED)}],
    )
    fake = FakeCheck(sets("done", "merged #7 into main"))
    client = client_listing([a(1, "running")])
    repos = [pr_repo(reads, fake, entry_a, entry_b)]
    assert run(client, tmp_path, clock, [entry_a, entry_b], repos) == "done"
    assert fake.got == [[B_NAME]]
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: done {B_NAME} merged #7 into main"
    )


def test_watch_closed_issue_wins_over_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A stored verdict does not replace closed."""
    clock = FakeClock()
    entry_a, _ = pair()
    fake = FakeCheck(sets("your-turn", f"{PR_CREATED} (no open PR)"))
    repos = [pr_repo(created(clock, closed=True), fake, entry_a)]
    assert run(client_listing([]), tmp_path, clock, [entry_a], repos) == "done"
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: done {A_NAME} closed"
    )
