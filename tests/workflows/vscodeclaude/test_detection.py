"""Tests for the detection snapshot + ``gather_signals`` (IO/Windows boundary).

These exercise the only place that touches psutil/win32. Every test mocks the
detection helpers, so no real VSCode is required. The key behaviours under test:

- ``folder_exists`` and ``pid_alive`` are gathered independently (R6) — a live
  process for a deleted folder is still reachable (zombie precursor);
- ``directory_empty`` / ``within_grace`` are computed here as plain bools;
- ``capture_detection_snapshot`` refreshes all three caches once and freezes
  the result into immutable tuples.
"""

import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import psutil
import pytest

from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    assess_liveness,
    assess_session,
)
from mcp_coder.workflows.vscodeclaude.detection import (
    SETUP_MODULE,
    _scan_setup_folders,
    capture_detection_snapshot,
    clear_vscode_window_cache,
    gather_signals,
)
from mcp_coder.workflows.vscodeclaude.macos_windows import OpenWorkspaces
from mcp_coder.workflows.vscodeclaude.types import (
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    WindowCheck,
)
from tests.workflows.vscodeclaude._detection_helpers import (
    DETECTION,
    _force_windows,
    _session,
    _snapshot,
    _stub_pid_alive,
)
from tests.workflows.vscodeclaude.conftest import make_issue_facts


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


class TestGatherSignalsWindowsUncheckable:
    """``windows_uncheckable`` follows the availability of win32gui only."""

    @pytest.mark.parametrize(
        ("has_win32gui", "window_enum_ok", "expected"),
        [(False, False, True), (True, True, False), (True, False, False)],
        ids=["no win32gui", "win32gui", "enumeration failed"],
    )
    def test_follows_win32gui(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        has_win32gui: bool,
        window_enum_ok: bool,
        expected: bool,
    ) -> None:
        _force_windows(monkeypatch, enabled=has_win32gui)
        _stub_pid_alive(monkeypatch, False)

        signals = gather_signals(
            _session(str(tmp_path)), _snapshot(window_enum_ok=window_enum_ok)
        )

        assert signals.windows_uncheckable is expected


def _scan_for(check: WindowCheck, folder: Path) -> OpenWorkspaces:
    """A scan for which the silent check of ``folder`` answers ``check``."""
    workspace_file = folder.parent / f"{folder.name}.code-workspace"
    targets = (
        frozenset({os.path.realpath(workspace_file).casefold()})
        if check == "possibly_open"
        else frozenset()
    )
    return OpenWorkspaces(targets, check != "cant_tell", None)


