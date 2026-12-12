"""Tests for hub.core.actions.sessions: ``open_session`` and ``show_session``."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS, sessions
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.sessions import (
    DELETE_SESSION_FOLDER,
    INTERVENTION_CONFIRM,
    OPEN_SESSION,
    REOPEN_SESSION,
    SHOW_SESSION,
)
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.cycles.interactive_launch import LaunchCapacity
from mcp_coder.hub.core.cycles.launch_log import LOGGER_NAME
from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.interactive import SESSIONS_LOCK
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchOutcome,
    VSCodeClaudeSession,
    record_outcome,
)
from tests.hub.builders import (
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)

FOLDER = "C:/w/repo_1"
WORKSPACE_BASE = "C:/w"


@pytest.fixture(autouse=True)
def _locks_free() -> Iterator[None]:
    """Fail fast when a test leaves either lock held."""
    yield
    assert not SESSIONS_LOCK.locked()
    assert not DETECTION_LOCK.locked()


def _cell(**overrides: Any) -> SessionCell:
    values: dict[str, Any] = {
        "folder": FOLDER,
        "git": "Clean",
        "active": False,
        "to_be_deleted": False,
        "session_count": 1,
        "kind": None,
        "no_launch": False,
        "capacity": None,
        "open_mode": None,
        "can_delete": True,
    }
    values.update(overrides)
    return SessionCell(**values)


def _row(cell: SessionCell | None) -> RowView:
    cells = CellMap({SESSION_CELL.name: cell} if cell is not None else {})
    return make_row(cells=cells)


def _ctx(issues: dict[tuple[str, int], IssueData] | None = None) -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=make_snapshot(issues=issues or {}),
        repo=None,
    )


def _forbid_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("confirm must not start a subprocess")

    monkeypatch.setattr("subprocess.run", fail)
    monkeypatch.setattr("subprocess.Popen", fail)


# ================================================================ open_session

ISSUE_KEY = ("owner/repo", 1)
STATUS = "status-01:created"


class _FakeOpen:
    """Scripted G2 open paths patched into ``actions.sessions``; records lock state."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        start: bool = True,
        exit_code: int = 0,
        raises: Exception | None = None,
    ) -> None:
        self.start = start
        self.exit_code = exit_code
        self.raises = raises
        self.vscode_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.process_calls: list[dict[str, Any]] = []
        self.intervention_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.locks: list[tuple[bool, bool]] = []
        self.entered = threading.Event()
        self.config = {"workspace_base": WORKSPACE_BASE, "max_sessions": 3}
        monkeypatch.setattr(sessions, "launch_vscode", self.launch_vscode)
        monkeypatch.setattr(sessions, "process_eligible_issues", self.process)
        monkeypatch.setattr(sessions, "run_intervention", self.intervention)
        monkeypatch.setattr(sessions, "load_vscodeclaude_config", lambda: self.config)

    def _enter(self) -> None:
        self.entered.set()
        self.locks.append((SESSIONS_LOCK.locked(), DETECTION_LOCK.locked()))
        if self.raises is not None:
            raise self.raises

    def launch_vscode(self, *args: Any, **kwargs: Any) -> int:
        self._enter()
        self.vscode_calls.append((args, kwargs))
        return 1234

    def process(self, **kwargs: Any) -> list[VSCodeClaudeSession]:
        self._enter()
        self.process_calls.append(kwargs)
        if self.start:
            outcomes: list[LaunchOutcome] = kwargs["outcomes"]
            record_outcome(outcomes, "owner/repo", 1, "started", STATUS)
        return []

    def intervention(self, *args: Any, **kwargs: Any) -> int:
        self._enter()
        self.intervention_calls.append((args, kwargs))
        return self.exit_code


def _open_row(mode: str | None, **overrides: Any) -> RowView:
    values: dict[str, Any] = {"open_mode": mode, "can_delete": False}
    if mode not in ("show", "reopen"):
        values.update(folder=None, git=None, active=None, session_count=0)
    values.update(overrides)
    return _row(_cell(**values))


def _open_ctx() -> ActionContext:
    return _ctx({ISSUE_KEY: make_issue(1)})


def _launch_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == LOGGER_NAME and r.levelno == logging.INFO
    ]


def test_open_session_is_registered_long_running_before_delete() -> None:
    assert OPEN_SESSION in ACTIONS
    assert OPEN_SESSION.id == "open_session"
    assert OPEN_SESSION.label == "Open session"
    assert OPEN_SESSION.scope == "row"
    assert OPEN_SESSION.long_running is True
    assert OPEN_SESSION.busy_label == "opening…"
    assert OPEN_SESSION.order < DELETE_SESSION_FOLDER.order


@pytest.mark.parametrize("mode", ["show", "reopen", "launch", "intervention", None])
def test_applies_by_open_mode(mode: str | None) -> None:
    row = _open_row(mode)
    snapshot = make_snapshot()
    assert SHOW_SESSION.applies(row, None, snapshot) is (mode == "show")
    assert OPEN_SESSION.applies(row, None, snapshot) is (
        mode in ("launch", "intervention")
    )
    assert REOPEN_SESSION.applies(row, None, snapshot) is (mode == "reopen")


