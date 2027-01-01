"""Tests for hub.core.actions.sessions: ``delete_session_folder``."""

from __future__ import annotations

import dataclasses
import threading
from collections.abc import Iterator
from typing import Any, get_args

import pytest

from mcp_coder.hub.core.actions import ACTIONS, sessions
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.sessions import (
    DELETE_SESSION_FOLDER,
)
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.interactive import SESSIONS_LOCK
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.macos_windows import (
    clear_window_memory,
    recall,
)
from mcp_coder.workflows.vscodeclaude.status import DIRTY_REASON_TEXT
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    LivenessRule,
    LivenessVerdict,
    SessionAssessment,
    VSCodeClaudeSession,
    WindowCheck,
)
from tests.hub.builders import (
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


def _assessment(
    folder: str,
    *,
    active: bool,
    windows_uncheckable: bool = False,
    window_check: WindowCheck | None = None,
) -> SessionAssessment:
    assessment = make_assessment(folder)
    return dataclasses.replace(
        assessment,
        signals=dataclasses.replace(
            assessment.signals,
            windows_uncheckable=windows_uncheckable,
            window_check=window_check,
        ),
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
        windows_uncheckable: bool = False,
        window_check: WindowCheck | None = None,
    ) -> None:
        self.window_check: WindowCheck | None = window_check
        self.stored = stored
        self.active = active
        self.deleted = deleted
        self.windows_uncheckable = windows_uncheckable
        self.queue_on_failure: list[bool] = []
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
            s["folder"]: _assessment(
                s["folder"],
                active=self.active,
                windows_uncheckable=self.windows_uncheckable,
                window_check=self.window_check,
            )
            for s in session_list
        }

    def delete(
        self,
        session: VSCodeClaudeSession,
        workspace_base: str,
        *,
        queue_on_failure: bool = True,
    ) -> bool:
        self.queue_on_failure.append(queue_on_failure)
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


def test_run_deletes_closed_session_where_windows_cannot_be_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = make_session(1, folder=FOLDER)
    g2 = _FakeG2(monkeypatch, stored=[session], windows_uncheckable=True)

    result = DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert result.ok is True
    assert g2.delete_calls == [(session, WORKSPACE_BASE)]
    assert g2.queue_on_failure == [False]


def test_run_failed_delete_is_not_queued_where_windows_cannot_be_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g2 = _FakeG2(
        monkeypatch,
        stored=[make_session(1, folder=FOLDER)],
        deleted=False,
        windows_uncheckable=True,
    )

    result = DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert result.ok is False
    assert result.message == (
        f"could not delete {FOLDER} — close what holds it, then Force-delete again"
    )
    assert g2.queue_on_failure == [False]


def test_run_failed_delete_is_queued_where_windows_can_be_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g2 = _FakeG2(monkeypatch, stored=[make_session(1, folder=FOLDER)], deleted=False)

    DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    assert g2.queue_on_failure == [True]


@pytest.mark.parametrize("window_check", [None, "possibly_open"])
def test_run_failed_delete_records_a_wait_only_with_a_window_check(
    monkeypatch: pytest.MonkeyPatch, window_check: WindowCheck | None
) -> None:
    clear_window_memory()
    _FakeG2(
        monkeypatch,
        stored=[make_session(1, folder=FOLDER)],
        deleted=False,
        window_check=window_check,
    )

    DELETE_SESSION_FOLDER.run(_ctx(), _row(_cell()))

    entry = recall(FOLDER)
    assert (entry is not None) is (window_check is not None)
    clear_window_memory()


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
