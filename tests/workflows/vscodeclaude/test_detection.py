"""Tests for the detection snapshot + ``gather_signals`` (IO/Windows boundary).

These exercise the only place that touches psutil/win32. Every test mocks the
detection helpers, so no real VSCode is required. The key behaviours under test:

- ``folder_exists`` and ``pid_alive`` are gathered independently (R6) — a live
  process for a deleted folder is still reachable (zombie precursor);
- ``directory_empty`` / ``within_grace`` are computed here as plain bools;
- ``capture_detection_snapshot`` refreshes all three caches once and freezes
  the result into immutable tuples.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.workflows.vscodeclaude.assessment_layers import assess_liveness
from mcp_coder.workflows.vscodeclaude.detection import (
    capture_detection_snapshot,
    clear_vscode_window_cache,
    gather_signals,
)
from mcp_coder.workflows.vscodeclaude.types import LivenessRule, LivenessVerdict
from tests.workflows.vscodeclaude._detection_helpers import (
    DETECTION,
    _force_windows,
    _session,
    _snapshot,
    _stub_pid_alive,
)


class TestGatherSignalsToVerdict:
    """End-to-end ``gather_signals`` -> ``assess_liveness`` on the Windows path."""

    def test_title_match_is_active(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A bound window title -> ACTIVE(TITLE)."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            window_titles=(
                (100, "[#38 code-review] Fix - mcp_coder - Visual Studio Code"),
            ),
        )

        verdict = assess_liveness(gather_signals(_session(folder), snapshot))

        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.TITLE)

    def test_within_grace_title_miss_pid_alive_is_active(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Within grace, title miss + live stored PID -> ACTIVE(PID)."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, True)
        now = datetime.now(UTC)
        session = _session(
            folder,
            vscode_pid=28036,
            started_at=(now - timedelta(seconds=5)).isoformat(),
        )

        signals = gather_signals(session, _snapshot(captured_at=now))

        assert signals.within_grace is True
        assert assess_liveness(signals) == LivenessVerdict(
            active=True, rule=LivenessRule.PID
        )

    def test_within_grace_title_miss_cmdline_match_is_active(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Within grace, title miss + dead PID + cmdline match -> ACTIVE(CMDLINE)."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        now = datetime.now(UTC)
        session = _session(
            folder,
            vscode_pid=28036,
            started_at=(now - timedelta(seconds=5)).isoformat(),
        )
        snapshot = _snapshot(
            processes=({"pid": 54321, "cmdline_lower": f"code.exe {folder.lower()}"},),
            captured_at=now,
        )

        signals = gather_signals(session, snapshot)

        assert signals.within_grace is True
        assert signals.found_pid == 54321
        assert assess_liveness(signals) == LivenessVerdict(
            active=True, rule=LivenessRule.CMDLINE
        )

    def test_folder_missing_all_miss_is_inactive(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing folder with no title/pid/cmdline -> INACTIVE(NO_ARTIFACTS)."""
        folder = str(tmp_path / "gone")
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)

        verdict = assess_liveness(gather_signals(_session(folder), _snapshot()))

        assert verdict == LivenessVerdict(active=False, rule=LivenessRule.NO_ARTIFACTS)


class TestGatherSignalsIndependence:
    """R6: folder_exists and pid_alive are gathered independently."""

    def test_zombie_live_pid_for_missing_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing folder but a live stored PID -> pid_alive still computed."""
        folder = str(tmp_path / "gone")
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, True)
        snapshot = _snapshot()

        signals = gather_signals(_session(folder, vscode_pid=4321), snapshot)

        assert signals.folder_exists is False
        assert signals.pid_alive is True

    def test_zombie_cmdline_for_missing_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing folder but a cmdline reference -> cmdline_match still computed."""
        folder = str(tmp_path / "gone")
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            processes=({"pid": 7, "cmdline_lower": f"code {folder.lower()}"},),
        )

        signals = gather_signals(_session(folder), snapshot)

        assert signals.folder_exists is False
        assert signals.cmdline_match is True
        assert signals.found_pid == 7