def test_open_does_not_apply_without_open_mode() -> None:
    # The contributor sets open_mode=None for 2+ sessions, .to_be_deleted, an
    # inactive session, bot_busy and --no-launch.
    blocked = [
        _open_row(None, session_count=2),
        _open_row(None, to_be_deleted=True),
        _open_row(None, folder=FOLDER, active=False),
        _open_row(None, no_launch=True),
    ]
    for row in blocked:
        assert not OPEN_SESSION.applies(row, None, make_snapshot())
    assert not OPEN_SESSION.applies(_row(None), None, make_snapshot())
    assert not OPEN_SESSION.applies(None, None, make_snapshot())


def test_open_confirm_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    _forbid_subprocess(monkeypatch)
    confirm = OPEN_SESSION.confirm
    assert confirm is not None
    assert confirm(_open_row("launch")) is None
    assert confirm(_open_row("launch", capacity=LaunchCapacity(2, 3))) is None
    at_capacity = _open_row("launch", capacity=LaunchCapacity(3, 3))
    assert confirm(at_capacity) == "3/3 – start anyway?"
    assert confirm(_open_row("intervention")) == INTERVENTION_CONFIRM
    assert confirm(_open_row("intervention", capacity=LaunchCapacity(3, 3))) == (
        INTERVENTION_CONFIRM
    )


@pytest.mark.parametrize("no_launch", [False, True])
def test_open_run_in_show_mode_opens_nothing(
    monkeypatch: pytest.MonkeyPatch, no_launch: bool
) -> None:
    fake = _FakeOpen(monkeypatch)
    row = _open_row("show", no_launch=no_launch)

    assert not OPEN_SESSION.applies(row, None, make_snapshot())
    result = OPEN_SESSION.run(_open_ctx(), row)

    assert result.ok is False
    assert result.message == "nothing to open"
    assert not fake.entered.is_set()


# ================================================================ show_session


