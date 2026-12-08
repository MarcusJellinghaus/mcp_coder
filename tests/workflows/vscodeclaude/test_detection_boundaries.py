"""Tests for name-boundary matching in window titles and cmdlines.

Covers ``_contains_bounded`` and its callers, ``_title_binds`` /
``_title_matches`` and ``_cmdline_scan``: a name only matches when it is not
continued by a name character, so ``mcp_coder`` does not bind
``mcp_coder_utils`` and issue ``#134`` does not bind ``#1342``. Also covers the
uncached window search behind Show session (``find_session_window``,
``bring_window_to_front``).
"""

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import psutil
import pytest

from mcp_coder.workflows.vscodeclaude import detection
from mcp_coder.workflows.vscodeclaude.detection import (
    _cmdline_scan,
    _contains_bounded,
    _title_binds,
    _title_matches,
    bring_window_to_front,
    find_session_window,
)
from tests.workflows.vscodeclaude._detection_helpers import (
    DETECTION,
    _force_windows,
    _snapshot,
)

TITLE_1407 = "[#1407 new] vscodeclaude: stale VSCode mai... - mcp_coder"
TITLE_1394 = "[#1394 new] docs: fine-grained PAT list in... - mcp_coder"
TITLE_283 = "[#283 new] Configure the mcp-coder toolki... - mcp-tools-py"
TITLE_60 = "[#60 new] Truncation logic - mcp-tools-py"

CMDLINE_1342 = (
    '"C:\\Users\\Marcus\\AppData\\Local\\Programs\\Microsoft VS Code\\Code.exe" '
    "C:\\Users\\Marcus\\Documents\\VSCC\\mcp_coder_1342.code-workspace "
    "C:\\Users\\Marcus\\Documents\\VSCC\\mcp_coder_1342\\.vscodeclaude_status.txt"
).lower()
CMDLINE_1342_NO_WORKSPACE = (
    '"C:\\Users\\Marcus\\AppData\\Local\\Programs\\Microsoft VS Code\\Code.exe" '
    "C:\\Users\\Marcus\\Documents\\VSCC\\mcp_coder_1342\\.vscodeclaude_status.txt"
).lower()


class TestContainsBounded:
    """Negative-boundary substring match shared by title and cmdline checks."""

    @pytest.mark.parametrize(
        "haystack",
        [
            "mcp_coder",
            "mcp_coder at start",
            "ends with mcp_coder",
            '"mcp_coder"',
            "x mcp_coder y",
            "mcp_coder.code-workspace",
            "c:\\vscc\\mcp_coder\\file",
            "c:/vscc/mcp_coder/file",
        ],
    )
    def test_accepted_neighbours(self, haystack: str) -> None:
        """Start/end of string, quotes, spaces, '.', '\\' and '/' are boundaries."""
        assert _contains_bounded(haystack, "mcp_coder") is True

    @pytest.mark.parametrize(
        "haystack",
        [
            "mcp_coder_utils",
            "x_mcp_coder",
            "mcp_coder-x",
            "-mcp_coder",
            "mcp_codera",
            "amcp_coder",
            "mcp_coder1",
            "1mcp_coder",
        ],
    )
    def test_rejected_neighbours(self, haystack: str) -> None:
        """'_', '-', letters and digits continue the name and reject the match."""
        assert _contains_bounded(haystack, "mcp_coder") is False

    def test_any_occurrence_counts(self) -> None:
        """A bounded occurrence after an unbounded one still matches."""
        assert _contains_bounded("mcp_coder_utils - mcp_coder", "mcp_coder") is True


