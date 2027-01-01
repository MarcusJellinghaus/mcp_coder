"""Tests for reopening closed sessions: eligibility, re-assessment copy, reopen."""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude import session_reopen, session_restart
from mcp_coder.workflows.vscodeclaude.assessment_layers import CONFIRMING_REASON
from mcp_coder.workflows.vscodeclaude.session_reopen import (
    ReopenResult,
    dirty_reopen_message,
    reopen_closed_session,
    reopen_copy,
    reopen_refusal,
)
from mcp_coder.workflows.vscodeclaude.session_restart import RestartResult
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DirtyReason,
    IssueState,
    SessionAction,
    SessionAssessment,
)
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import make_assessment, make_session_at

_ELIGIBLE = IssueState(
    is_open=True,
    is_stale=False,
    is_blocked=False,
    is_unassigned=False,
    is_eligible=True,
)


def _closed_session(
    *, git_status: str = "Clean", **issue_state: Any
) -> SessionAssessment:
    """An inactive session assessment with the given git status and issue state."""
    assessment = make_assessment("C:/work/issue-42", active=False)
    return replace(
        assessment,
        git_status=git_status,
        issue_state=replace(_ELIGIBLE, **issue_state),
    )


@pytest.mark.parametrize(
    ("assessment", "issue_number", "expected"),
    [
        (
            make_assessment("C:/work/issue-42", active=True),
            42,
            "session is already open",
        ),
        (_closed_session(), 0, "issue unknown"),
        (_closed_session(git_status="Missing"), 42, "folder missing"),
        (_closed_session(unknown=True), 42, "issue facts unknown"),
        (_closed_session(is_open=False, is_eligible=False), 42, "issue closed"),
        (
            _closed_session(
                is_ineligible=True,
                is_eligible=False,
                stale_target="status-05:bot-pickup",
            ),
            42,
            "status status-05:bot-pickup needs no session",
        ),
        (
            _closed_session(is_ineligible=True, is_eligible=False),
            42,
            "status needs no session",
        ),
        (
            _closed_session(is_unassigned=True, is_eligible=False),
            42,
            "unassigned — session will be removed",
        ),
        (
            _closed_session(is_blocked=True, is_eligible=False, blocked_label="wait"),
            42,
            "on hold: label wait",
        ),
        (
            _closed_session(dependency_blocked=True),
            42,
            "on hold: blocked by an open issue",
        ),
        (
            _closed_session(
                is_stale=True, is_eligible=False, stale_target="status-05:bot-pickup"
            ),
            42,
            None,
        ),
        (_closed_session(git_status="Dirty"), 42, None),
        (
            _closed_session(git_status="Dirty", is_open=False, is_eligible=False),
            42,
            "issue closed",
        ),
        (_closed_session(), 42, None),
        (_closed_session(no_status_label=True), 42, "no status label"),
        (
            _closed_session(git_status="Dirty", no_status_label=True),
            42,
            "no status label",
        ),
        (
            _closed_session(is_open=False, is_eligible=False, no_status_label=True),
            42,
            "issue closed",
        ),
    ],
    ids=[
        "active",
        "issue_zero",
        "folder_missing",
        "facts_unknown",
        "closed",
        "ineligible_with_status",
        "ineligible_without_status",
        "unassigned",
        "label_hold",
        "native_blocker",
        "stale_eligible_is_reopenable",
        "dirty_eligible_is_reopenable",
        "dirty_closed_is_refused",
        "eligible_clean_is_reopenable",
        "no_status_label",
        "dirty_no_status_label",
        "closed_no_status_label",
    ],
)
def test_reopen_refusal(
    assessment: SessionAssessment, issue_number: int, expected: str | None
) -> None:
    """Each refusal cause yields its reason; reopenable sessions yield None."""
    assert reopen_refusal(assessment, issue_number) == expected


def test_reopen_refusal_unassigned_held_names_the_manual_removal() -> None:
    """Where windows can't be checked the session is not removed automatically."""
    assessment = _closed_session(is_unassigned=True, is_eligible=False)
    held = replace(
        assessment,
        signals=replace(assessment.signals, windows_uncheckable=True),
    )
    assert reopen_refusal(held, 42) == "unassigned — remove folder (right-click)"