class TestGatherSignalsMacOSWindowCheck:
    """The silent macOS check decides whether DELETE / RESTART are held."""

    @pytest.mark.parametrize(
        ("check", "uncheckable"),
        [("closed", False), ("possibly_open", False), ("cant_tell", True)],
    )
    def test_window_check_sets_signals(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        check: WindowCheck,
        uncheckable: bool,
    ) -> None:
        folder = tmp_path / "work"
        folder.mkdir()
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)

        signals = gather_signals(
            _session(str(folder)),
            _snapshot(open_workspaces=_scan_for(check, folder)),
        )

        assert signals.window_check == check
        assert signals.windows_uncheckable is uncheckable

    def test_no_scan_leaves_window_check_unset(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)

        signals = gather_signals(_session(str(tmp_path)), _snapshot())

        assert signals.window_check is None
        assert signals.windows_uncheckable is True

    @pytest.mark.parametrize(
        ("stale", "action"),
        [(True, SessionAction.DELETE), (False, SessionAction.RESTART)],
        ids=["delete", "restart"],
    )
    @pytest.mark.parametrize(
        ("check", "inactive", "acts"),
        [
            ("closed", timedelta(minutes=6), True),
            ("closed", timedelta(minutes=1), False),
            # The decision stands; the window asker confirms it before acting.
            ("possibly_open", timedelta(minutes=6), True),
            ("cant_tell", timedelta(minutes=6), False),
        ],
        ids=["closed", "closed too recent", "possibly open", "can't tell"],
    )
    def test_action_follows_window_check(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        stale: bool,
        action: SessionAction,
        check: WindowCheck,
        inactive: timedelta,
        acts: bool,
    ) -> None:
        folder = tmp_path / "work"
        folder.mkdir()
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        session = _session(str(folder))
        session["inactive_since"] = (datetime.now(UTC) - inactive).isoformat()

        assessment = assess_session(
            folder=str(folder),
            signals=gather_signals(
                session, _snapshot(open_workspaces=_scan_for(check, folder))
            ),
            issue_facts=make_issue_facts(is_stale=stale),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )

        expected = action if acts else SessionAction.SKIP
        assert assessment.decision.action == expected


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

    @pytest.fixture(autouse=True)
    def scan(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        """Keep the real open-files scan out of every capture."""
        scan = MagicMock(return_value=OpenWorkspaces(frozenset(), True, None))
        monkeypatch.setattr(f"{DETECTION}.scan_open_workspaces", scan)
        return scan

    @pytest.mark.parametrize(
        ("system", "scans"), [("Darwin", 1), ("Linux", 0), ("Windows", 0)]
    )
    def test_scans_open_workspaces_on_macos_only(
        self,
        monkeypatch: pytest.MonkeyPatch,
        scan: MagicMock,
        system: str,
        scans: int,
    ) -> None:
        _force_windows(monkeypatch, enabled=False)
        monkeypatch.setattr(f"{DETECTION}.platform.system", lambda: system)
        monkeypatch.setattr(f"{DETECTION}._get_vscode_processes", lambda **_: [])
        monkeypatch.setattr(f"{DETECTION}._get_vscode_pids", set)
        monkeypatch.setattr(f"{DETECTION}._scan_setup_folders", frozenset)

        snapshot = capture_detection_snapshot()

        assert scan.call_count == scans
        assert snapshot.open_workspaces == (scan.return_value if scans else None)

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
        monkeypatch.setattr(
            f"{DETECTION}._scan_setup_folders", lambda: frozenset({"/work/a"})
        )

        snapshot = capture_detection_snapshot()

        assert snapshot.setup_folders == frozenset({"/work/a"})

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
        monkeypatch.setattr(f"{DETECTION}._scan_setup_folders", frozenset)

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
        monkeypatch.setattr(f"{DETECTION}._scan_setup_folders", frozenset)

        snapshot = capture_detection_snapshot()

        assert snapshot.window_enum_ok is False


def _proc(argv: list[str]) -> MagicMock:
    """A psutil process double returning ``argv`` from ``cmdline()``."""
    proc = MagicMock()
    proc.cmdline.return_value = argv
    return proc


def _setup_proc(folder: str) -> MagicMock:
    """A process running the session setup module for ``folder``."""
    return _proc(["/venv/bin/python", "-m", SETUP_MODULE, folder])


def _stub_processes(
    monkeypatch: pytest.MonkeyPatch, procs: list[MagicMock], system: str = "Darwin"
) -> MagicMock:
    """Serve ``procs`` from ``process_iter`` on the given platform.

    Returns:
        The ``process_iter`` mock.
    """
    process_iter = MagicMock(return_value=procs)
    monkeypatch.setattr(f"{DETECTION}.platform.system", lambda: system)
    monkeypatch.setattr(f"{DETECTION}.psutil.process_iter", process_iter)
    return process_iter


class TestScanSetupFolders:
    """A running setup process marks its folder argument."""

    def test_match_marks_session(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The folder argument of a setup process sets ``setup_match``."""
        folder = str(tmp_path)
        _stub_processes(monkeypatch, [_setup_proc(folder)])
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)

        folders = _scan_setup_folders()
        signals = gather_signals(
            _session(folder), replace(_snapshot(), setup_folders=folders)
        )

        assert folders == frozenset({os.path.realpath(folder)})
        assert signals.setup_match is True

    def test_prefix_folder_does_not_match(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A setup process for ``repo_262`` does not match ``repo_26``."""
        _stub_processes(monkeypatch, [_setup_proc(str(tmp_path / "repo_262"))])
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        snapshot = replace(_snapshot(), setup_folders=_scan_setup_folders())

        signals = gather_signals(_session(str(tmp_path / "repo_26")), snapshot)

        assert signals.setup_match is False

    def test_folder_with_spaces(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A folder argument containing spaces stays one path."""
        folder = str(tmp_path / "my work folder")
        _stub_processes(monkeypatch, [_setup_proc(folder)])

        assert _scan_setup_folders() == frozenset({os.path.realpath(folder)})

    def test_folder_behind_symlink(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Both sides are resolved, so a symlinked folder still matches."""
        target = tmp_path / "real"
        target.mkdir()
        link = tmp_path / "link"
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            pytest.skip("symlinks not permitted")
        _stub_processes(monkeypatch, [_setup_proc(str(target))])
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        snapshot = replace(_snapshot(), setup_folders=_scan_setup_folders())

        signals = gather_signals(_session(str(link)), snapshot)

        assert signals.setup_match is True

    @pytest.mark.parametrize(
        "error",
        [
            psutil.NoSuchProcess(1),
            psutil.AccessDenied(1),
            psutil.ZombieProcess(1),
            OSError("unreadable"),
        ],
    )
    def test_unreadable_process_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        """A process whose cmdline cannot be read does not abort the scan."""
        unreadable = MagicMock()
        unreadable.cmdline.side_effect = error
        _stub_processes(monkeypatch, [unreadable, _setup_proc(str(tmp_path))])

        assert _scan_setup_folders() == frozenset({os.path.realpath(tmp_path)})

    def test_module_without_folder_argument(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The module name as last element names no folder."""
        _stub_processes(monkeypatch, [_proc(["python", "-m", SETUP_MODULE])])

        assert _scan_setup_folders() == frozenset()

    def test_windows_does_not_iterate_processes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Windows never scans, whether or not pywin32 works."""
        process_iter = _stub_processes(monkeypatch, [], system="Windows")
        _force_windows(monkeypatch, enabled=False)

        assert _scan_setup_folders() == frozenset()
        process_iter.assert_not_called()
