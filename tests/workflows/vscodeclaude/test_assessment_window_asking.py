"""Tests for asking VS Code before acting on a "possibly open" macOS window."""

import logging
import os
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.hub.core.actions import sessions
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.model import (
    Attention,
    CellMap,
    RepoName,
    RowView,
    ViewMode,
    empty_snapshot,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.workflows.vscodeclaude import (
    assessment,
    cleanup,
    detection,
    macos_windows,
    session_restart,
)
from mcp_coder.workflows.vscodeclaude.assessment import WindowAsker, build_assessments
from mcp_coder.workflows.vscodeclaude.assessment_layers import IssueFacts
from mcp_coder.workflows.vscodeclaude.detection import DetectionSnapshot
from mcp_coder.workflows.vscodeclaude.macos_windows import (
    Answer,
    CodeStatus,
    OpenWorkspaces,
    recall,
    remember,
)
from mcp_coder.workflows.vscodeclaude.session_restart import RestartResult
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAction,
    SessionAssessment,
    VSCodeClaudeSession,
)

from .conftest import make_assessment, make_issue_facts, make_session_at

_FAILED_REASON = "waiting 30 min after a failed delete or restart"
_LATER = timedelta(minutes=31).total_seconds()
_NOT_LISTED = CodeStatus((), True)


def _title(number: int) -> str:
    return f"[#{number} review] Some title - repo"


