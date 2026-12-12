"""Tests for hub.core.actions.sessions: ``reopen_session`` (reopen a closed session)."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Iterator
from typing import Any

import pytest

from mcp_coder.hub.core.actions import sessions
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.sessions import REOPEN_SESSION
from mcp_coder.hub.core.assess.hold import BlockerHold, LabelHold
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.cycles.launch_log import LOGGER_NAME
from mcp_coder.hub.core.detection_lock import DETECTION_LOCK
from mcp_coder.hub.core.interactive import SESSIONS_LOCK
from mcp_coder.hub.core.links import IssueRef
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.session_reopen import (
    ReopenResult,
    dirty_reopen_message,
)
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    LivenessRule,
    LivenessVerdict,
    SessionAssessment,
    VSCodeClaudeSession,
)
from tests.hub.builders import (
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.session_fixtures import make_assessment, make_session

FOLDER = "C:/w/repo_1"
STATUS = "status-04:plan-review"
REOPENED = ReopenResult(True, "reopened session for #1")


@pytest.fixture(autouse=True)
def _locks_free() -> Iterator[None]:
    """Fail fast when a test leaves either lock held."""
    yield
    assert not SESSIONS_LOCK.locked()
    assert not DETECTION_LOCK.locked()


def _row(
    git: str = "Clean", *, dirty_reason: DirtyReason | None = None, **overrides: Any
) -> RowView:
    cell = SessionCell(
        folder=FOLDER,
        git=git,
        dirty_reason=dirty_reason,
        active=False,
        to_be_deleted=False,
        session_count=1,
        kind=None,
        no_launch=False,
        capacity=None,
        open_mode="reopen",
        can_delete=True,
    )
    return make_row(cells=CellMap({SESSION_CELL.name: cell}), **overrides)


def _ctx() -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=make_snapshot(
            issues={("owner/repo", 1): make_issue(1, labels=[STATUS])}
        ),
        repo=None,
    )


def _launch_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == LOGGER_NAME and r.levelno == logging.INFO
    ]


class _FakeReopenRun:
    """Scripted stored session, re-assessment and reopen; records lock state."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        stored: list[VSCodeClaudeSession],
        result: ReopenResult = REOPENED,
    ) -> None:
        self.stored = stored
        self.result = result
        self.assessed: list[list[VSCodeClaudeSession]] = []
        self.assess_kwargs: list[dict[str, Any]] = []
        self.reopen_calls: list[tuple[VSCodeClaudeSession, SessionAssessment]] = []
        self.reopen_blockers: list[tuple[str, ...]] = []
        self.locks_in_assess: list[tuple[bool, bool]] = []
        self.locks_in_reopen: list[tuple[bool, bool]] = []
        monkeypatch.setattr(sessions, "load_sessions_strict", self.load)
        monkeypatch.setattr(sessions, "build_assessments", self.build)
        monkeypatch.setattr(sessions, "reopen_closed_session", self.reopen)

    def load(self) -> dict[str, Any]:
        return {"sessions": list(self.stored), "last_updated": ""}

    def build(
        self, session_list: list[VSCodeClaudeSession], cache: Any, **kwargs: Any
    ) -> dict[str, SessionAssessment]:
        del cache
        self.locks_in_assess.append((SESSIONS_LOCK.locked(), DETECTION_LOCK.locked()))
        self.assessed.append(session_list)
        self.assess_kwargs.append(kwargs)
        inactive = LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH)
        return {
            s["folder"]: dataclasses.replace(
                make_assessment(s["folder"]), verdict=inactive
            )
            for s in session_list
        }

    def reopen(
        self,
        session: VSCodeClaudeSession,
        assessment: SessionAssessment,
        cache: dict[str, dict[int, IssueData]],
        blockers: tuple[str, ...] = (),
    ) -> ReopenResult:
        del cache
        self.locks_in_reopen.append((SESSIONS_LOCK.locked(), DETECTION_LOCK.locked()))
        self.reopen_calls.append((session, assessment))
        self.reopen_blockers.append(tuple(blockers))
        return self.result