class TestGatherSignalsDirectoryEmpty:
    """directory_empty is a plain bool computed at the IO boundary."""

    def test_empty_existing_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Empty existing folder -> directory_empty True."""
        folder_path = tmp_path / "empty"
        folder_path.mkdir()
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)

        signals = gather_signals(_session(str(folder_path)), _snapshot())

        assert signals.folder_exists is True
        assert signals.directory_empty is True

    def test_non_empty_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Non-empty folder -> directory_empty False."""
        folder_path = tmp_path / "work"
        folder_path.mkdir()
        (folder_path / "file.txt").write_text("x", encoding="utf-8")
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)

        signals = gather_signals(_session(str(folder_path)), _snapshot())

        assert signals.folder_exists is True
        assert signals.directory_empty is False

    def test_missing_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing folder -> directory_empty False (folder doesn't exist)."""
        folder = str(tmp_path / "missing")
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)

        signals = gather_signals(_session(folder), _snapshot())

        assert signals.folder_exists is False
        assert signals.directory_empty is False


class TestCaptureDetectionSnapshot:
    """capture_detection_snapshot refreshes all three caches once and freezes."""

    def test_refreshes_each_cache_once_and_freezes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Each refresher is called once; result holds frozen tuples/frozenset."""
        calls: list[str] = []

        def fake_processes(refresh: bool = False) -> list[dict[str, object]]:
            calls.append(f"processes:{refresh}")
            return [{"pid": 1, "cmdline_lower": "code.exe foo"}]

        def fake_titles(refresh: bool = False) -> tuple[list[tuple[int, str]], bool]:
            calls.append(f"titles:{refresh}")
            return [(1, "[#38 x] foo")], True

        def fake_pids() -> set[int]:
            calls.append("pids")
            return {1, 2}

        monkeypatch.setattr(f"{DETECTION}._get_vscode_processes", fake_processes)
        monkeypatch.setattr(f"{DETECTION}._get_vscode_window_titles", fake_titles)
        monkeypatch.setattr(f"{DETECTION}._get_vscode_pids", fake_pids)

        snapshot = capture_detection_snapshot()

        assert calls == ["processes:True", "titles:True", "pids"]
        assert isinstance(snapshot.processes, tuple)
        assert isinstance(snapshot.window_titles, tuple)
        assert isinstance(snapshot.pids, frozenset)
        assert snapshot.pids == frozenset({1, 2})
        assert snapshot.window_titles == ((1, "[#38 x] foo"),)
        assert snapshot.window_enum_ok is True
        assert isinstance(snapshot.captured_at, datetime)

    def test_enum_failure_sets_window_enum_ok_false(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """EnumWindows raising -> snapshot.window_enum_ok is False."""
        _force_windows(monkeypatch)
        fake_win32gui = MagicMock()
        fake_win32gui.EnumWindows.side_effect = RuntimeError("boom")
        monkeypatch.setattr(f"{DETECTION}.win32gui", fake_win32gui, raising=False)
        monkeypatch.setattr(f"{DETECTION}._get_vscode_processes", lambda **_: [])
        monkeypatch.setattr(f"{DETECTION}._get_vscode_pids", lambda: {1})

        snapshot = capture_detection_snapshot()
        clear_vscode_window_cache()

        assert snapshot.window_titles == ()
        assert snapshot.window_enum_ok is False

    def test_without_win32gui_window_enum_ok_false(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No win32gui -> snapshot.window_enum_ok is False."""
        _force_windows(monkeypatch, enabled=False)
        monkeypatch.setattr(f"{DETECTION}._get_vscode_processes", lambda **_: [])
        monkeypatch.setattr(f"{DETECTION}._get_vscode_pids", set)

        snapshot = capture_detection_snapshot()

        assert snapshot.window_enum_ok is False