@dataclass
class _Mac:
    """A scripted Mac: stored sessions, VS Code's open files and its answers."""

    root: Path
    clock: float = 1000.0
    sessions: list[VSCodeClaudeSession] = field(default_factory=list)
    open_files: set[str] = field(default_factory=set)
    setup_folders: set[str] = field(default_factory=set)
    status: CodeStatus | None = _NOT_LISTED
    facts: IssueFacts = field(default_factory=lambda: make_issue_facts(is_stale=True))
    git: str = "Clean"
    asked: MagicMock = field(default_factory=MagicMock)

    def add(
        self,
        number: int = 1,
        *,
        inactive_minutes: int | None = 6,
        window: bool = True,
        workspace_file: bool = True,
    ) -> VSCodeClaudeSession:
        folder = self.root / f"repo_{number}"
        folder.mkdir()
        session = make_session_at(str(folder), number)
        session["started_at"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        if inactive_minutes is not None:
            since = datetime.now(UTC) - timedelta(minutes=inactive_minutes)
            session["inactive_since"] = since.isoformat()
        path = self.root / f"repo_{number}.code-workspace"
        if workspace_file:
            path.write_text("{}", encoding="utf-8")
        if window:
            self.open_files.add(os.path.realpath(path).casefold())
        self.sessions.append(session)
        return session

    def snapshot(self) -> DetectionSnapshot:
        return DetectionSnapshot(
            processes=(),
            window_titles=(),
            pids=frozenset(),
            window_enum_ok=False,
            captured_at=datetime.now(UTC),
            open_workspaces=OpenWorkspaces(frozenset(self.open_files), True, None),
            setup_folders=frozenset(self.setup_folders),
        )

    def run(
        self, asker: WindowAsker | None = None, *, ask: bool = True
    ) -> dict[str, SessionAssessment]:
        """One run over all sessions; a fresh asker unless told otherwise."""
        if asker is None and ask:
            asker = WindowAsker()
        return build_assessments(self.sessions, window_asker=asker)

    def one(self, *, ask: bool = True) -> SessionAssessment:
        return self.run(ask=ask)[self.sessions[0]["folder"]]


@pytest.fixture
def mac(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Mac:
    world = _Mac(tmp_path)
    monkeypatch.setattr(detection, "HAS_WIN32GUI", False)
    monkeypatch.setattr(assessment, "capture_detection_snapshot", world.snapshot)
    monkeypatch.setattr(assessment, "load_label_catalogue", MagicMock())
    monkeypatch.setattr(
        assessment, "get_folder_git_state", lambda _path: (world.git, None)
    )
    monkeypatch.setattr(assessment, "_known_issue", lambda *_a: ({}, {}))
    monkeypatch.setattr(assessment, "_issue_facts", lambda *_a, **_k: world.facts)
    monkeypatch.setattr(
        assessment,
        "load_sessions",
        lambda: {"sessions": world.sessions, "last_updated": ""},
    )

    def read_status(code_app: Path | None) -> CodeStatus | None:
        world.asked(code_app)
        return world.status

    monkeypatch.setattr(assessment, "read_code_status", read_status)
    clock = SimpleNamespace(monotonic=lambda: world.clock)
    monkeypatch.setattr(macos_windows, "time", clock)
    monkeypatch.setattr(assessment, "time", clock)
    return world


class TestAsking:
    """``code --status`` is asked only right before an action."""

    def test_poll_never_asks(self, mac: _Mac) -> None:
        mac.add()

        mac.one(ask=False)

        mac.asked.assert_not_called()

    def test_listed_is_active_and_asked_once_per_30_minutes(self, mac: _Mac) -> None:
        session = mac.add()
        mac.status = CodeStatus((_title(1),), True)

        first = mac.one()
        mac.clock += 60
        second = mac.one()

        for result in (first, second):
            assert result.verdict.active
            assert result.signals.window_remembered
        assert mac.asked.call_count == 1
        assert "inactive_since" in session

        mac.clock += _LATER
        session.pop("inactive_since")
        assert mac.one().verdict.active
        assert mac.asked.call_count == 2
        assert mac.one().verdict.active
        assert mac.asked.call_count == 2

    def test_listed_stays_active_without_asking_again(self, mac: _Mac) -> None:
        mac.add()
        remember(mac.sessions[0]["folder"], Answer.LISTED)
        mac.clock += _LATER

        assert mac.one(ask=False).verdict.active

    def test_listed_then_not_listed_waits_and_asks_once_more(self, mac: _Mac) -> None:
        session = mac.add(inactive_minutes=None)
        remember(session["folder"], Answer.LISTED)
        mac.clock += _LATER

        first = mac.one()

        assert first.decision.action == SessionAction.SKIP
        assert not first.verdict.active
        assert mac.asked.call_count == 1

        session["inactive_since"] = (
            datetime.now(UTC) - timedelta(minutes=6)
        ).isoformat()
        second = mac.one()

        assert second.decision.action == SessionAction.DELETE
        assert mac.asked.call_count == 2

    def test_inactive_and_not_listed_acts_in_the_same_run(self, mac: _Mac) -> None:
        mac.add()

        assert mac.one().decision.action == SessionAction.DELETE
        assert mac.asked.call_count == 1

    @pytest.mark.parametrize(
        "status", [None, CodeStatus(("other window",), False)], ids=["none", "no list"]
    )
    def test_cant_tell_is_held_for_30_minutes(
        self, mac: _Mac, status: CodeStatus | None
    ) -> None:
        mac.add()
        mac.status = status

        first = mac.one()
        second = mac.one()

        for result in (first, second):
            assert result.signals.window_check == "cant_tell"
            assert result.decision.action == SessionAction.SKIP
        assert mac.asked.call_count == 1

        mac.clock += _LATER
        mac.status = _NOT_LISTED
        assert mac.one().decision.action == SessionAction.DELETE

    def test_missing_workspace_file_makes_no_call(self, mac: _Mac) -> None:
        mac.add(workspace_file=False)

        result = mac.one()

        assert result.signals.window_check == "cant_tell"
        mac.asked.assert_not_called()

    def test_one_call_serves_all_sessions(self, mac: _Mac) -> None:
        mac.add(1)
        mac.add(2)
        asker = WindowAsker()

        results = mac.run(asker)
        for session in mac.sessions:
            build_assessments([session], window_asker=asker)

        assert {r.decision.action for r in results.values()} == {SessionAction.DELETE}
        assert mac.asked.call_count == 1

    def test_answer_is_reused_for_60_seconds_only(self, mac: _Mac) -> None:
        mac.add()
        asker = WindowAsker()

        mac.run(asker)
        mac.clock += 61
        mac.run(asker)

        assert mac.asked.call_count == 2

    @pytest.mark.parametrize("case", ["may not act", "dirty", "held", "too recent"])
    def test_no_question_without_an_action(self, mac: _Mac, case: str) -> None:
        mac.add(inactive_minutes=1 if case == "too recent" else 6)
        asker = WindowAsker()
        if case == "may not act":
            asker = WindowAsker(lambda _session, _action: False)
        elif case == "dirty":
            mac.git = "Dirty"
        elif case == "held":
            mac.facts = make_issue_facts(dependency_blocked=True)

        mac.run(asker)

        mac.asked.assert_not_called()

    def test_silent_closed_forgets_every_answer_and_wait(self, mac: _Mac) -> None:
        mac.add(1, window=False)
        mac.add(2, window=False)
        remember(mac.sessions[0]["folder"], Answer.LISTED)
        remember(mac.sessions[1]["folder"], Answer.FAILED)

        results = mac.run()

        assert [recall(s["folder"]) for s in mac.sessions] == [None, None]
        assert {r.decision.action for r in results.values()} == {SessionAction.DELETE}

    def test_other_sessions_question_keeps_a_wait(self, mac: _Mac) -> None:
        failed = mac.add(1)
        mac.add(2)
        remember(failed["folder"], Answer.FAILED)

        results = mac.run()

        assert mac.asked.call_count == 1
        assert results[failed["folder"]].decision.reason == _FAILED_REASON
        entry = recall(failed["folder"])
        assert entry is not None and entry[0] == Answer.FAILED

    def test_window_remembered_is_audited_and_logged(
        self, mac: _Mac, caplog: pytest.LogCaptureFixture
    ) -> None:
        session = mac.add()
        remember(session["folder"], Answer.LISTED)

        with caplog.at_level(logging.DEBUG):
            result = mac.one()

        record = result.to_audit_record(session)
        assert record["signals"]["window_remembered"] is True
        assert "window_remembered=True" in caplog.text


def _fail_delete(
    monkeypatch: pytest.MonkeyPatch,
    session: VSCodeClaudeSession,
    result: SessionAssessment,
) -> None:
    monkeypatch.setattr(cleanup, "delete_session_folder", lambda *_a, **_k: False)
    cleanup.cleanup_session(session, result, "unused")


def _fail_restart(
    monkeypatch: pytest.MonkeyPatch,
    session: VSCodeClaudeSession,
    result: SessionAssessment,
) -> None:
    monkeypatch.setattr(
        session_restart,
        "load_sessions",
        lambda: {"sessions": [session], "last_updated": ""},
    )
    monkeypatch.setattr(session_restart, "_get_configured_repos", set)
    monkeypatch.setattr(
        session_restart,
        "_restart_session",
        lambda s, _run: RestartResult(s["folder"], skip_reason="launch failed"),
    )
    session_restart.restart_closed_sessions({session["folder"]: result}, {})


_FAILURES = pytest.mark.parametrize(
    ("fail", "stale", "action"),
    [
        (_fail_delete, True, SessionAction.DELETE),
        (_fail_restart, False, SessionAction.RESTART),
    ],
    ids=["delete", "restart"],
)


class TestFailedAction:
    """A failed delete or restart is not retried for 30 minutes (macOS only)."""

    @_FAILURES
    def test_no_question_and_no_action_for_30_minutes(
        self,
        mac: _Mac,
        monkeypatch: pytest.MonkeyPatch,
        fail: object,
        stale: bool,
        action: SessionAction,
    ) -> None:
        session = mac.add()
        mac.facts = make_issue_facts(is_stale=stale)
        acted = mac.one()
        assert acted.decision.action == action

        fail(monkeypatch, session, acted)  # type: ignore[operator]
        waiting = mac.one()

        assert waiting.decision.action == SessionAction.SKIP
        assert waiting.decision.reason == _FAILED_REASON
        assert mac.asked.call_count == 1

        mac.clock += _LATER
        assert mac.one().decision.action == action
        assert mac.asked.call_count == 2

    @_FAILURES
    def test_no_wait_without_a_window_check(
        self,
        mac: _Mac,
        monkeypatch: pytest.MonkeyPatch,
        fail: object,
        stale: bool,
        action: SessionAction,
    ) -> None:
        session = mac.add()
        result = make_assessment(session["folder"], action=action)
        assert result.signals.window_check is None

        fail(monkeypatch, session, replace(result))  # type: ignore[operator]

        assert recall(session["folder"]) is None


@dataclass
class _Deletes:
    """The scripted outcome of ``delete_session_folder`` and its calls."""

    succeeds: bool = True
    queue_on_failure: list[bool] = field(default_factory=list)


@pytest.fixture
def deletes(mac: _Mac, monkeypatch: pytest.MonkeyPatch) -> _Deletes:
    """Wire the Force-delete action to the scripted Mac."""
    script = _Deletes()

    def delete(*_args: object, queue_on_failure: bool = True) -> bool:
        script.queue_on_failure.append(queue_on_failure)
        return script.succeeds

    monkeypatch.setattr(sessions, "delete_session_folder", delete)
    monkeypatch.setattr(
        sessions, "load_sessions_strict", lambda: {"sessions": mac.sessions}
    )
    monkeypatch.setattr(
        sessions, "load_vscodeclaude_config", lambda: {"workspace_base": str(mac.root)}
    )
    monkeypatch.setattr(sessions, "snapshot_cache", lambda *_a: {})
    return script


def _force_delete(session: VSCodeClaudeSession) -> ActionResult:
    cell = SessionCell(
        folder=session["folder"],
        git="Clean",
        active=False,
        to_be_deleted=False,
        session_count=1,
        kind=None,
        no_launch=False,
        capacity=None,
        open_mode=None,
        can_delete=True,
    )
    # The action reads only the row's session cell; `deletes` replaces
    # `snapshot_cache`, so the registry and snapshot can stay empty.
    row = RowView(
        key=("owner/repo", 1),
        repo_name=RepoName("repo"),
        title="Issue 1",
        url="https://github.com/owner/repo/issues/1",
        selected_by=("active",),
        context=False,
        status=None,
        category=None,
        assignment="none",
        attention=Attention.NONE,
        attention_reasons=(),
        held=False,
        hold_reasons=(),
        next_action="",
        why=(),
        cells=CellMap({SESSION_CELL.name: cell}),
        priority=(),
        stale=frozenset(),
        next_to_pick=False,
        dimmed=False,
        busy=None,
    )
    view_mode = ViewMode("active", "Active", 10, "active", "colours")
    ctx = ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=RepoRegistry(),
        snapshot=empty_snapshot(view_mode, datetime.now(UTC)),
        repo=None,
    )
    return sessions.DELETE_SESSION_FOLDER.run(ctx, row)


class TestForceDelete:
    """Force-delete asks anew and goes ahead unless the window is listed."""

    def test_not_listed_deletes_right_after_the_window_closed(
        self, mac: _Mac, deletes: _Deletes
    ) -> None:
        session = mac.add(inactive_minutes=None)
        remember(session["folder"], Answer.LISTED)

        result = _force_delete(session)

        assert result.ok
        assert mac.asked.call_count == 1
        assert deletes.queue_on_failure == [True]

    def test_listed_is_refused(self, mac: _Mac, deletes: _Deletes) -> None:
        session = mac.add()
        mac.status = CodeStatus((_title(1),), True)

        result = _force_delete(session)

        assert not result.ok
        assert result.message == "window is open — not deleted"
        assert not deletes.queue_on_failure

    def test_cant_tell_deletes_and_a_failure_is_not_queued(
        self, mac: _Mac, deletes: _Deletes
    ) -> None:
        session = mac.add()
        mac.status = None
        deletes.succeeds = False

        result = _force_delete(session)

        assert not result.ok
        assert "Force-delete again" in result.message
        assert deletes.queue_on_failure == [False]

    @pytest.mark.parametrize("answer", list(Answer))
    def test_asks_despite_a_fresh_answer_or_wait(
        self, mac: _Mac, deletes: _Deletes, answer: Answer
    ) -> None:
        session = mac.add()
        remember(session["folder"], answer)

        assert _force_delete(session).ok
        assert mac.asked.call_count == 1
        assert recall(session["folder"]) is None

    def test_running_setup_process_refuses_without_asking(
        self, mac: _Mac, deletes: _Deletes
    ) -> None:
        session = mac.add()
        mac.setup_folders.add(os.path.realpath(session["folder"]))

        result = _force_delete(session)

        assert result.message == "session is active again — not deleted"
        mac.asked.assert_not_called()
        assert not deletes.queue_on_failure
