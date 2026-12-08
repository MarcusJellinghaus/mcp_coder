"""Unit tests for the watcher's list mode (--issues; client, reads and clock faked)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.console_log import IssueRead
from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools import watch_cli, watch_issues, watch_labels, watch_output
from tests.jenkins_tools.test_watch import (
    FakeClock,
    build,
    client_listing,
    label_log,
)

Entry = watch_issues.Entry
Repo = watch_issues.Repo
WatchList = watch_issues.WatchList
GitHubReadError = watch_labels.GitHubReadError

# A finished build starts at midnight and runs one minute; reads come after it.
BUILD_END = datetime(2026, 11, 26, tzinfo=UTC) + timedelta(minutes=1)
NEWER = BUILD_END + timedelta(minutes=1)

A_NAME = "1490"
B_NAME = "owner/repo#12"


def pair() -> tuple[Any, Any]:
    """Entry A (this repo's #1490) and entry B (owner/repo#12, section "other")."""
    return Entry(A_NAME, 1490, prefix="mcp_coder"), Entry(B_NAME, 12, prefix="other")


def owned(prefix: str, issue_number: int, number: int, status: str) -> BuildInfo:
    name = f"{prefix} - #{issue_number} - implement - #{number}"
    made = build(number, status, name)
    if status == "running":
        return made
    return dataclasses.replace(made, duration_ms=60_000)


def a(number: int, status: str) -> BuildInfo:
    return owned("mcp_coder", 1490, number, status)


def b(number: int, status: str) -> BuildInfo:
    return owned("other", 12, number, status)


def issue(*names: str, closed: bool = False) -> Any:
    return IssueRead(list(names), closed, NEWER)


class FakeReads:
    """A repo's read: ``reads`` in turn, then the last forever; records the times."""

    def __init__(self, clock: FakeClock, reads: list[Any]) -> None:
        self.clock = clock
        self.reads = list(reads)
        self.times: list[float] = []

    def __call__(self) -> dict[int, Any]:
        self.times.append(self.clock.now)
        item = self.reads.pop(0) if len(self.reads) > 1 else self.reads[0]
        if isinstance(item, Exception):
            raise item
        read_at = self.clock.utc()
        return {
            number: (
                dataclasses.replace(read, read_at=read_at)
                if isinstance(read, IssueRead)
                else read
            )
            for number, read in item.items()
        }


def list_clock() -> FakeClock:
    """Clock whose wall time starts five minutes after the builds end."""
    return FakeClock(base=BUILD_END + timedelta(minutes=5))


def repo(reads: FakeReads, *entries: Any, name: str = "owner/repo") -> Any:
    return Repo(name, reads, None, list(entries))


def logs(client: MagicMock, by_number: dict[int, str]) -> MagicMock:
    """Give each build number its own console log; others have none."""
    client.get_console_output.side_effect = lambda _job, number: by_number.get(
        number, ""
    )
    return client


def run(
    client: MagicMock,
    tmp_path: Path,
    clock: FakeClock,
    entries: list[Any],
    repos: list[Any],
    idle: float = 20,
    stall: float = 600,
    since: float | None = None,
) -> str:
    options = watch_output.Options(
        job="Windows-Agents/Executor",
        pattern=watch_issues.combined_pattern(entries),
        limit=30,
        interval=60,
        idle=idle,
        stall=stall,
        report=600,
        log_dir=tmp_path / "logs",
        since=since,
    )
    return str(
        jenkins_watch.watch(
            client,
            options,
            sleep=clock.sleep,
            now=clock.time,
            utcnow=clock.utc,
            issues=WatchList(entries, repos),
        )
    )


def result_line(out: str) -> str:
    return out.rstrip().splitlines()[-1].split("] ", 1)[1]


M1_REASON = "(no build running, label is stuck)"
A_M1 = f"RESULT: stuck {A_NAME} status-06:implementing {M1_REASON}"
B_M1 = f"RESULT: stuck {B_NAME} status-06:implementing {M1_REASON}"
WAITING = "waiting: executors unknown"


def test_human_label_of_one_entry_is_your_turn_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    reads = FakeReads(
        clock,
        [{1490: issue("status-06:implementing"), 12: issue("status-04:plan-review")}],
    )
    client = client_listing([b(2, "running")], [b(2, "success")])
    logs(client, {2: label_log("status-04:plan-review")})
    result = run(
        client, tmp_path, clock, [entry_a, entry_b], [repo(reads, entry_a, entry_b)]
    )
    assert result == "your-turn"
    out = capsys.readouterr().out
    assert f"{B_NAME} label: status-04:plan-review" in out
    assert f"{B_NAME} next: /plan_review_supervisor" in out
    assert f"{A_NAME} label: status-06:implementing" in out
    assert result_line(out).startswith(
        f"RESULT: your-turn {B_NAME} status-04:plan-review; listed "
    )


def test_failures_of_two_entries_in_one_poll_name_both(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    client = client_listing(
        [a(1, "running"), b(2, "running")], [a(1, "failure"), b(2, "unstable")]
    )
    assert run(client, tmp_path, clock, [entry_a, entry_b], []) == "problem"
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: problem {A_NAME},{B_NAME}; listed "
    )


def test_two_failures_of_one_entry_name_it_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    client = client_listing(
        [a(1, "running"), a(2, "running")], [a(1, "failure"), a(2, "failure")]
    )
    assert run(client, tmp_path, clock, [entry_a, entry_b], []) == "problem"
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: problem {A_NAME}; listed "
    )


