"""Tests for the pure parts of the tools/github_traffic scripts."""

import importlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

# Loaded by name: conftest.py puts the tool folder on sys.path at runtime only.
hub_log_report = importlib.import_module("hub_log_report")
live_spenders = importlib.import_module("live_spenders")
unlogged_spend = importlib.import_module("unlogged_spend")
log_input = importlib.import_module("_log_input")

_LOG = Path("github_requests_2026-12-25.log")
_OLD_FORMAT = " | ".join(["2026-12-25T08:01:00.000+01:00", *["x"] * 7]) + "\n"


def _line(
    minute: int, used: str, reset: str = "1798184111", status: str = "200"
) -> str:
    return (
        f"2026-12-25T08:{minute:02d}:00.000+01:00 | host | 42 | abcd1234 | watch | "
        f"GET /user | {status} | core 1 | {used} | {reset} | 5ms | a.b > c.d\n"
    )


def _not_modified(minute: int, used: str) -> str:
    return _line(minute, used, status="304")


_HUB_LOG = Path("hub.log")


def _hub_line(message: str, day: str = "2026-12-25") -> str:
    return f"{day} 08:01:00,123 OUTPUT mcp_coder.hub: {message}\n"


def _requests(*lines: str) -> list[Any]:
    skipped = log_input.Skipped()
    parsed = [unlogged_spend.parse_line(line, _LOG, skipped) for line in lines]
    return [req for req in parsed if req is not None]


def _write_log(folder: Path, day: int, *lines: str) -> None:
    path = folder / f"github_requests_2026-12-{day}.log"
    path.write_text("".join(lines), encoding="utf-8")


class TestParseLine:
    """Which lines are read, and what is recorded for the others."""

    @pytest.mark.parametrize("extra", ["", " | 512", " | 512 | later"])
    def test_fields_after_the_twelfth_are_ignored(self, extra: str) -> None:
        """12, 13 and 14 fields give the same request."""
        skipped = log_input.Skipped()
        line = _line(1, "11").rstrip("\n") + extra + "\r\n"

        request = unlogged_spend.parse_line(line, _LOG, skipped)

        assert request == _requests(_line(1, "11"))[0]
        assert skipped.count(expected=False) == 0
        assert skipped.count(expected=True) == 0

    @pytest.mark.parametrize(
        ("raw", "reason", "expected"),
        [
            ("nonsense\n", "unreadable timestamp", False),
            (
                _line(1, "11").replace("+01:00", ""),
                "unreadable timestamp",
                False,
            ),
            (
                _OLD_FORMAT.replace("2026-12-25", "someday"),
                "unreadable timestamp",
                False,
            ),
            (_OLD_FORMAT, "old 8-field format", True),
            (_line(1, "11").rsplit(" | ", 1)[0], "wrong number of fields", False),
            (_line(1, "many"), "unreadable used or reset", False),
            (_line(1, "11", ""), "unreadable used or reset", False),
            (_line(1, "-", "soon"), "unreadable used or reset", False),
            (_line(1, "\u00b2"), "unreadable used or reset", False),
            (_line(1, "-", "-"), "no rate-limit headers", True),
            (_line(1, "11", "-"), "no rate-limit headers", True),
        ],
    )
    def test_left_out_line_is_recorded(
        self, raw: str, reason: str, expected: bool
    ) -> None:
        """Every left-out line has a reason, as a warning or as a note."""
        skipped = log_input.Skipped()

        assert unlogged_spend.parse_line(raw, _LOG, skipped) is None
        assert skipped.reasons(expected=expected) == f"{reason}: 1"
        assert skipped.count(expected=not expected) == 0

    @pytest.mark.parametrize("raw", ["", "\n", "  \r\n"])
    def test_blank_line_is_ignored(self, raw: str) -> None:
        """A blank line is neither a request nor left out."""
        skipped = log_input.Skipped()

        assert unlogged_spend.parse_line(raw, _LOG, skipped) is None
        assert skipped.count(expected=False) == 0
        assert skipped.count(expected=True) == 0