@pytest.mark.parametrize(
    ("blockers", "expected"),
    [
        (("#1588",), "on hold: blocked by #1588"),
        (
            ("#1588", "#7 (other/repo)"),
            "on hold: blocked by #1588, #7 (other/repo)",
        ),
    ],
    ids=["one", "two"],
)
def test_reopen_refusal_names_the_blockers(
    blockers: tuple[str, ...], expected: str
) -> None:
    assessment = _closed_session(dependency_blocked=True)
    assert reopen_refusal(assessment, 42, blockers) == expected


def test_reopen_refusal_blockers_only_for_a_native_blocker() -> None:
    """Blocker refs do not refuse an issue that has no open native blocker."""
    assert reopen_refusal(_closed_session(), 42, ("#1588",)) is None


@pytest.mark.parametrize(
    "issue_state",
    [{}, {"is_open": False, "is_eligible": False}],
    ids=["eligible", "closed"],
)
def test_reopen_refusal_ignores_decision(issue_state: dict[str, Any]) -> None:
    """A confirming SKIP decision does not change the result."""
    assessment = _closed_session(**issue_state)
    confirming = replace(
        assessment,
        decision=Decision(
            action=SessionAction.SKIP,
            reason=CONFIRMING_REASON,
            destructive=False,
        ),
    )
    assert reopen_refusal(confirming, 42) == reopen_refusal(assessment, 42)


# ------------------------------------------------------------------ reopen_copy


@pytest.mark.parametrize("last_active", [None, True, False])
def test_reopen_copy_overrides_only_status(last_active: bool | None) -> None:
    """The copy carries the current status and the stored ``last_active``."""
    session = make_session_at("C:/work/issue-42")
    session["last_active"] = last_active

    copy = reopen_copy(session, "status-04:plan-review")

    assert copy["last_active"] is last_active
    assert copy["status"] == "status-04:plan-review"
    assert copy["folder"] == session["folder"]
    assert session["last_active"] is last_active
    assert session["status"] == "status-07:code-review"


def test_reopen_copy_without_status_keeps_stored_status() -> None:
    session = make_session_at("C:/work/issue-42")

    copy = reopen_copy(session, None)

    assert copy == session
    assert copy is not session


# ------------------------------------------------------- reopen_closed_session


class _FakeReopen:
    """Records the G2 calls ``reopen_closed_session`` makes."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        restarts: bool = True,
        skip_reason: str | None = None,
        launch_error: Exception | None = None,
        pid_error: Exception | None = None,
        configured: frozenset[str] = frozenset({"owner/repo"}),
    ) -> None:
        self.restarts = restarts
        self.skip_reason = skip_reason
        self.launch_error = launch_error
        self.pid_error = pid_error
        self.restart_calls: list[tuple[Any, ...]] = []
        self.launch_calls: list[tuple[Any, ...]] = []
        self.pid_calls: list[tuple[str, int, str | None]] = []
        monkeypatch.setattr(
            session_reopen, "_get_configured_repos", lambda: set(configured)
        )
        monkeypatch.setattr(session_reopen, "restart_closed_sessions", self.restart)
        monkeypatch.setattr(session_restart, "launch_vscode", self.launch)
        monkeypatch.setattr(session_restart, "update_session_pid", self.update_pid)

    def restart(
        self,
        assessments: dict[str, SessionAssessment],
        cached: dict[str, dict[int, IssueData]],
    ) -> list[RestartResult]:
        self.restart_calls.append((assessments, cached))
        (folder,) = assessments
        if self.restarts:
            return [RestartResult(folder, session=make_session_at(folder))]
        if self.skip_reason is not None:
            return [RestartResult(folder, skip_reason=self.skip_reason)]
        return []

    def launch(self, *args: Any) -> int:
        self.launch_calls.append(args)
        if self.launch_error is not None:
            raise self.launch_error
        return 4321

    def update_pid(
        self, folder: str, pid: int, *, restarted_at: str | None = None
    ) -> None:
        self.pid_calls.append((folder, pid, restarted_at))
        if self.pid_error is not None:
            raise self.pid_error

    def called(self) -> bool:
        return bool(self.restart_calls or self.launch_calls or self.pid_calls)


def _reopenable(folder: str, *, git_status: str = "Clean") -> SessionAssessment:
    return replace(
        make_assessment(folder, active=False),
        git_status=git_status,
        issue_state=_ELIGIBLE,
    )


CACHE: dict[str, dict[int, IssueData]] = {
    "owner/repo": {42: make_issue_data(number=42, labels=["status-07:code-review"])}
}


def test_reopen_refused_calls_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeReopen(monkeypatch)
    folder = "C:/work/issue-42"
    assessment = replace(
        _reopenable(folder), issue_state=replace(_ELIGIBLE, is_open=False)
    )

    result = reopen_closed_session(make_session_at(folder), assessment, CACHE)

    assert result == ReopenResult(False, "issue closed")
    assert not fake.called()


def test_reopen_dirty_without_status_label_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A dirty folder whose issue has no status label is not launched."""
    fake = _FakeReopen(monkeypatch)
    folder = "C:/work/issue-42"
    assessment = replace(
        _reopenable(folder, git_status="Dirty"),
        issue_state=replace(_ELIGIBLE, no_status_label=True),
    )

    result = reopen_closed_session(make_session_at(folder), assessment, CACHE)

    assert result == ReopenResult(False, "no status label")
    assert not fake.called()