def test_stalled_build_names_its_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    client = client_listing([b(2, "running")])
    assert run(client, tmp_path, clock, [entry_a, entry_b], [], stall=10) == "stalled"
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: stalled {B_NAME}; listed "
    )


def test_closed_issue_is_done_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, _ = pair()
    reads = FakeReads(clock, [{1490: issue("status-06:implementing", closed=True)}])
    client = client_listing([])
    assert run(client, tmp_path, clock, [entry_a], [repo(reads, entry_a)]) == "done"
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: done {A_NAME} closed; listed "
    )


def test_read_applies_only_to_an_entry_without_a_running_build(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    closed = issue("status-06:implementing", closed=True)
    reads = FakeReads(clock, [{1490: closed, 12: closed}])
    client = client_listing([a(1, "running")])
    result = run(
        client, tmp_path, clock, [entry_a, entry_b], [repo(reads, entry_a, entry_b)]
    )
    assert result == "done"
    assert entry_a.last_read is None
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: done {B_NAME} closed"
    )


def test_stuck_uses_the_entrys_own_timer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    reads = FakeReads(clock, [{12: issue("status-06:implementing")}])
    client = client_listing([a(1, "running")])
    grows = iter(range(1, 1000))  # A's log grows: never stalled
    client.get_console_output.side_effect = lambda *_: "x" * next(grows)
    result = run(
        client, tmp_path, clock, [entry_a, entry_b], [repo(reads, entry_a, entry_b)]
    )
    assert result == "stuck"
    # B's label seen at minute 0; the first read after the 3-min grace is at 4.
    assert clock.now == 240
    assert result_line(capsys.readouterr().out).startswith(f"{B_M1}; listed ")


def test_reads_every_two_minutes(tmp_path: Path) -> None:
    clock = list_clock()
    entry_a, _ = pair()
    reads = FakeReads(clock, [{1490: issue("status-06:implementing")}])
    client = client_listing([])
    assert run(client, tmp_path, clock, [entry_a], [repo(reads, entry_a)]) == "stuck"
    assert reads.times == [0, 120, 240]


def test_pr_created_never_times_out_and_merged_is_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    _, entry_b = pair()
    created = {12: issue("status-10:pr-created")}
    reads = FakeReads(clock, [created] * 8 + [{12: issue("status-99:merged")}])
    client = client_listing([])
    assert run(client, tmp_path, clock, [entry_b], [repo(reads, entry_b)]) == "done"
    assert clock.now == 8 * 120
    out = capsys.readouterr().out
    assert f"{B_NAME} PR created" in out
    assert "your-turn" not in out
    assert result_line(out).startswith(f"RESULT: done {B_NAME} status-99:merged")