class _FakeShow:
    """Scripted window search / raise and VS Code launch; records lock state."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        hwnd: int | None = 42,
        raised: bool = True,
    ) -> None:
        self.hwnd = hwnd
        self.raised = raised
        self.find_calls: list[tuple[int, str]] = []
        self.raise_calls: list[int] = []
        self.vscode_calls: list[tuple[Any, ...]] = []
        self.locks: list[tuple[bool, bool]] = []
        monkeypatch.setattr(sessions, "find_session_window", self.find)
        monkeypatch.setattr(sessions, "bring_window_to_front", self.bring)
        monkeypatch.setattr(sessions, "launch_vscode", self.launch_vscode)
        monkeypatch.setattr(
            sessions,
            "load_vscodeclaude_config",
            lambda: {"workspace_base": WORKSPACE_BASE, "max_sessions": 3},
        )

    def _record_locks(self) -> None:
        self.locks.append((SESSIONS_LOCK.locked(), DETECTION_LOCK.locked()))

    def find(self, issue_number: int, repo: str) -> int | None:
        self._record_locks()
        self.find_calls.append((issue_number, repo))
        return self.hwnd

    def bring(self, hwnd: int) -> bool:
        self._record_locks()
        self.raise_calls.append(hwnd)
        return self.raised

    def launch_vscode(self, *args: Any) -> int:
        self._record_locks()
        self.vscode_calls.append(args)
        return 1234


def test_show_session_is_registered_normal_pool_before_open() -> None:
    assert SHOW_SESSION in ACTIONS
    assert SHOW_SESSION.id == "show_session"
    assert SHOW_SESSION.label == "Show session"
    assert SHOW_SESSION.scope == "row"
    assert SHOW_SESSION.long_running is False
    assert SHOW_SESSION.busy_label is None
    assert SHOW_SESSION.order < OPEN_SESSION.order
    assert ACTIONS.index(SHOW_SESSION) < ACTIONS.index(OPEN_SESSION)


def test_reopen_session_is_registered_right_after_open() -> None:
    assert REOPEN_SESSION.id == "reopen_session"
    assert REOPEN_SESSION.label == OPEN_SESSION.label
    assert REOPEN_SESSION.scope == "row"
    assert REOPEN_SESSION.long_running is True
    assert REOPEN_SESSION.busy_label == "opening…"
    assert ACTIONS.index(REOPEN_SESSION) == ACTIONS.index(OPEN_SESSION) + 1


def test_show_applies_under_no_launch() -> None:
    row = _open_row("show", no_launch=True)
    assert SHOW_SESSION.applies(row, None, make_snapshot())


def test_show_raises_found_window(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeShow(monkeypatch)

    result = SHOW_SESSION.run(_open_ctx(), _open_row("show"))

    assert result.ok is True
    assert result.message == "brought #1 to front"
    assert dict(result.refresh) == {"sessions": False}
    assert fake.find_calls == [(1, "owner/repo")]
    assert fake.raise_calls == [42]
    assert not fake.vscode_calls


@pytest.mark.parametrize(
    ("hwnd", "raised"), [(None, True), (42, False)], ids=["no window", "raise failed"]
)
def test_show_falls_back_to_workspace_file(
    monkeypatch: pytest.MonkeyPatch, hwnd: int | None, raised: bool
) -> None:
    fake = _FakeShow(monkeypatch, hwnd=hwnd, raised=raised)

    result = SHOW_SESSION.run(_open_ctx(), _open_row("show"))

    assert result.ok is True
    assert result.message == f"opened {FOLDER}"
    assert fake.vscode_calls == [(Path(WORKSPACE_BASE) / "repo_1.code-workspace",)]


def test_show_takes_no_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeShow(monkeypatch, hwnd=None)

    SHOW_SESSION.run(_open_ctx(), _open_row("show"))

    assert fake.locks == [(False, False), (False, False)]


@pytest.mark.parametrize("mode", ["launch", "intervention", "reopen", None])
def test_show_run_without_show_mode_does_nothing(
    monkeypatch: pytest.MonkeyPatch, mode: str | None
) -> None:
    fake = _FakeShow(monkeypatch)

    result = SHOW_SESSION.run(_open_ctx(), _open_row(mode))

    assert result.ok is False
    assert not fake.find_calls
    assert not fake.vscode_calls


def test_open_launch_runs_cycle_path_for_one_issue(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    fake = _FakeOpen(monkeypatch)

    result = OPEN_SESSION.run(_open_ctx(), _open_row("launch"))

    assert result.ok is True
    assert dict(result.refresh) == {"sessions": False}
    assert len(fake.process_calls) == 1
    kwargs = fake.process_calls[0]
    assert kwargs["repo_name"] == "repo"
    assert kwargs["repo_config"] == {"repo_url": "https://github.com/owner/repo"}
    assert kwargs["vscodeclaude_config"] is fake.config
    assert kwargs["max_sessions"] == 1
    assert kwargs["current_count"] == 0
    assert kwargs["all_cached_issues"] == [make_issue(1)]
    assert kwargs["skip_github_install"] is False
    assert _launch_lines(caplog) == [f"owner/repo#1 started: {STATUS}"]


def test_open_launch_without_started_outcome_is_not_ok(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    _FakeOpen(monkeypatch, start=False)

    result = OPEN_SESSION.run(_open_ctx(), _open_row("launch"))

    assert result.ok is False
    assert "hub.log" in result.message
    assert not _launch_lines(caplog)


def test_open_intervention_calls_run_intervention_and_logs_start(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    fake = _FakeOpen(monkeypatch, exit_code=0)

    result = OPEN_SESSION.run(_open_ctx(), _open_row("intervention"))

    assert result.ok is True
    assert fake.intervention_calls == [
        (("repo", 1, fake.config), {"skip_github_install": False})
    ]
    assert _launch_lines(caplog) == ["owner/repo#1 started: intervention"]


def test_open_intervention_exit_code_1_is_not_ok_and_logs_nothing(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    _FakeOpen(monkeypatch, exit_code=1)

    result = OPEN_SESSION.run(_open_ctx(), _open_row("intervention"))

    assert result.ok is False
    assert not _launch_lines(caplog)


def test_open_without_mode_or_cell_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeOpen(monkeypatch)

    assert OPEN_SESSION.run(_open_ctx(), _open_row(None)).ok is False
    assert OPEN_SESSION.run(_open_ctx(), _row(None)).ok is False
    assert OPEN_SESSION.run(_open_ctx(), None).ok is False
    assert not fake.entered.is_set()


@pytest.mark.parametrize("mode", ["launch", "intervention"])
def test_open_holds_sessions_lock_but_not_detection_lock(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    fake = _FakeOpen(monkeypatch)

    OPEN_SESSION.run(_open_ctx(), _open_row(mode))

    assert fake.locks == [(True, False)]


def test_open_waits_for_sessions_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeOpen(monkeypatch)
    done = threading.Event()
    results: list[bool] = []

    def runner() -> None:
        results.append(OPEN_SESSION.run(_open_ctx(), _open_row("launch")).ok)
        done.set()

    SESSIONS_LOCK.acquire()  # pylint: disable=consider-using-with
    try:
        thread = threading.Thread(target=runner, daemon=True)
        thread.start()
        assert not fake.entered.wait(0.05)
    finally:
        SESSIONS_LOCK.release()
    assert done.wait(5)
    thread.join(5)
    assert results == [True]


def test_open_rate_limit_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    exc = GitHubRateLimitError("limit", reset_at=None)
    _FakeOpen(monkeypatch, raises=exc)

    with pytest.raises(GitHubRateLimitError):
        OPEN_SESSION.run(_open_ctx(), _open_row("launch"))