class TestTitleBindsBoundaries:
    """`_title_binds` matches issue number and repo name on name boundaries."""

    @pytest.mark.parametrize(
        ("title", "issue_number", "repo", "binds"),
        [
            ("[#1342 new] x - mcp_coder", 134, "o/mcp_coder", False),
            ("[#134 impl] x - mcp_coder", 134, "o/mcp_coder", True),
            ("[#134] x - mcp_coder", 134, "o/mcp_coder", True),
            (TITLE_1407, 1407, "o/mcp_coder", True),
            ("[#5 new] x - mcp_coder_utils", 5, "o/mcp_coder", False),
            ("[#5 new] fix mcp_coder_utils import - mcp_coder", 5, "o/mcp_coder", True),
            (TITLE_60, 60, "o/mcp-tools-py", True),
            (TITLE_60, 60, "o/mcp-tools", False),
        ],
    )
    def test_title_binds(
        self,
        monkeypatch: pytest.MonkeyPatch,
        title: str,
        issue_number: int,
        repo: str,
        binds: bool,
    ) -> None:
        """Only an exact issue number and an unextended repo name bind."""
        _force_windows(monkeypatch)
        snapshot = _snapshot(window_titles=((100, title),))

        assert _title_binds(snapshot, issue_number, repo) is binds

    def test_real_titles_bind_only_their_own_session(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Of the real open windows, only the #1407 title binds #1407/mcp_coder."""
        _force_windows(monkeypatch)
        others = _snapshot(
            window_titles=((1, TITLE_1394), (2, TITLE_283), (3, TITLE_60)),
        )
        everything = _snapshot(
            window_titles=(
                (1, TITLE_1394),
                (2, TITLE_283),
                (3, TITLE_60),
                (4, TITLE_1407),
            ),
        )

        assert _title_binds(others, 1407, "o/mcp_coder") is False
        assert _title_binds(everything, 1407, "o/mcp_coder") is True


class TestTitleMatches:
    """`_title_matches` checks one title with the same boundary rules."""

    @pytest.mark.parametrize(
        ("title", "issue_number", "repo", "matches"),
        [
            ("[#1342 new] x - mcp_coder", 134, "o/mcp_coder", False),
            ("[#134 impl] x - mcp_coder", 134, "o/mcp_coder", True),
            ("[#5 new] x - mcp_coder_utils", 5, "o/mcp_coder", False),
            ("[#5 new] x - mcp_coder", 5, "mcp_coder", True),
            ("#5 - mcp_coder", 5, "o/mcp_coder", False),
        ],
    )
    def test_title_matches(
        self, title: str, issue_number: int, repo: str, matches: bool
    ) -> None:
        """Only an exact ``[#N`` and an unextended repo name match."""
        assert _title_matches(title, issue_number, repo) is matches


class _FakeWin32:
    """Scripted win32gui / win32process: hwnd -> (visible, title, pid)."""

    def __init__(self, windows: dict[int, tuple[bool, str, int]]) -> None:
        self.windows = windows
        self.gui = MagicMock()
        self.gui.EnumWindows.side_effect = self._enum
        self.gui.IsWindowVisible.side_effect = lambda h: self.windows[h][0]
        self.gui.GetWindowText.side_effect = lambda h: self.windows[h][1]
        self.process = MagicMock()
        self.process.GetWindowThreadProcessId.side_effect = lambda h: (
            0,
            self.windows[h][2],
        )

    def _enum(self, callback: Callable[[int, Any], bool], extra: Any) -> None:
        for hwnd in self.windows:
            callback(hwnd, extra)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _force_windows(monkeypatch)
        monkeypatch.setattr(f"{DETECTION}.win32gui", self.gui, raising=False)
        monkeypatch.setattr(f"{DETECTION}.win32process", self.process, raising=False)


def _stub_process_names(monkeypatch: pytest.MonkeyPatch, names: dict[int, str]) -> None:
    """Make ``psutil.Process(pid).name()`` return ``names[pid]``; unknown pid raises."""

    def process(pid: int) -> MagicMock:
        if pid not in names:
            raise psutil.NoSuchProcess(pid)
        proc = MagicMock()
        proc.name.return_value = names[pid]
        return proc

    monkeypatch.setattr(f"{DETECTION}.psutil.Process", process)


TITLE_5 = "[#5 new] fix it - mcp_coder"


class TestFindSessionWindow:
    """`find_session_window` runs its own uncached window search."""

    def test_match_owned_by_code_returns_hwnd(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A visible matching window owned by Code.exe is returned."""
        _FakeWin32({1: (True, TITLE_1407, 10), 2: (True, TITLE_5, 20)}).install(
            monkeypatch
        )
        _stub_process_names(monkeypatch, {10: "Code.exe", 20: "Code.exe"})

        assert find_session_window(5, "o/mcp_coder") == 2

    def test_non_code_owner_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A matching title in a non-VS Code process (e.g. a browser) is ignored."""
        _FakeWin32({1: (True, TITLE_5, 30)}).install(monkeypatch)
        _stub_process_names(monkeypatch, {30: "chrome.exe"})

        assert find_session_window(5, "o/mcp_coder") is None

    def test_skips_vanished_process_and_invisible_window(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A psutil error or an invisible window skips to the next candidate."""
        _FakeWin32(
            {1: (False, TITLE_5, 10), 2: (True, TITLE_5, 99), 3: (True, TITLE_5, 10)}
        ).install(monkeypatch)
        _stub_process_names(monkeypatch, {10: "code.exe"})

        assert find_session_window(5, "o/mcp_coder") == 3

    def test_without_win32gui_returns_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No win32gui -> None."""
        _force_windows(monkeypatch, enabled=False)

        assert find_session_window(5, "o/mcp_coder") is None

    def test_enum_failure_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """EnumWindows raising -> None."""
        fake = _FakeWin32({})
        fake.install(monkeypatch)
        fake.gui.EnumWindows.side_effect = RuntimeError("boom")

        assert find_session_window(5, "o/mcp_coder") is None

    def test_does_not_touch_module_caches(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The module window / PID caches are neither read nor replaced."""
        _FakeWin32({1: (True, TITLE_5, 10)}).install(monkeypatch)
        _stub_process_names(monkeypatch, {10: "Code.exe"})
        window_cache: list[tuple[int, str]] = [(10, "[#5 cached] - mcp_coder")]
        pids_cache: set[int] = {777}
        monkeypatch.setattr(f"{DETECTION}._vscode_window_cache", window_cache)
        monkeypatch.setattr(f"{DETECTION}._vscode_pids_cache", pids_cache)

        def forbidden(*_: Any, **__: Any) -> None:
            raise AssertionError("module cache helper called")

        monkeypatch.setattr(f"{DETECTION}._get_vscode_window_titles", forbidden)
        monkeypatch.setattr(f"{DETECTION}._get_vscode_pids", forbidden)

        assert find_session_window(5, "o/mcp_coder") == 1
        assert detection._vscode_window_cache is window_cache  # pylint: disable=protected-access
        assert detection._vscode_window_cache == [(10, "[#5 cached] - mcp_coder")]  # pylint: disable=protected-access
        assert detection._vscode_pids_cache is pids_cache  # pylint: disable=protected-access
        assert pids_cache == {777}


class TestBringWindowToFront:
    """`bring_window_to_front` restores a minimised window and focuses it."""

    @pytest.mark.parametrize("iconic", [True, False])
    def test_restores_only_when_minimised(
        self, monkeypatch: pytest.MonkeyPatch, iconic: bool
    ) -> None:
        """ShowWindow(SW_RESTORE=9) only for a minimised window; always focus."""
        gui = MagicMock()
        gui.IsIconic.return_value = iconic
        monkeypatch.setattr(f"{DETECTION}.win32gui", gui, raising=False)

        assert bring_window_to_front(7) is True

        if iconic:
            gui.ShowWindow.assert_called_once_with(7, 9)
        else:
            gui.ShowWindow.assert_not_called()
        gui.SetForegroundWindow.assert_called_once_with(7)

    def test_error_returns_false(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Any win32 error -> False."""
        gui = MagicMock()
        gui.IsIconic.return_value = False
        gui.SetForegroundWindow.side_effect = RuntimeError("denied")
        monkeypatch.setattr(f"{DETECTION}.win32gui", gui, raising=False)

        assert bring_window_to_front(7) is False


class TestCmdlineScanBoundaries:
    """`_cmdline_scan` matches the folder name / path on name boundaries."""

    @pytest.mark.parametrize(
        ("cmdline", "folder_name", "matches"),
        [
            (CMDLINE_1342, "mcp_coder_134", False),
            ("code.exe c:\\vscc\\mcp_coder_1342-folder2 --x", "mcp_coder_134", False),
            ("code.exe c:\\vscc\\mcp_coder_1342-folder2 --x", "mcp_coder_1342", False),
            (CMDLINE_1342, "mcp_coder_1342", True),
            (CMDLINE_1342_NO_WORKSPACE, "mcp_coder_1342", True),
            ('code.exe "c:\\vscc\\mcp_coder_1342"', "mcp_coder_1342", True),
            ("code.exe c:\\vscc\\mcp_coder_1342", "mcp_coder_1342", True),
        ],
    )
    def test_folder_name(self, cmdline: str, folder_name: str, matches: bool) -> None:
        """The folder name matches only when it is not continued by a name char."""
        snapshot = _snapshot(processes=({"pid": 100, "cmdline_lower": cmdline},))

        matched, pid = _cmdline_scan(snapshot, f"c:/x/{folder_name}")

        assert matched is matches
        assert pid == (100 if matches else None)

    @pytest.mark.parametrize(
        ("cmdline", "matches"),
        [
            ('code.exe "c:/other/mcp_coder_1342"', True),
            ("code.exe c:/other/mcp_coder_1342", True),
            ("code.exe c:/other/mcp_coder_1342.code-workspace", True),
            ("code.exe c:/other/mcp_coder_13420", False),
        ],
    )
    def test_full_path(self, cmdline: str, matches: bool) -> None:
        """The full forward-slash path matches verbatim on name boundaries."""
        snapshot = _snapshot(processes=({"pid": 7, "cmdline_lower": cmdline},))

        matched, _pid = _cmdline_scan(snapshot, "C:/other/mcp_coder_1342")

        assert matched is matches
