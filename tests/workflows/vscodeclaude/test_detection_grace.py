"""Tests for the age / grace signals of ``gather_signals`` and ``launch_grace_end``.

Every ``gather_signals`` test mocks the detection helpers, so no real VSCode is
required. ``within_grace`` is computed here as a plain bool.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mcp_coder.workflows.vscodeclaude.detection import (
    LAUNCH_GRACE_SECONDS,
    gather_signals,
    launch_grace_end,
)
from tests.workflows.vscodeclaude._detection_helpers import (
    _force_windows,
    _session,
    _snapshot,
    _stub_pid_alive,
)


class TestGatherSignalsGrace:
    """within_grace is a plain bool: age < LAUNCH_GRACE_SECONDS."""

    def test_within_grace_true(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A just-launched session is within grace."""
        folder = str(tmp_path)
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(folder, started_at=(now - timedelta(seconds=5)).isoformat())

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.within_grace is True
        assert signals.age_seconds < 60.0

    def test_within_grace_false(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An old session is outside grace."""
        folder = str(tmp_path)
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            folder, started_at=(now - timedelta(seconds=600)).isoformat()
        )

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.within_grace is False
        assert signals.age_seconds >= 60.0

    def test_unparseable_started_at_is_infinite_age(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A bad started_at yields infinite age and not within grace."""
        folder = str(tmp_path)
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        session = _session(folder, started_at="not-a-date")

        signals = gather_signals(session, _snapshot())

        assert signals.within_grace is False
        assert signals.age_seconds == float("inf")


class TestGatherSignalsRestartGrace:
    """Age and grace run from the later of started_at and restarted_at."""

    def test_recent_restart_is_within_grace(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Old started_at + restarted_at 10 s ago -> age ~10 s, within grace."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            str(tmp_path), started_at=(now - timedelta(hours=2)).isoformat()
        )
        session["restarted_at"] = (now - timedelta(seconds=10)).isoformat()

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.age_seconds == pytest.approx(10.0)
        assert signals.within_grace is True

    def test_no_restarted_at_uses_started_at(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without restarted_at, age comes from started_at."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            str(tmp_path), started_at=(now - timedelta(seconds=600)).isoformat()
        )

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.age_seconds == pytest.approx(600.0)
        assert signals.within_grace is False

    def test_unparseable_restarted_at_uses_started_at(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A bad restarted_at is ignored."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            str(tmp_path), started_at=(now - timedelta(seconds=600)).isoformat()
        )
        session["restarted_at"] = "not-a-date"

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.age_seconds == pytest.approx(600.0)
        assert signals.within_grace is False

    def test_unparseable_started_at_with_recent_restart(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A valid restarted_at wins when started_at is unparseable."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(str(tmp_path), started_at="not-a-date")
        session["restarted_at"] = (now - timedelta(seconds=5)).isoformat()

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.age_seconds == pytest.approx(5.0)
        assert signals.within_grace is True

    def test_naive_started_at_with_aware_restarted_at(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Naive started_at + aware restarted_at -> no error, age from restart."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(str(tmp_path), started_at="2026-06-26T00:00:00")
        session["restarted_at"] = (now - timedelta(seconds=10)).isoformat()

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.age_seconds == pytest.approx(10.0)
        assert signals.within_grace is True


class TestGatherSignalsInactiveSeconds:
    """inactive_seconds = min(age since inactive_since, session age)."""

    def test_no_stamp_is_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            str(tmp_path), started_at=(now - timedelta(hours=2)).isoformat()
        )

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.inactive_seconds is None

    def test_stamp_age(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Stamp 10 min ago on an old session -> ~600 s."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            str(tmp_path), started_at=(now - timedelta(hours=2)).isoformat()
        )
        session["inactive_since"] = (now - timedelta(minutes=10)).isoformat()

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.inactive_seconds == pytest.approx(600.0)

    def test_capped_by_later_restart(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Stamp 10 min ago, restarted 2 min ago -> ~120 s."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            str(tmp_path), started_at=(now - timedelta(hours=2)).isoformat()
        )
        session["restarted_at"] = (now - timedelta(minutes=2)).isoformat()
        session["inactive_since"] = (now - timedelta(minutes=10)).isoformat()

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.inactive_seconds == pytest.approx(120.0)

    def test_naive_started_at_with_aware_stamp(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Naive started_at + aware stamp -> no error, value from the stamp."""
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(str(tmp_path), started_at="2026-06-26T00:00:00")
        session["inactive_since"] = (now - timedelta(minutes=10)).isoformat()

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.inactive_seconds == pytest.approx(600.0)

    def test_unparseable_stamp_is_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            str(tmp_path), started_at=(now - timedelta(hours=2)).isoformat()
        )
        session["inactive_since"] = "not-a-date"

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.inactive_seconds is None


class TestLaunchGraceEnd:
    """When a session's launch grace ends."""

    NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def _session(self, **times: str) -> dict[str, str]:
        return {"folder": "C:/w/a_1", **times}

    def test_in_grace_ends_grace_seconds_after_the_later_start(self) -> None:
        session = self._session(
            started_at=(self.NOW - timedelta(hours=1)).isoformat(),
            restarted_at=(self.NOW - timedelta(seconds=20)).isoformat(),
        )
        end = launch_grace_end(session, self.NOW)  # type: ignore[arg-type]
        assert end == self.NOW + timedelta(seconds=LAUNCH_GRACE_SECONDS - 20)

    def test_past_grace_or_without_timestamps_is_none(self) -> None:
        old = self._session(started_at=(self.NOW - timedelta(hours=1)).isoformat())
        assert launch_grace_end(old, self.NOW) is None  # type: ignore[arg-type]
        assert launch_grace_end(self._session(), self.NOW) is None  # type: ignore[arg-type]
