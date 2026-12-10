"""Tests for hub.core.actions.sessions: ``delete_session_folder``, ``open_session``."""

from __future__ import annotations

import dataclasses
import logging
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, get_args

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
from mcp_coder.workflows.vscodeclaude.status import DIRTY_REASON_TEXT
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    LaunchOutcome,
    LivenessRule,
    LivenessVerdict,
    SessionAssessment,
    VSCodeClaudeSession,
    record_outcome,
)
from tests.hub.conftest import (
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.session_fixtures import make_assessment, make_session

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


def _assessment(folder: str, *, active: bool) -> SessionAssessment:
    return dataclasses.replace(
        make_assessment(folder),
        verdict=LivenessVerdict(
            active=active, rule=LivenessRule.TITLE if active else LivenessRule.NO_MATCH
        ),
    )


class _FakeG2:
    """Scripted G2 calls patched into ``actions.sessions``; records lock state."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        stored: list[VSCodeClaudeSession],
        active: bool = False,
        deleted: bool = True,
    ) -> None:
        self.stored = stored
        self.active = active
        self.deleted = deleted
        self.assessed: list[list[VSCodeClaudeSession]] = []
        self.assess_kwargs: list[dict[str, Any]] = []
        self.delete_calls: list[tuple[VSCodeClaudeSession, str]] = []
        self.locks_in_assess: list[tuple[bool, bool]] = []
        self.locks_in_delete: list[tuple[bool, bool]] = []
        self.assess_started = threading.Event()
        monkeypatch.setattr(sessions, "load_sessions_strict", self.load)
        monkeypatch.setattr(sessions, "build_assessments", self.build)
        monkeypatch.setattr(sessions, "delete_session_folder", self.delete)
        monkeypatch.setattr(
            sessions,
            "load_vscodeclaude_config",
            lambda: {"workspace_base": WORKSPACE_BASE, "max_sessions": 3},
        )

    def load(self) -> dict[str, Any]:
        return {"sessions": list(self.stored), "last_updated": ""}

    def build(
        self,
        session_list: list[VSCodeClaudeSession],
        cache: Any = None,
        **kwargs: Any,
    ) -> dict[str, SessionAssessment]:
        del cache
        self.assess_started.set()
        self.locks_in_assess.append((SESSIONS_LOCK.locked(), DETECTION_LOCK.locked()))
        self.assessed.append(session_list)
        self.assess_kwargs.append(kwargs)
        return {
            s["folder"]: _assessment(s["folder"], active=self.active)
            for s in session_list
        }

    def delete(self, session: VSCodeClaudeSession, workspace_base: str) -> bool:
        self.locks_in_delete.append((SESSIONS_LOCK.locked(), DETECTION_LOCK.locked()))
        self.delete_calls.append((session, workspace_base))
        return self.deleted


# ---------------------------------------------------------------- registration


def test_delete_session_folder_is_registered_long_running_row_action() -> None:
    assert DELETE_SESSION_FOLDER in ACTIONS
    assert DELETE_SESSION_FOLDER.id == "delete_session_folder"
    assert DELETE_SESSION_FOLDER.label == "Force-delete session folder"
    assert DELETE_SESSION_FOLDER.scope == "row"
    assert DELETE_SESSION_FOLDER.long_running is True
    assert DELETE_SESSION_FOLDER.busy_label == "deleting…"


# --------------------------------------------------------------------- applies


def test_applies_when_cell_can_delete() -> None:
    assert DELETE_SESSION_FOLDER.applies(_row(_cell()), None, make_snapshot())


def test_does_not_apply_when_cell_cannot_delete() -> None:
    row = _row(_cell(can_delete=False))
    assert not DELETE_SESSION_FOLDER.applies(row, None, make_snapshot())


def test_does_not_apply_without_cell_or_row() -> None:
    assert not DELETE_SESSION_FOLDER.applies(_row(None), None, make_snapshot())
    assert not DELETE_SESSION_FOLDER.applies(None, None, make_snapshot())


# --------------------------------------------------------------------- confirm


def _forbid_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("confirm must not start a subprocess")

    monkeypatch.setattr("subprocess.run", fail)
    monkeypatch.setattr("subprocess.Popen", fail)


def test_confirm_names_folder_and_git_without_warning_when_clean(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _forbid_subprocess(monkeypatch)
    assert DELETE_SESSION_FOLDER.confirm is not None
    text = DELETE_SESSION_FOLDER.confirm(_row(_cell(git="Clean")))
    assert text == f"Delete session folder?\n{FOLDER}\nGit: Clean"


def test_confirm_warns_about_uncommitted_changes_when_dirty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _forbid_subprocess(monkeypatch)
    assert DELETE_SESSION_FOLDER.confirm is not None
    text = DELETE_SESSION_FOLDER.confirm(_row(_cell(git="Dirty")))
    assert text is not None
    assert FOLDER in text
    assert "Git: Dirty" in text
    assert text.endswith("Uncommitted changes will be lost.")


@pytest.mark.parametrize(
    ("reason", "warning"),
    [
        (None, "Uncommitted changes will be lost."),
        ("uncommitted", "Uncommitted changes will be lost."),
        ("unpushed", "Unpushed commits will be lost."),
        ("stash", "Stashed changes will be lost."),
    ],
)
def test_confirm_warning_names_the_dirty_reason(
    reason: str | None, warning: str
) -> None:
    assert DELETE_SESSION_FOLDER.confirm is not None
    text = DELETE_SESSION_FOLDER.confirm(_row(_cell(git="Dirty", dirty_reason=reason)))
    assert text is not None
    assert text.endswith(f"\nGit: Dirty\n{warning}")


def test_every_dirty_reason_has_its_own_warning() -> None:
    assert set(DIRTY_REASON_TEXT) == set(get_args(DirtyReason))
    assert DELETE_SESSION_FOLDER.confirm is not None
    warnings = set()
    for reason in get_args(DirtyReason):
        text = DELETE_SESSION_FOLDER.confirm(
            _row(_cell(git="Dirty", dirty_reason=reason))
        )
        assert text is not None
        assert text.endswith(" will be lost.")
        warnings.add(text.rsplit("\n", 1)[1])
    assert len(warnings) == len(get_args(DirtyReason))


# ------------------------------------------------------------------------- run


def test_run_inactive_deletes_with_workspace_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = make_session(1, folder=FOLDER)
    other = make_session(2)
    g2 = _FakeG2(monkeypatch, stored=[other, session])

    result = DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert result.ok is True
    assert result.message == f"deleted {FOLDER}"
    assert dict(result.refresh) == {"sessions": False}
    assert g2.assessed == [[session]]
    assert g2.assess_kwargs[0]["fetch_missing"] is False
    assert g2.delete_calls == [(session, WORKSPACE_BASE)]


def test_run_active_again_does_not_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    g2 = _FakeG2(monkeypatch, stored=[make_session(1, folder=FOLDER)], active=True)

    result = DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert result.ok is False
    assert "active" in result.message
    assert not g2.delete_calls


def test_run_session_gone_from_file_is_not_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g2 = _FakeG2(monkeypatch, stored=[make_session(2)])

    result = DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert result.ok is False
    assert result.message == "session no longer exists"
    assert dict(result.refresh) == {"sessions": False}
    assert not g2.assessed
    assert not g2.delete_calls


def test_run_locked_folder_is_not_ok_and_mentions_to_be_deleted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _FakeG2(monkeypatch, stored=[make_session(1, folder=FOLDER)], deleted=False)

    result = DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert result.ok is False
    assert ".to_be_deleted" in result.message
    assert FOLDER in result.message


def test_run_without_cell_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    g2 = _FakeG2(monkeypatch, stored=[make_session(1, folder=FOLDER)])

    assert DELETE_SESSION_FOLDER.run(_ctx(), _row(None)).ok is False
    assert DELETE_SESSION_FOLDER.run(_ctx(), None).ok is False
    assert not g2.assessed


def test_run_holds_both_locks_during_assess_and_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g2 = _FakeG2(monkeypatch, stored=[make_session(1, folder=FOLDER)])

    DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert g2.locks_in_assess == [(True, True)]
    assert g2.locks_in_delete == [(True, True)]


def test_run_waits_for_sessions_lock_before_assessing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g2 = _FakeG2(monkeypatch, stored=[make_session(1, folder=FOLDER)])
    held = threading.Event()
    release = threading.Event()
    done = threading.Event()
    results: list[bool] = []

    def holder() -> None:
        with SESSIONS_LOCK:
            held.set()
            release.wait(5)

    def runner() -> None:
        results.append(DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell())).ok)
        done.set()

    holder_thread = threading.Thread(target=holder, daemon=True)
    holder_thread.start()
    assert held.wait(5)
    runner_thread = threading.Thread(target=runner, daemon=True)
    runner_thread.start()
    assert not g2.assess_started.wait(0.05)

    release.set()
    assert done.wait(5)
    runner_thread.join(5)
    holder_thread.join(5)
    assert g2.assess_started.is_set()
    assert results == [True]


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