@pytest.mark.parametrize(
    ("reason", "text"),
    [
        (None, "uncommitted changes"),
        ("uncommitted", "uncommitted changes"),
        ("unpushed", "unpushed commits"),
    ],
)
def test_reopen_dirty_launches_as_is(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    reason: DirtyReason | None,
    text: str,
) -> None:
    """A dirty folder gets VS Code on its workspace file, no restart flow."""
    fake = _FakeReopen(monkeypatch)
    folder = tmp_path / "repo_42"
    folder.mkdir()
    workspace_file = tmp_path / "repo_42.code-workspace"
    workspace_file.write_text("{}")

    result = reopen_closed_session(
        make_session_at(str(folder)),
        replace(_reopenable(str(folder), git_status="Dirty"), dirty_reason=reason),
        CACHE,
    )

    assert result == ReopenResult(True, dirty_reopen_message(reason))
    assert result.message == f"opened as is ({text}) — session files not updated"
    assert fake.launch_calls == [(workspace_file, folder)]
    assert len(fake.pid_calls) == 1
    assert fake.pid_calls[0][:2] == (str(folder), 4321)
    assert fake.pid_calls[0][2] is not None
    assert not fake.restart_calls


def test_reopen_dirty_launch_error_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A failing VS Code launch is a failed result, not an exception."""
    fake = _FakeReopen(monkeypatch, launch_error=OSError("code not found"))
    folder = tmp_path / "repo_42"
    folder.mkdir()
    (tmp_path / "repo_42.code-workspace").write_text("{}")

    result = reopen_closed_session(
        make_session_at(str(folder)),
        _reopenable(str(folder), git_status="Dirty"),
        CACHE,
    )

    assert result == ReopenResult(False, "launch failed: code not found")
    assert len(fake.launch_calls) == 1
    assert not fake.pid_calls


def test_reopen_dirty_pid_failure_reports_session_not_saved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A window opened without a stored PID is a failed result, not an exception."""
    fake = _FakeReopen(monkeypatch, pid_error=OSError("store locked"))
    folder = tmp_path / "repo_42"
    folder.mkdir()
    (tmp_path / "repo_42.code-workspace").write_text("{}")

    result = reopen_closed_session(
        make_session_at(str(folder)),
        _reopenable(str(folder), git_status="Dirty"),
        CACHE,
    )

    assert result == ReopenResult(False, "window opened, session not saved")
    assert len(fake.launch_calls) == 1
    assert not fake.restart_calls