def test_reopen_holds_detection_lock_only_while_assessing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeReopenRun(monkeypatch, stored=[make_session(1, folder=FOLDER)])

    REOPEN_SESSION.run(_ctx(), _row())

    assert fake.locks_in_assess == [(True, True)]
    assert fake.locks_in_reopen == [(True, False)]


def test_reopen_assesses_a_copy_with_the_current_status(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    session = make_session(1, folder=FOLDER)
    session["last_active"] = True
    fake = _FakeReopenRun(monkeypatch, stored=[make_session(2), session])

    result = REOPEN_SESSION.run(_ctx(), _row())

    assert result.ok is True
    assert result.message == "reopened session for #1"
    assert dict(result.refresh) == {"sessions": False}
    assert len(fake.assessed) == 1
    assert len(fake.assessed[0]) == 1
    copy = fake.assessed[0][0]
    assert copy["folder"] == FOLDER
    assert copy["last_active"] == session["last_active"]
    assert copy["status"] == STATUS
    assert fake.assess_kwargs[0]["fetch_missing"] is False
    assert fake.assess_kwargs[0]["decision_log_level"] == logging.DEBUG
    assert fake.assess_kwargs[0]["user_requested"] is True
    assert fake.reopen_calls[0][0] == session
    assert session["last_active"] is True
    assert "inactive_since" not in session
    assert _launch_lines(caplog) == ["owner/repo#1 reopened: reopened session for #1"]


def test_reopen_failure_returns_reason_and_logs_nothing(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    _FakeReopenRun(
        monkeypatch,
        stored=[make_session(1, folder=FOLDER)],
        result=ReopenResult(False, "branch check: No branch"),
    )

    result = REOPEN_SESSION.run(_ctx(), _row())

    assert result.ok is False
    assert result.message == "branch check: No branch"
    assert not _launch_lines(caplog)


def test_reopen_passes_the_row_blockers(monkeypatch: pytest.MonkeyPatch) -> None:
    """The row's known blockers reach the reopen, so a refusal can name them."""
    fake = _FakeReopenRun(monkeypatch, stored=[make_session(1, folder=FOLDER)])
    holds = (
        BlockerHold("blocked by #7", ref=IssueRef(("owner/repo", 7), "open")),
        BlockerHold("blocked by #3 (other/x)", ref=IssueRef(("other/x", 3), "open")),
        BlockerHold("+1 more"),
        LabelHold("wait"),
    )

    REOPEN_SESSION.run(_ctx(), _row(hold_reasons=holds))

    assert fake.reopen_blockers == [("#7", "#3 (other/x)")]


def test_reopen_session_gone_from_file_is_not_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeReopenRun(monkeypatch, stored=[make_session(2)])

    result = REOPEN_SESSION.run(_ctx(), _row())

    assert result.ok is False
    assert result.message == "session no longer exists"
    assert not fake.assessed
    assert not fake.reopen_calls


def test_reopen_confirm_names_issue_folder_and_git() -> None:
    assert REOPEN_SESSION.confirm is not None

    text = REOPEN_SESSION.confirm(_row())

    assert text == (
        "Reopen session for #1?\n"
        f"Folder: {FOLDER} · Git: Clean · "
        "VS Code and Claude will start in this folder."
    )


@pytest.mark.parametrize(("git", "notice"), [("Dirty", True), ("Clean", False)])
def test_reopen_confirm_dirty_notice(git: str, notice: bool) -> None:
    assert REOPEN_SESSION.confirm is not None

    text = REOPEN_SESSION.confirm(_row(git))

    assert text is not None
    assert (
        "opened as is (uncommitted changes) — session files not updated" in text
    ) is notice


@pytest.mark.parametrize("reason", ["unpushed", "stash"])
def test_reopen_confirm_dirty_notice_names_the_reason(reason: DirtyReason) -> None:
    assert REOPEN_SESSION.confirm is not None

    text = REOPEN_SESSION.confirm(_row("Dirty", dirty_reason=reason))

    assert text is not None
    assert text.endswith("\n" + dirty_reopen_message(reason))
    assert "uncommitted" not in text
