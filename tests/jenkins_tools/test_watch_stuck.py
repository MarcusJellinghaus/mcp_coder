"""Unit tests for mcp_coder.jenkins_tools.watch_stuck (pure; the waiting check faked)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.console_log import IssueRead
from mcp_coder.jenkins_operations.label_mismatch import MismatchResult
from mcp_coder.jenkins_tools.watch_issues import Entry
from mcp_coder.jenkins_tools.watch_labels import load_labels
from mcp_coder.jenkins_tools.watch_stuck import _finished, stuck_check

T0 = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
BUSY = "status-06:implementing"
DISPATCH = "status-05:plan-ready"
LABELS = load_labels()


def minutes(value: float) -> datetime:
    """Return T0 plus ``value`` minutes."""
    return T0 + timedelta(minutes=value)


def build(
    number: int,
    status: str = "success",
    step: str = "implement",
    start: float = 0,
    length: float | None = 10,
    name: str | None = None,
) -> BuildInfo:
    """Return a build of issue 43 starting ``start`` minutes after T0."""
    return BuildInfo(
        job_path="Windows-Agents/Executor",
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status=status,
        timestamp=minutes(start),
        duration_ms=None if length is None else int(length * 60_000),
        url="",
        display_name=(name if name is not None else f"repo - #43 - {step} - #{number}"),
    )


def entry(
    shown: list[str] | None,
    first_seen: float | None = 0,
    read: float | None = 1,
) -> Entry:
    """Return an entry of issue 43 with the given label, first-seen and read times."""
    result = Entry("", 43, prefix="repo")
    result.shown = shown
    result.status_first_seen_at = None if first_seen is None else minutes(first_seen)
    if read is not None:
        result.last_read = IssueRead(
            list(shown or []), False, None, read_at=minutes(read)
        )
    return result


class Waiting:
    """Recording fake of repo.waiting bound to the client."""

    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.calls = 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.answer


def test_busy_label_without_builds_after_grace_is_m1() -> None:
    result = stuck_check(entry([BUSY]), LABELS, [], minutes(5), Waiting(False))
    assert result == MismatchResult("M1", "no build running, label is stuck")


def test_busy_label_within_grace_is_silent() -> None:
    waiting = Waiting(False)
    assert stuck_check(entry([BUSY]), LABELS, [], minutes(2), waiting) is None
    assert waiting.calls == 0


def test_busy_label_after_finished_build_read_after_end_is_m1() -> None:
    # First seen at the build's end (as on_finished sets it): M3 cannot fire.
    result = stuck_check(
        entry([BUSY], first_seen=10, read=12), LABELS, [build(7)], minutes(15), None
    )
    assert result is not None
    assert result.kind == "M1"
    assert result.reason.startswith("no build running, label is stuck")
    assert "; last implement build #7 ended success " in result.reason


def test_busy_label_read_before_build_end_is_silent() -> None:
    result = stuck_check(
        entry([BUSY], first_seen=10, read=9), LABELS, [build(7)], minutes(20), None
    )
    assert result is None


def test_waiting_executor_build_counts_as_own_step_queued() -> None:
    waiting = Waiting(True)
    assert stuck_check(entry([BUSY]), LABELS, [], minutes(5), waiting) is None
    assert waiting.calls == 1


def test_dispatch_label_set_before_build_end_is_m3() -> None:
    waiting = Waiting(True)
    result = stuck_check(
        entry([DISPATCH], first_seen=0, read=12),
        LABELS,
        [build(7)],
        minutes(13),
        waiting,
    )
    assert result == MismatchResult(
        "M3", f"build #7 ended success, label still {DISPATCH}"
    )
    assert waiting.calls == 0


def test_busy_label_set_before_build_end_read_after_is_m3() -> None:
    # Crash case: the build ended without moving the busy label on.
    waiting = Waiting(True)
    result = stuck_check(
        entry([BUSY], first_seen=0, read=12),
        LABELS,
        [build(7)],
        minutes(13),
        waiting,
    )
    assert result == MismatchResult("M3", f"build #7 ended success, label still {BUSY}")
    assert waiting.calls == 0


def test_busy_label_set_before_build_end_read_before_is_silent() -> None:
    result = stuck_check(
        entry([BUSY], first_seen=0, read=9), LABELS, [build(7)], minutes(13), None
    )
    assert result is None


def test_build_ending_on_its_start_label_is_not_m3() -> None:
    # on_finished sets first-seen to max(old first-seen, build end) = build end.
    first_seen = max(minutes(0), minutes(10))
    item = entry([DISPATCH], first_seen=None, read=12)
    item.status_first_seen_at = first_seen
    result = stuck_check(item, LABELS, [build(7)], minutes(20), None)
    assert result == MismatchResult("waiting", "waiting: executors unknown")


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (False, MismatchResult("waiting", "waiting: executors unknown")),
        (True, None),
    ],
)
def test_pickup_label_waits(answer: bool, expected: MismatchResult | None) -> None:
    waiting = Waiting(answer)
    assert stuck_check(entry([DISPATCH]), LABELS, [], minutes(1), waiting) == expected
    assert waiting.calls == 1


@pytest.mark.parametrize(
    ("label", "kind"),
    [(BUSY, "M1"), (DISPATCH, "waiting")],
)
def test_without_executor_job_the_first_result_stays(label: str, kind: str) -> None:
    result = stuck_check(entry([label]), LABELS, [], minutes(5), None)
    assert result is not None
    assert result.kind == kind


@pytest.mark.parametrize("label", ["status-10:pr-created", "status-07:code-review"])
def test_follow_up_and_human_labels_are_silent(label: str) -> None:
    waiting = Waiting(False)
    assert stuck_check(entry([label]), LABELS, [build(7)], minutes(60), waiting) is None
    assert waiting.calls == 0


@pytest.mark.parametrize(
    "item",
    [
        entry([BUSY], first_seen=None),
        entry([]),
        entry(None),
        entry([BUSY, DISPATCH]),
    ],
    ids=["no-first-seen", "empty", "none", "two-labels"],
)
def test_no_single_label_or_first_seen_is_silent(item: Entry) -> None:
    waiting = Waiting(False)
    assert stuck_check(item, LABELS, [], minutes(60), waiting) is None
    assert waiting.calls == 0


def test_finished_skips_running_unknown_and_unnamed_builds() -> None:
    builds = [
        build(9, status="running", length=None),
        build(8, status="unknown"),
        build(6, name="#6"),
        build(5, length=None),
    ]
    assert not _finished(builds)


def test_finished_keeps_the_newest_build_per_step() -> None:
    builds = [
        build(9, status="failure", start=20),
        build(8, step="create-plan", start=10),
        build(7, start=0),
    ]
    finished = _finished(builds)
    assert set(finished) == {"implement", "create-plan"}
    newest = finished["implement"]
    assert (newest.number, newest.result) == (9, "failure")
    assert newest.start == minutes(20)
    assert newest.end == minutes(30)
    assert newest.busy_label == BUSY