def test_reopen_dirty_of_unconfigured_repo_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A dirty session of a repo no longer in the config is refused like a clean one."""
    fake = _FakeReopen(monkeypatch, configured=frozenset({"other/repo"}))
    folder = tmp_path / "repo_42"
    folder.mkdir()
    (tmp_path / "repo_42.code-workspace").write_text("{}")

    result = reopen_closed_session(
        make_session_at(str(folder)),
        _reopenable(str(folder), git_status="Dirty"),
        CACHE,
    )

    assert result == ReopenResult(False, "repo owner/repo not in config")
    assert not fake.called()


def test_reopen_names_the_blockers_in_the_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeReopen(monkeypatch)
    folder = "C:/work/issue-42"
    assessment = replace(
        _reopenable(folder),
        issue_state=replace(_ELIGIBLE, dependency_blocked=True),
    )

    result = reopen_closed_session(
        make_session_at(folder), assessment, CACHE, blockers=("#1588",)
    )

    assert result == ReopenResult(False, "on hold: blocked by #1588")
    assert not fake.called()


def test_reopen_dirty_without_workspace_file_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeReopen(monkeypatch)
    folder = tmp_path / "repo_42"
    folder.mkdir()

    result = reopen_closed_session(
        make_session_at(str(folder)),
        _reopenable(str(folder), git_status="Dirty"),
        CACHE,
    )

    assert result == ReopenResult(False, "workspace file missing")
    assert not fake.called()


def test_reopen_restart_uses_cached_issues(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeReopen(monkeypatch)
    folder = "C:/work/issue-42"
    assessment = _reopenable(folder)

    result = reopen_closed_session(make_session_at(folder), assessment, CACHE)

    assert result == ReopenResult(True, "reopened session for #42")
    assert fake.restart_calls == [({folder: assessment}, CACHE)]
    assert fake.restart_calls[0][1] is CACHE
    assert not fake.launch_calls


@pytest.mark.parametrize(
    ("skip_reason", "message"),
    [
        ("branch check: No branch", "branch check: No branch"),
        (None, "not reopened — see hub.log"),
    ],
    ids=["reason", "no reason"],
)
def test_reopen_restart_skipped_returns_skip_reason(
    monkeypatch: pytest.MonkeyPatch, skip_reason: str | None, message: str
) -> None:
    fake = _FakeReopen(monkeypatch, restarts=False, skip_reason=skip_reason)
    folder = "C:/work/issue-42"

    result = reopen_closed_session(make_session_at(folder), _reopenable(folder), CACHE)

    assert result == ReopenResult(False, message)
    assert not fake.launch_calls
    assert not fake.pid_calls


def test_reopen_without_restart_decision_returns_decision_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeReopen(monkeypatch)
    folder = "C:/work/issue-42"
    assessment = replace(
        _reopenable(folder),
        decision=Decision(
            action=SessionAction.SKIP,
            reason=CONFIRMING_REASON,
            destructive=False,
        ),
    )

    result = reopen_closed_session(make_session_at(folder), assessment, CACHE)

    assert result == ReopenResult(False, CONFIRMING_REASON)
    assert not fake.called()


def test_reopen_dirty_clears_inactive_since_in_the_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The reopen's restart time resets the stored inactivity clock."""
    sessions_file = tmp_path / "sessions.json"
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
        lambda: sessions_file,
    )
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_pid_create_time",
        lambda pid: 1000.0,
    )
    monkeypatch.setattr(session_reopen, "_get_configured_repos", lambda: {"owner/repo"})
    monkeypatch.setattr(session_restart, "launch_vscode", lambda *args: 4321)
    folder = tmp_path / "repo_42"
    folder.mkdir()
    (tmp_path / "repo_42.code-workspace").write_text("{}")
    reopened = make_session_at(str(folder), 42)
    reopened["inactive_since"] = "2026-01-01T00:00:00+00:00"
    other = make_session_at("C:/work/b", 2)
    other["inactive_since"] = "2026-01-01T00:00:00+00:00"
    sessions_file.write_text(
        json.dumps({"sessions": [reopened, other], "last_updated": ""})
    )

    result = reopen_closed_session(
        reopened, _reopenable(str(folder), git_status="Dirty"), CACHE
    )

    assert result.ok is True
    stored = {s["folder"]: s for s in load_sessions()["sessions"]}
    assert "inactive_since" not in stored[str(folder)]
    assert stored[str(folder)]["vscode_pid"] == 4321
    assert stored["C:/work/b"]["inactive_since"] == "2026-01-01T00:00:00+00:00"