class TestMain:
    """What ``unlogged_spend.main`` says about the lines it cannot use."""

    def test_one_summary_over_all_files(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Lines left out in several files are counted in one warning."""
        _write_log(tmp_path, 24, "nonsense\n", _line(1, "11"))
        _write_log(tmp_path, 25, "nonsense\n", _line(2, "12"))

        assert unlogged_spend.main(["--dir", str(tmp_path)]) == 0

        assert capsys.readouterr().err == (
            "Warning: 2 line(s) left out (unreadable timestamp: 2) in "
            "github_requests_2026-12-24.log, github_requests_2026-12-25.log\n"
        )

    def test_only_unreadable_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A log with unreadable lines is not reported as empty."""
        _write_log(tmp_path, 25, "nonsense\n", _OLD_FORMAT)

        assert unlogged_spend.main(["--dir", str(tmp_path)]) == 1

        err = capsys.readouterr().err
        assert err.startswith(f"Lines found but not readable in {tmp_path}\n")
        assert "Warning: 1 line(s) left out (unreadable timestamp: 1)" in err
        assert "Note: 1 line(s) left out (old 8-field format: 1)" in err

    def test_only_expected_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Lines left out by design are counted in the message itself."""
        _write_log(tmp_path, 25, _OLD_FORMAT, _line(1, "-", "-"))

        assert unlogged_spend.main(["--dir", str(tmp_path)]) == 1

        assert capsys.readouterr().err == (
            "2 lines found, none usable (old 8-field format: 1, "
            f"no rate-limit headers: 1) in {tmp_path}\n"
        )

    def test_no_lines(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """A folder without lines says so."""
        _write_log(tmp_path, 25, "\n")

        assert unlogged_spend.main(["--dir", str(tmp_path)]) == 1

        assert capsys.readouterr().err == f"No traffic-log lines in {tmp_path}\n"

    def test_unreadable_file_is_not_called_unreadable_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A file that cannot be read is named in the warning."""
        (tmp_path / "github_requests_2026-12-25.log").mkdir()

        assert unlogged_spend.main(["--dir", str(tmp_path)]) == 1

        err = capsys.readouterr().err
        assert err.startswith(f"No traffic-log lines in {tmp_path}\n")
        assert "Warning: 1 file(s) left out" in err

    def test_warnings_are_counted_before_the_filters(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """``--resource`` does not reduce what is reported as left out."""
        _write_log(tmp_path, 25, "nonsense\n", _line(1, "11"))

        assert unlogged_spend.main(["--dir", str(tmp_path), "--resource", "x"]) == 0

        captured = capsys.readouterr()
        assert "# x: 0 logged requests" in captured.out
        assert "Warning: 1 line(s) left out" in captured.err


class TestUnloggedSpend:
    """Logged / unlogged split."""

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


class TestNotModified:
    """304 answers are free: shown apart from the logged spend."""

    def test_not_in_logged_processes_or_tokens(self) -> None:
        """Only the paying line counts as logged."""
        requests = _requests(_line(1, "11"), _not_modified(2, "11"))

        (window,) = unlogged_spend.build_windows(requests, 10)

        assert sum(window.logged.values()) == 1
        assert sum(window.not_modified.values()) == 1
        assert sum(window.processes.values()) == 1
        assert sum(window.tokens.values()) == 1
        assert sum(window.unlogged.values()) == 0

    @pytest.mark.parametrize("minute", [1, 3])
    def test_unlogged_with_304_before_and_after_its_paying_line(
        self, minute: int
    ) -> None:
        """The log order of a 304 line and its paying line changes nothing."""
        requests = _requests(
            _line(1, "11"), _not_modified(minute, "15"), _line(2, "15")
        )

        (window,) = unlogged_spend.build_windows(requests, 10)

        assert sum(window.unlogged.values()) == 3
        assert window.spent == 15

    def test_unmatched_value_counts_as_unlogged(self) -> None:
        """A counter only a 304 line shows was paid by requests not logged."""
        requests = _requests(_line(1, "11"), _not_modified(2, "14"))

        (window,) = unlogged_spend.build_windows(requests, 10)

        assert sum(window.unlogged.values()) == 3

    def test_first_in_window_paid_nothing_itself(self) -> None:
        """All of its counter was spent before it."""
        requests = _requests(_not_modified(1, "11"), _line(2, "12"))

        (window,) = unlogged_spend.build_windows(requests, 10)

        assert window.before_first == 11
        assert sum(window.unlogged.values()) == 0

    def test_rhythm_with_a_304_as_the_later_line(self) -> None:
        """The later line's own cost is not subtracted when it is free."""
        later = _not_modified(1, "20").replace(":00.000", ":03.000")
        requests = _requests(_line(1, "11"), later)

        assert unlogged_spend.unlogged_rhythm(requests) == {0: 9}

    def test_slot_with_only_304_lines_is_printed(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Its row shows no logged request and the number of 304 answers."""
        requests = _requests(_line(1, "11"), _not_modified(13, "11"))
        (window,) = unlogged_spend.build_windows(requests, 10)

        unlogged_spend.print_window(window)

        out = capsys.readouterr().out
        assert "spent 11, logged 1 (9%), 304 answers 1\n" in out
        rows = [line.split() for line in out.splitlines()]
        assert ["slot", "logged", "unlogged", "304"] in rows
        slot = unlogged_spend.slot_of(requests[1].ts, 10)
        assert [f"{slot:%m-%d}", f"{slot:%H:%M}", "0", "0", "1"] in rows

    def test_main_shows_304_apart(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Header and rhythm section leave the 304 line out of the logged number."""
        _write_log(tmp_path, 25, _line(1, "11"), _not_modified(2, "11"))

        assert unlogged_spend.main(["--dir", str(tmp_path)]) == 0

        out = capsys.readouterr().out
        assert "# core: 1 logged requests, 1 answered with 304\n" in out
        rhythm = out.split("## Spend by second of the minute")[1]
        rows = [line.split() for line in rhythm.splitlines()]
        assert [":00", "1", "0", "0%"] in rows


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

    @pytest.mark.parametrize(
        "raw",
        [
            "Traceback (most recent call last):\n",
            '  File "x.py", line 1\n',
            "ValueError: boom\n",
            "\n",
        ],
    )
    def test_continuation_lines_are_ignored(self, raw: str) -> None:
        """Lines without a date are neither records nor left out."""
        skipped = log_input.Skipped()

        assert hub_log_report.parse_record(raw, _HUB_LOG, skipped) is None
        assert skipped.count(expected=False) == 0
        assert skipped.count(expected=True) == 0

    @pytest.mark.parametrize(
        ("raw", "reason"),
        [
            ("2026-12-25T08:01:00 OUTPUT x: secret\n", "unknown format"),
            (_hub_line("secret", day="2026-02-30"), "unreadable timestamp"),
        ],
    )
    def test_dated_unreadable_line_is_recorded(self, raw: str, reason: str) -> None:
        """A line that starts like a record and is none gets a reason."""
        skipped = log_input.Skipped()

        assert hub_log_report.parse_record(raw, _HUB_LOG, skipped) is None
        assert skipped.reasons(expected=False) == f"{reason}: 1"


class TestHubLogReportMain:
    """What ``hub_log_report.main`` says about the lines it cannot use."""

    def test_warns_and_uses_the_good_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The warning holds no line content; readable records are reported."""
        log = tmp_path / "hub.log"
        log.write_text(
            _hub_line("mcp-coder hub 1.2.3")
            + "Traceback (most recent call last):\n"
            + "2026-12-25 secret\n"
            + _hub_line("secret", day="2026-02-30"),
            encoding="utf-8",
        )

        assert hub_log_report.main(["--log", str(log)]) == 0

        captured = capsys.readouterr()
        assert "mcp-coder hub 1.2.3" in captured.out
        assert captured.err == (
            "Warning: 2 line(s) left out "
            "(unknown format: 1, unreadable timestamp: 1) in hub.log\n"
        )

    def test_only_unreadable_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A log with lines but no record is not reported as empty."""
        log = tmp_path / "hub.log"
        log.write_text("2026-12-25 secret\n", encoding="utf-8")

        assert hub_log_report.main(["--log", str(log)]) == 1

        assert capsys.readouterr().err == (
            "Warning: 1 line(s) left out (unknown format: 1) in hub.log\n"
            f"Lines found but not readable in {log}\n"
        )

    def test_no_lines(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """A log of blank lines has no records."""
        log = tmp_path / "hub.log"
        log.write_text("\n  \n", encoding="utf-8")

        assert hub_log_report.main(["--log", str(log)]) == 1

        assert capsys.readouterr().err == f"No log records in {log}\n"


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
        assert live_spenders.logged_between(requests, before, after) == (1, 0)

    def test_logged_between_counts_304_answers_apart(self) -> None:
        """A 304 answer may show the counter of the earlier read."""
        requests = _requests(
            _not_modified(1, "9"),
            _not_modified(1, "10"),
            _line(1, "11"),
            _not_modified(1, "11"),
            _not_modified(1, "15"),
        )
        before, after = (10, 1798184111), (15, 1798184111)
        assert live_spenders.logged_between(requests, before, after) == (1, 2)

    def test_parse_budget(self) -> None:
        """Header names match in any case; a missing one gives None."""
        text = "HTTP/2.0 200 OK\r\nX-Ratelimit-Reset: 99\r\nX-Ratelimit-Used: 7\r\n"
        assert live_spenders.parse_budget(text) == (7, 99)
        assert live_spenders.parse_budget("HTTP/2.0 200 OK\r\n") is None


class TestWatchReport:
    """``watch`` reports the lines of its last log read only."""

    @staticmethod
    def _fake(
        monkeypatch: pytest.MonkeyPatch,
        folder: Path,
        budget: tuple[int, int] | None,
    ) -> None:
        clock = [0.0]

        def sleep(seconds: float) -> None:
            clock[0] += seconds

        monkeypatch.setattr(live_spenders.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(live_spenders.time, "sleep", sleep)
        monkeypatch.setattr(live_spenders, "read_budget", lambda quiet=False: budget)
        monkeypatch.setattr(live_spenders, "connected_pids", lambda _addresses: set())
        monkeypatch.setattr(live_spenders, "note_gh_runs", lambda runs: None)
        monkeypatch.setattr(live_spenders, "github_addresses", set)
        monkeypatch.setattr(live_spenders, "DEFAULT_DIR", folder)

    def test_reports_once(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Several reads of the same log give one warning."""
        _write_log(tmp_path, 25, "nonsense\n")
        self._fake(monkeypatch, tmp_path, (10, 1798184111))

        live_spenders.watch(3, 1, {})

        captured = capsys.readouterr()
        assert captured.out.count("spent by others") == 3
        assert captured.err == (
            "Warning: 1 line(s) left out (unreadable timestamp: 1) in "
            "github_requests_2026-12-25.log\n"
        )

    def test_total_shows_logged_and_304_answers(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The step lines and the total count 304 answers apart."""
        _write_log(tmp_path, 25, _line(1, "11"), _not_modified(1, "11"))
        self._fake(monkeypatch, tmp_path, (10, 1798184111))
        reads = iter([(10, 1798184111), (13, 1798184111)])
        monkeypatch.setattr(
            live_spenders, "read_budget", lambda quiet=False: next(reads)
        )

        live_spenders.watch(1, 1, {})

        out = capsys.readouterr().out
        assert "logged    1 " in out
        assert "logged 1, unlogged 1, 304 answers 1\n" in out

    def test_says_when_the_log_was_never_read(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Without a budget the log is not read, which is not "nothing left out"."""
        self._fake(monkeypatch, tmp_path, None)

        live_spenders.watch(2, 1, {})

        assert capsys.readouterr().err == (
            "Traffic log not read: no two budget reads of one window\n"
        )
