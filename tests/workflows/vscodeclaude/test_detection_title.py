"""Tests for the title signals of ``gather_signals`` (IO/Windows boundary).

Every test mocks the detection helpers, so no real VSCode is required.

- title-positive is authoritative and independent of cmdline (the #38 restore
  case): a window title hit yields ``title_match=True`` even with no cmdline
  reference and no live PID.
"""

import logging
from pathlib import Path

import pytest

from mcp_coder.workflows.vscodeclaude.assessment_layers import assess_liveness
from mcp_coder.workflows.vscodeclaude.detection import gather_signals
from mcp_coder.workflows.vscodeclaude.types import LivenessRule, LivenessVerdict
from tests.workflows.vscodeclaude._detection_helpers import (
    DETECTION,
    _force_windows,
    _session,
    _snapshot,
    _stub_pid_alive,
)


class TestGatherSignalsTitle:
    """Title-binding behaviour (Windows-only signal)."""

    def test_title_bind_with_cmdline(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Title `[#38 ...repo` AND owning pid has folder in cmdline -> True."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            processes=({"pid": 100, "cmdline_lower": f"code.exe {folder.lower()}"},),
            window_titles=(
                (100, "[#38 code-review] Fix - mcp_coder - Visual Studio Code"),
            ),
        )

        signals = gather_signals(_session(folder), snapshot)

        assert signals.title_match is True
        assert signals.cmdline_match is True

    def test_restore_case_title_hit_cmdline_miss(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Restored window: title hit, no cmdline reference -> title authoritative."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            processes=({"pid": 100, "cmdline_lower": "code.exe c:/some/other/folder"},),
            window_titles=(
                (100, "[#38 code-review] Fix - mcp_coder - Visual Studio Code"),
            ),
        )

        signals = gather_signals(_session(folder), snapshot)

        assert signals.title_match is True
        assert signals.cmdline_match is False

    def test_non_windows_no_title(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """HAS_WIN32GUI=False -> title_match False, falls to cmdline/pid."""
        folder = str(tmp_path)
        _force_windows(monkeypatch, enabled=False)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            processes=({"pid": 100, "cmdline_lower": f"code {folder.lower()}"},),
            window_titles=(
                (100, "[#38 code-review] Fix - mcp_coder - Visual Studio Code"),
            ),
        )

        signals = gather_signals(_session(folder), snapshot)

        assert signals.title_match is False
        assert signals.cmdline_match is True

    def test_title_wrong_issue_no_bind(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A window for a different issue number does not bind."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            window_titles=(
                (100, "[#99 code-review] Other - mcp_coder - Visual Studio Code"),
            ),
        )

        signals = gather_signals(_session(folder, issue_number=38), snapshot)

        assert signals.title_match is False

    @pytest.mark.parametrize(
        "title",
        [
            "[#38 code-review] Fix - different_repo - Visual Studio Code",
            "#38 Fix the thing - mcp_coder - Visual Studio Code",
            "mcp_coder - Visual Studio Code",
        ],
        ids=["wrong_repo", "no_bracket_prefix", "main_repo_window"],
    )
    def test_title_without_bracketed_issue_and_repo_no_bind(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, title: str
    ) -> None:
        """Both the ``[#N`` bracket and the repo name must be in the title."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(window_titles=((100, title),))

        signals = gather_signals(_session(folder), snapshot)

        assert signals.title_match is False

    def test_title_repo_name_case_insensitive(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The repo name from ``owner/repo`` matches the title case-insensitively."""
        folder = str(tmp_path)
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            window_titles=(
                (100, "[#38 review] Title - MCP_CODER - Visual Studio Code"),
            ),
        )

        signals = gather_signals(_session(folder), snapshot)

        assert signals.title_match is True


_TITLE_38 = "[#38 code-review] Fix - mcp_coder - Visual Studio Code"
_OTHER_TITLE = "[#99 code-review] Other - mcp_coder - Visual Studio Code"


class TestGatherSignalsTitleAuthoritative:
    """window_count and title_authoritative computed at the IO boundary."""

    @pytest.mark.parametrize(
        ("has_win32gui", "window_enum_ok", "repo", "pids", "titles"),
        [
            (True, False, "owner/mcp_coder", frozenset({1}), ((1, _OTHER_TITLE),)),
            (False, True, "owner/mcp_coder", frozenset({1}), ((1, _OTHER_TITLE),)),
            (True, True, "", frozenset({1}), ((1, _OTHER_TITLE),)),
            (True, True, "owner/mcp_coder", frozenset({1}), ()),
        ],
        ids=["enum_failed", "no_win32gui", "no_repo", "code_running_no_windows"],
    )
    def test_not_authoritative(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        has_win32gui: bool,
        window_enum_ok: bool,
        repo: str,
        pids: frozenset[int],
        titles: tuple[tuple[int, str], ...],
    ) -> None:
        """Any missing precondition -> title_authoritative False."""
        _force_windows(monkeypatch, enabled=has_win32gui)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(
            window_titles=titles, pids=pids, window_enum_ok=window_enum_ok
        )

        signals = gather_signals(_session(str(tmp_path), repo=repo), snapshot)

        assert signals.title_authoritative is False

    def test_authoritative(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """win32gui + enum ok + repo + at least one window -> authoritative."""
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        titles = ((1, _OTHER_TITLE), (2, "mcp_coder - Visual Studio Code"))
        snapshot = _snapshot(window_titles=titles, pids=frozenset({1, 2}))

        signals = gather_signals(_session(str(tmp_path)), snapshot)

        assert signals.title_authoritative is True
        assert signals.window_count == len(titles)

    def test_authoritative_miss_logs_window_titles(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """An authoritative miss dumps the snapshot's titles at DEBUG."""
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(window_titles=((1, _OTHER_TITLE),), pids=frozenset({1}))

        with caplog.at_level(logging.DEBUG, logger=DETECTION):
            gather_signals(_session(str(tmp_path)), snapshot)

        messages = [r.getMessage() for r in caplog.records]
        dumps = [m for m in messages if "Title miss" in m]
        assert len(dumps) == 1
        assert "#38" in dumps[0]
        assert _OTHER_TITLE in dumps[0]

    def test_title_match_does_not_log_window_titles(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A title match does not dump the window titles."""
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, False)
        snapshot = _snapshot(window_titles=((1, _TITLE_38),), pids=frozenset({1}))

        with caplog.at_level(logging.DEBUG, logger=DETECTION):
            gather_signals(_session(str(tmp_path)), snapshot)

        assert not [r for r in caplog.records if "Title miss" in r.getMessage()]

    def test_authoritative_miss_past_grace_with_live_pid_is_no_window(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """#1342 shape: past grace, title miss, live shared PID -> NO_WINDOW."""
        _force_windows(monkeypatch)
        _stub_pid_alive(monkeypatch, True)
        snapshot = _snapshot(window_titles=((1, _OTHER_TITLE),), pids=frozenset({1}))

        verdict = assess_liveness(gather_signals(_session(str(tmp_path)), snapshot))

        assert verdict == LivenessVerdict(active=False, rule=LivenessRule.NO_WINDOW)
