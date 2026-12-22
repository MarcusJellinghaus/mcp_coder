"""Tests for ``TurnClock``: pause windows, inactivity decision, overall cap.

Time comes from a fake ``now`` that returns the values of a list in order, and
the approval count from a settable counter, so no test sleeps or starts a thread.
"""

from __future__ import annotations

from mcp_coder.llm.providers.langchain._turn_clock import TurnClock


class FakeNow:
    """Return the queued times in order; the last one repeats."""

    def __init__(self, *times: float) -> None:
        self._times = list(times)

    def __call__(self) -> float:
        if len(self._times) > 1:
            return self._times.pop(0)
        return self._times[0]


class Pending:
    """Settable approval counter standing in for ``ApprovalBridge.pending``."""

    def __init__(self) -> None:
        self.count = 0

    def __call__(self) -> int:
        return self.count


def test_no_pending_elapsed_follows_now_and_inactivity_expires() -> None:
    clock = TurnClock(100, Pending(), now=FakeNow(0.0, 7.0, 12.0))

    clock.begin_wait()
    assert clock.inactivity_expired() is True  # consumes 7.0
    assert clock.elapsed() == 12.0


def test_open_pause_during_wait_does_not_expire() -> None:
    pending = Pending()
    clock = TurnClock(100, pending, now=FakeNow(0.0, 5.0))

    clock.begin_wait()
    pending.count = 1
    assert clock.inactivity_expired() is False


def test_pause_opened_and_closed_inside_one_wait_does_not_expire() -> None:
    pending = Pending()
    clock = TurnClock(100, pending, now=FakeNow(0.0, 2.0, 4.0, 40.0))

    clock.begin_wait()
    pending.count = 1
    clock.sync_pause()  # opens at 2.0
    pending.count = 0
    clock.sync_pause()  # closes at 4.0
    assert clock.inactivity_expired() is False  # same wait, epoch moved

    clock.begin_wait()
    assert clock.inactivity_expired() is True  # pause-free wait


def test_closed_pause_is_deducted_from_elapsed() -> None:
    pending = Pending()
    clock = TurnClock(100, pending, now=FakeNow(0.0, 10.0, 25.0, 30.0))

    pending.count = 1
    clock.sync_pause()  # opens at 10.0
    pending.count = 0
    clock.sync_pause()  # closes at 25.0
    assert clock.elapsed() == 15.0  # 30 - 15 paused


def test_open_pause_is_deducted_from_elapsed() -> None:
    pending = Pending()
    clock = TurnClock(100, pending, now=FakeNow(0.0, 10.0, 30.0))

    pending.count = 1
    clock.sync_pause()  # opens at 10.0
    assert clock.elapsed() == 10.0  # 30 - 20 still open


def test_overall_exceeded_only_after_unpaused_time_passes_overall() -> None:
    pending = Pending()
    clock = TurnClock(10, pending, now=FakeNow(0.0, 2.0, 20.0, 25.0, 29.0))

    pending.count = 1
    clock.sync_pause()  # opens at 2.0
    pending.count = 0
    clock.sync_pause()  # closes at 20.0: 18 paused
    assert clock.overall_exceeded() is False  # 25 - 18 = 7
    assert clock.overall_exceeded() is True  # 29 - 18 = 11


def test_overall_not_exceeded_at_exactly_overall() -> None:
    clock = TurnClock(10, now=FakeNow(0.0, 10.0))

    assert clock.overall_exceeded() is False


def test_pending_none_never_pauses() -> None:
    clock = TurnClock(10, None, now=FakeNow(0.0, 5.0, 11.0))

    clock.begin_wait()
    assert clock.inactivity_expired() is True  # consumes 5.0
    assert clock.overall_exceeded() is True  # 11 > 10
