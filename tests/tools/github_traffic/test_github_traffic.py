"""Tests for the pure parts of the tools/github_traffic scripts."""

import importlib
from datetime import UTC, datetime, timedelta
from typing import Any

# Loaded by name: conftest.py puts the tool folder on sys.path at runtime only.
hub_log_report = importlib.import_module("hub_log_report")
live_spenders = importlib.import_module("live_spenders")
unlogged_spend = importlib.import_module("unlogged_spend")


def _line(minute: int, used: str, reset: str = "1798184111") -> str:
    return (
        f"2026-12-25T08:{minute:02d}:00.000+01:00 | host | 42 | abcd1234 | watch | "
        f"GET /user | 200 | core 1 | {used} | {reset} | 5ms | a.b > c.d\n"
    )


def _requests(*lines: str) -> list[Any]:
    parsed = [unlogged_spend.parse_line(line) for line in lines]
    return [req for req in parsed if req is not None]


class TestUnloggedSpend:
    """Logged / unlogged split."""

    def test_parse_line_skips_lines_without_counters(self) -> None:
        """A line without rate-limit headers, or of another format, is dropped."""
        assert unlogged_spend.parse_line(_line(1, "-", "-")) is None
        assert unlogged_spend.parse_line("nonsense\n") is None

    def test_jump_of_used_counts_as_unlogged(self) -> None:
        """Requests between two lines are booked in the slot revealing them."""
        requests = _requests(_line(1, "11"), _line(2, "12"), _line(13, "100"))
        windows = unlogged_spend.build_windows(requests, 10)
        assert len(windows) == 1
        window = windows[0]
        assert window.before_first == 10
        assert window.spent == 100
        assert sorted(window.logged.values()) == [1, 2]
        assert sum(window.unlogged.values()) == 87

    def test_out_of_order_lines_add_no_unlogged_spend(self) -> None:
        """Parallel requests logged in swapped order still explain each other."""
        requests = _requests(_line(1, "5"), _line(1, "7"), _line(2, "6"))
        windows = unlogged_spend.build_windows(requests, 10)
        assert len(windows) == 1
        assert sum(windows[0].unlogged.values()) == 0

    def test_reset_drift_stays_one_window(self) -> None:
        """Resets a second apart are one window, ten minutes apart are two."""
        requests = _requests(
            _line(1, "5"),
            _line(2, "6", "1798184112"),
            _line(3, "7", "1798184711"),
        )
        assert len(unlogged_spend.build_windows(requests, 10)) == 2

    def test_rhythm_times_only_gaps_between_close_lines(self) -> None:
        """A gap across a minute has no known second and is left out."""
        close = _line(1, "20").replace(":00.000", ":03.000")
        requests = _requests(_line(1, "11"), close, _line(2, "90"))
        assert unlogged_spend.unlogged_rhythm(requests) == {0: 8}


class TestHubLogReport:
    """hub.log parsing."""

    def test_exhausted_window_is_counted_once_from_its_start(self) -> None:
        """Repeated hits of one window keep the first; minutes start at reset - 1 h."""
        hit = datetime(2026, 12, 25, 0, 16, 46, tzinfo=UTC)
        message = "GitHub rate limit hit, stopping: reset at 2026-12-25 00:35:04 UTC"
        records = [
            hub_log_report.Record(ts, "OUTPUT", "x", message)
            for ts in (hit, hit + timedelta(minutes=5))
        ]
        ((first, minutes),) = hub_log_report.exhausted_windows(records)
        assert first == hit
        assert round(minutes) == 42

    def test_continuation_lines_are_skipped(self) -> None:
        """Traceback lines have no timestamp and are no records."""
        assert hub_log_report.parse_record("  File x, line 1\n") is None


class TestLiveSpenders:
    """Header parsing and spend between two reads."""

    def test_spent_between(self) -> None:
        """The later read's own request is left out; a new window gives None."""
        assert live_spenders.spent_between((10, 1000), (15, 1001)) == 4
        assert live_spenders.spent_between((4990, 1000), (3, 4601)) is None
        assert live_spenders.spent_between((10, 4601), (900, 1000)) is None

    def test_logged_between_counts_lines_of_the_same_window(self) -> None:
        """Lines outside the two reads or of another window do not count."""
        requests = _requests(
            _line(1, "10"),
            _line(1, "11"),
            _line(1, "12", "1798184711"),
            _line(1, "15"),
        )
        before, after = (10, 1798184111), (15, 1798184112)
        assert live_spenders.logged_between(requests, before, after) == 1

    def test_parse_budget(self) -> None:
        """Header names match in any case; a missing one gives None."""
        text = "HTTP/2.0 200 OK\r\nX-Ratelimit-Reset: 99\r\nX-Ratelimit-Used: 7\r\n"
        assert live_spenders.parse_budget(text) == (7, 99)
        assert live_spenders.parse_budget("HTTP/2.0 200 OK\r\n") is None