def test_waiting_build_is_checked_only_when_m1_fires(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    reads = FakeReads(clock, [{12: issue("status-06:implementing")}])
    waits: list[float] = []

    def waiting(_client: object) -> bool:
        waits.append(clock.now)
        return len(waits) == 1  # waits for an agent at the first look only

    watched = Repo("owner/repo", reads, waiting, [entry_b])
    client = client_listing([])
    result = run(client, tmp_path, clock, [entry_a, entry_b], [watched])
    assert result == "stuck"
    # Read at 2 min: within the grace, no M1, no waiting check.
    assert reads.times == [0, 120, 240, 360]
    assert waits == [240, 360]
    assert clock.now == 360
    out = capsys.readouterr().out
    assert WAITING not in out
    assert result_line(out).startswith(f"{B_M1}; listed ")


def test_label_in_a_working_repo_blocks_idle(tmp_path: Path) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    reads_a = FakeReads(clock, [{1490: issue("status-06:implementing")}])
    reads_b = FakeReads(clock, [GitHubReadError("down")])
    repos = [repo(reads_a, entry_a), repo(reads_b, entry_b, name="owner/other")]
    client = client_listing([])
    # --idle would end the watch at 3 min; A's label holds it until M1 at 4.
    assert run(client, tmp_path, clock, [entry_a, entry_b], repos, idle=3) == "stuck"
    assert clock.now == 240


def test_waiting_pickup_does_not_hold_idle_next_to_a_watched_label(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    both = {1490: issue("status-08:ready-pr"), 12: issue("status-10:pr-created")}
    merged = {1490: issue("status-08:ready-pr"), 12: issue("status-99:merged")}
    # B's label turns merged at the read after the 5 idle minutes (minute 6).
    reads = FakeReads(clock, [both] * 3 + [merged])
    client = client_listing([])
    result = run(
        client,
        tmp_path,
        clock,
        [entry_a, entry_b],
        [repo(reads, entry_a, entry_b)],
        idle=5,
    )
    assert result == "done"
    assert clock.now == 360
    out = capsys.readouterr().out
    assert out.count(f"{A_NAME} {WAITING}") == 1
    assert "RESULT: idle" not in out
    assert result_line(out).startswith(f"RESULT: done {B_NAME} status-99:merged")


def test_only_waiting_pickups_go_idle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    reads = FakeReads(
        clock,
        [{1490: issue("status-08:ready-pr"), 12: issue("status-05:plan-ready")}],
    )
    client = client_listing([])
    result = run(
        client,
        tmp_path,
        clock,
        [entry_a, entry_b],
        [repo(reads, entry_a, entry_b)],
        idle=5,
    )
    assert result == "idle"
    assert clock.now == 300
    out = capsys.readouterr().out
    assert out.count(f"{A_NAME} {WAITING}") == 1
    assert out.count(f"{B_NAME} {WAITING}") == 1
    assert "stuck" not in out


def test_label_in_a_failing_repo_does_not_block_idle(tmp_path: Path) -> None:
    clock = list_clock()
    entry_a, _ = pair()
    reads = FakeReads(
        clock, [{1490: issue("status-06:implementing")}, GitHubReadError("down")]
    )
    client = client_listing([])
    assert (
        run(client, tmp_path, clock, [entry_a], [repo(reads, entry_a)], idle=5)
        == "idle"
    )
    assert clock.now == 300


def test_entry_missing_from_the_cache_is_noted_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    reads = FakeReads(clock, [{1490: issue("status-06:implementing"), 12: None}])
    client = client_listing([])
    result = run(
        client, tmp_path, clock, [entry_a, entry_b], [repo(reads, entry_a, entry_b)]
    )
    assert result == "stuck"
    assert reads.times == [0, 120, 240]
    out = capsys.readouterr().out
    note = f"note: {B_NAME}: not in the issue cache; watching its build logs only"
    assert out.count(note) == 1
    assert entry_b.missing
    assert result_line(out).startswith(f"{A_M1}; listed ")


def test_missing_entry_with_a_log_label_is_not_stuck_and_goes_idle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    _, entry_b = pair()
    reads = FakeReads(clock, [{}])
    client = client_listing([b(2, "running")], [b(2, "success")])
    logs(client, {2: label_log("status-06:implementing")})
    assert run(client, tmp_path, clock, [entry_b], [repo(reads, entry_b)]) == "idle"
    assert clock.now == 60 + 20 * 60
    out = capsys.readouterr().out
    assert f"{B_NAME} label: status-06:implementing" in out
    assert "stuck" not in out


def test_unowned_failing_build_is_ignored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, _ = pair()
    client = client_listing([build(5, "running", "#5")], [build(5, "failure", "#5")])
    assert run(client, tmp_path, clock, [entry_a], [], idle=5) == "idle"
    assert "RESULT: problem" not in capsys.readouterr().out


def test_owned_failure_next_to_an_unowned_one_names_only_its_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, _ = pair()
    client = client_listing(
        [build(5, "running", "#5"), a(1, "running")],
        [build(5, "failure", "#5"), a(1, "failure")],
    )
    assert run(client, tmp_path, clock, [entry_a], []) == "problem"
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: problem {A_NAME}; listed "
    )


def test_no_entry_with_a_section_watches_labels_without_listing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry = Entry(B_NAME, 12)
    reads = FakeReads(clock, [{12: issue("status-06:implementing")}])
    client = client_listing([])
    assert run(client, tmp_path, clock, [entry], [repo(reads, entry)]) == "stuck"
    client.get_recent_builds.assert_not_called()
    out = capsys.readouterr().out
    assert f"watching the GitHub labels of {B_NAME}; no Jenkins listing" in out
    assert "all builds" not in out
    assert result_line(out) == f"RESULT: stuck {B_NAME} status-06:implementing"


UNWATCHED_NOTE = (
    f"note: {B_NAME}: no [coordinator.repos.*] section and not in the issue "
    "cache; not watched"
)


def test_no_section_and_not_in_the_cache_is_unwatched_at_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry = Entry(B_NAME, 12)
    reads = FakeReads(clock, [{12: None}])
    client = client_listing([])
    assert run(client, tmp_path, clock, [entry], [repo(reads, entry)]) == "unwatched"
    assert clock.now == 0
    out = capsys.readouterr().out
    assert out.count(UNWATCHED_NOTE) == 1
    assert "build logs only" not in out
    assert result_line(out) == f"RESULT: unwatched {B_NAME}"


def test_unwatched_entry_next_to_a_watched_one_is_only_noted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a = Entry(A_NAME, 1490)
    entry_b = Entry(B_NAME, 12)
    reads = FakeReads(clock, [{1490: issue("status-06:implementing"), 12: None}])
    client = client_listing([])
    result = run(
        client, tmp_path, clock, [entry_a, entry_b], [repo(reads, entry_a, entry_b)]
    )
    assert result == "stuck"
    out = capsys.readouterr().out
    assert out.count(UNWATCHED_NOTE) == 1
    assert result_line(out) == f"RESULT: stuck {A_NAME} status-06:implementing"


def test_read_failure_names_the_repo_once_with_the_list_interval(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, _ = pair()
    reads = FakeReads(clock, [GitHubReadError("down")])
    client = client_listing([])
    assert (
        run(client, tmp_path, clock, [entry_a], [repo(reads, entry_a)], idle=5)
        == "idle"
    )
    assert len(reads.times) >= 2
    out = capsys.readouterr().out
    failed = (
        "owner/repo GitHub check failed: down; watching the logs only, "
        "retrying every 2 min"
    )
    assert out.count(failed) == 1


def test_since_names_the_unresolved_entries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    client = client_listing([a(1, "failure"), b(2, "failure")])
    result = run(client, tmp_path, clock, [entry_a, entry_b], [], since=60)
    assert result == "unresolved"
    out = capsys.readouterr().out
    assert f"unresolved {A_NAME}: " in out
    assert f"unresolved {B_NAME}: " in out
    assert result_line(out).startswith(f"RESULT: unresolved {A_NAME},{B_NAME}; listed ")


def test_start_check_judges_each_entrys_newest_build(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = list_clock()
    entry_a, entry_b = pair()
    client = client_listing([a(1, "failure"), b(2, "success")])
    assert run(client, tmp_path, clock, [entry_a, entry_b], []) == "problem"
    assert clock.now == 0
    assert result_line(capsys.readouterr().out).startswith(
        f"RESULT: problem {A_NAME}; listed "
    )


# --- main() with --issues ---

NOTE = "note: owner/repo#12: no [coordinator.repos.*] section; watching its GitHub labels only"


class FakeSetup:
    """setup_issues: records its arguments, returns ``watch_list`` and NOTE."""

    def __init__(self, error: str | None = None) -> None:
        self.calls: list[tuple[str, str | None, str | None, Path]] = []
        self.watch_list = WatchList([Entry(A_NAME, 1490, prefix="mcp_coder")], [])
        self.error = error

    def __call__(
        self, text: str, repo: str | None, job: str | None, cwd: Path
    ) -> tuple[Any, list[str]]:
        self.calls.append((text, repo, job, cwd))
        if self.error is not None:
            raise ValueError(self.error)
        return self.watch_list, [NOTE]


def fake_main(
    monkeypatch: pytest.MonkeyPatch, result: str = "idle"
) -> tuple[FakeSetup, list[tuple[Any, Any]], MagicMock]:
    """Fake setup_issues, watch and github_setup; return the fakes."""
    setup = FakeSetup()
    seen: list[tuple[Any, Any]] = []

    def fake_watch(
        _: object, options: Any, log_cache: object = None, **kwargs: Any
    ) -> str:
        seen.append((options, kwargs))
        jenkins_watch.say(f"RESULT: {result}")
        return result

    github_setup = MagicMock(return_value=(None, None))
    monkeypatch.setattr(watch_cli, "make_client", MagicMock)
    monkeypatch.setattr(watch_cli, "setup_issues", setup)
    monkeypatch.setattr(watch_cli, "github_setup", github_setup)
    monkeypatch.setattr(watch_cli, "watch", fake_watch)
    return setup, seen, github_setup


@pytest.mark.parametrize(
    "argv",
    [
        ["--issue", "1", "--issues", "2"],
        ["--issues", "1", "--list"],
        ["--issues", "1", "--inspect", "7"],
    ],
)
def test_issues_with_issue_list_or_inspect_exits_2(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    setup, seen, _ = fake_main(monkeypatch)
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main([*argv, "--job", "A/Executor"])
    assert exc_info.value.code == 2
    assert not setup.calls
    assert not seen


def test_repo_with_issues_is_passed_to_setup_issues(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup, seen, _ = fake_main(monkeypatch)
    assert watch_cli.main(["--repo", "x", "--issues", "1", "--job", "A/Executor"]) == 0
    assert setup.calls == [("1", "x", "A/Executor", Path.cwd())]
    assert len(seen) == 1


def test_setup_issues_error_exits_2_before_the_client(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    make_client = MagicMock()
    monkeypatch.setattr(watch_cli, "make_client", make_client)
    monkeypatch.setattr(
        watch_cli, "setup_issues", FakeSetup(error="--issues: no issue given")
    )
    with pytest.raises(SystemExit) as exc_info:
        watch_cli.main(["--issues", ",", "--job", "A/Executor"])
    assert exc_info.value.code == 2
    make_client.assert_not_called()
    assert "--issues: no issue given" in capsys.readouterr().err


def test_since_help_mentions_issues(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        watch_cli.main(["--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "all builds, --issues or --epic: first report" in help_text


def test_issues_with_since_runs_the_list_watch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup, seen, github_setup = fake_main(monkeypatch)
    argv = ["--issues", "1490", "--since", "30", "--job", "A/Executor"]
    assert watch_cli.main(argv) == 0
    options, kwargs = seen[0]
    assert options.since == 30
    assert options.issue is None
    assert options.pattern == watch_issues.combined_pattern(setup.watch_list.entries)
    assert kwargs == {"issues": setup.watch_list, "epic": None}
    github_setup.assert_not_called()


def test_notes_are_printed_before_the_watch_and_copied_to_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    fake_main(monkeypatch)
    output = tmp_path / "watch_list.out"
    argv = ["--issues", "1490", "--job", "A/Executor", "--output", str(output)]
    assert watch_cli.main(argv) == 0
    lines = output.read_text(encoding="utf-8").splitlines()
    assert lines == capsys.readouterr().out.splitlines()
    assert lines[0].endswith(f"] {NOTE}")
    assert lines[-1].endswith("RESULT: idle")


def test_jenkins_error_with_issues_exits_3(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_main(monkeypatch, result="jenkins-error")
    assert watch_cli.main(["--issues", "1490", "--job", "A/Executor"]) == 3
