"""Test cleanup functions for VSCode Claude.

Cleanup is an assessment consumer: ``get_stale_sessions``,
``cleanup_stale_sessions`` and ``delete_session_folder`` read a prebuilt
:class:`SessionAssessment` map (built once per run by ``build_assessments``).
The eligibility / git-status safety matrix is decided upstream in
``assess_session`` and covered by ``test_assessment.py``; these tests cover the
consumer behaviour: action dispatch, deletion ordering, the lock-failure veto,
and the ``.to_be_deleted`` retry loop.
"""

import json
import logging
import shutil
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.utils.folder_deletion import DeletionFailureReason, DeletionResult
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    CONFIRMING_REASON,
    INACTIVE_CONFIRM_SECONDS,
    decide,
)
from mcp_coder.workflows.vscodeclaude.cleanup import (
    cleanup_session,
    cleanup_stale_sessions,
    delete_session_folder,
)
from mcp_coder.workflows.vscodeclaude.helpers import (
    TO_BE_DELETED_FILENAME,
    load_to_be_deleted,
)
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DetectionSignals,
    IssueState,
    LaunchOutcome,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
    VSCodeClaudeSession,
)


def _session(folder: Path | str, *, issue_number: int = 123) -> VSCodeClaudeSession:
    """Build a minimal session dict pointing at ``folder``."""
    return {
        "folder": str(folder),
        "repo": "owner/repo",
        "issue_number": issue_number,
        "status": "status-07:code-review",
        "vscode_pid": None,
        "vscode_pid_create_time": None,
        "last_active": None,
        "last_active_rule": None,
        "started_at": "2024-01-01T00:00:00Z",
        "is_intervention": False,
    }


def _assessment(
    folder: Path | str,
    *,
    active: bool = False,
    action: SessionAction = SessionAction.DELETE,
    reason: str = "stale",
    rule: LivenessRule | None = None,
    inactive_seconds: float | None = INACTIVE_CONFIRM_SECONDS,
) -> SessionAssessment:
    """Build a minimal :class:`SessionAssessment` for cleanup consumer tests.

    Cleanup reads ``verdict``, ``transition`` (retry-loop guard) and
    ``decision.{action,reason}``; the remaining typed sub-results are filled
    with neutral defaults. The default ``inactive_seconds`` passes the time
    guard.
    """
    signals = DetectionSignals(
        folder_exists=True,
        title_match=active,
        cmdline_match=False,
        pid_alive=False,
        found_pid=None,
        age_seconds=0.0,
        within_grace=False,
        directory_empty=False,
        window_count=0,
        title_authoritative=False,
    )
    if rule is None:
        rule = LivenessRule.TITLE if active else LivenessRule.NO_MATCH
    return SessionAssessment(
        folder=str(folder),
        signals=signals,
        verdict=LivenessVerdict(active=active, rule=rule),
        issue_state=IssueState(
            is_open=True,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=False,
        ),
        transition=Transition(
            flipped_to_inactive=False,
            prior_last_active=False,
            inactive_seconds=inactive_seconds,
        ),
        decision=Decision(
            action=action,
            reason=reason,
            destructive=action == SessionAction.DELETE,
        ),
    )


def _patch_sessions_file(
    monkeypatch: pytest.MonkeyPatch,
    sessions_file: Path,
    sessions: list[VSCodeClaudeSession],
) -> None:
    """Point ``load_sessions`` at ``sessions_file`` seeded with ``sessions``."""
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
        lambda: sessions_file,
    )
    sessions_file.write_text(
        json.dumps({"sessions": sessions, "last_updated": "2024-01-01T00:00:00Z"})
    )


class TestCleanup:
    """Test cleanup_stale_sessions action dispatch and delete_session_folder."""

    def test_cleanup_stale_sessions_dry_run(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Dry run reports a DELETE but doesn't delete."""
        folder = tmp_path / "stale_folder"
        folder.mkdir()
        session = _session(folder)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (session, _assessment(folder, action=SessionAction.DELETE))
            ],
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=True
        )

        assert folder.exists()
        assert result.get("deleted", []) == []
        assert "Add --cleanup to delete" in capsys.readouterr().out

    def test_cleanup_stale_sessions_skips_dirty(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """SKIP action keeps the folder and reports it as skipped."""
        folder = tmp_path / "dirty_folder"
        folder.mkdir()
        session = _session(folder, issue_number=456)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (
                    session,
                    _assessment(folder, action=SessionAction.SKIP, reason="dirty"),
                )
            ],
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=False
        )

        assert folder.exists()
        assert str(folder) in result.get("skipped", [])

    @pytest.mark.parametrize(
        ("log_level", "expected"),
        [(logging.DEBUG, logging.DEBUG), (None, logging.WARNING)],
    )
    def test_cleanup_stale_sessions_skip_log_level(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
        log_level: int | None,
        expected: int,
    ) -> None:
        """log_level sets the level of the "Skipping (" line; WARNING without it."""
        folder = tmp_path / "dirty_folder"
        folder.mkdir()
        session = _session(folder, issue_number=456)
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (
                    session,
                    _assessment(folder, action=SessionAction.SKIP, reason="dirty"),
                )
            ],
        )
        kwargs: dict[str, Any] = {} if log_level is None else {"log_level": log_level}

        with caplog.at_level(logging.DEBUG):
            cleanup_stale_sessions(
                workspace_base=str(tmp_path), assessments={}, dry_run=True, **kwargs
            )

        records = [r for r in caplog.records if "Skipping (" in r.getMessage()]
        assert records and all(r.levelno == expected for r in records)

    def test_cleanup_stale_sessions_reports_unconfirmed_restart_as_skipped(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """An eligible session that just went inactive is skipped and reported."""
        folder = tmp_path / "fresh_inactive"
        folder.mkdir()
        session = _session(folder, issue_number=321)
        sessions_file = tmp_path / "sessions.json"
        _patch_sessions_file(monkeypatch, sessions_file, [session])

        verdict = LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH)
        transition = Transition(flipped_to_inactive=False, prior_last_active=None)
        issue_state = IssueState(
            is_open=True,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=True,
        )
        decision = decide(verdict, issue_state, transition, "Clean", False)
        assert decision == Decision(
            action=SessionAction.SKIP, reason=CONFIRMING_REASON, destructive=False
        )
        assessment = SessionAssessment(
            folder=str(folder),
            signals=_assessment(folder).signals,
            verdict=verdict,
            issue_state=issue_state,
            transition=transition,
            decision=decision,
            git_status="Clean",
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path),
            assessments={str(folder): assessment},
            dry_run=False,
        )

        assert folder.exists()
        assert result == {"deleted": [], "skipped": [str(folder)]}
        assert f"Skipping ({CONFIRMING_REASON})" in capsys.readouterr().out

    @pytest.mark.parametrize("dry_run", [True, False])
    def test_cleanup_stale_sessions_leaves_hold_alone(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
        dry_run: bool,
    ) -> None:
        """A HOLD session is kept, not reported as skipped, and raises no warning."""
        folder = tmp_path / "hold_folder"
        folder.mkdir()
        session = _session(folder, issue_number=654)
        sessions_file = tmp_path / "sessions.json"
        _patch_sessions_file(monkeypatch, sessions_file, [session])
        hold = _assessment(
            folder, action=SessionAction.HOLD, reason="blocked by dependency"
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path),
            assessments={str(folder): hold},
            dry_run=dry_run,
        )

        assert folder.exists()
        assert result == {"deleted": [], "skipped": []}
        assert "[WARN]" not in capsys.readouterr().out
        assert not [r for r in caplog.records if r.levelname == "WARNING"]

    def test_cleanup_stale_sessions_deletes_clean(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """DELETE action deletes via delete_session_folder."""
        folder = tmp_path / "clean_folder"
        folder.mkdir()
        session = _session(folder, issue_number=789)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (session, _assessment(folder, action=SessionAction.DELETE))
            ],
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.delete_session_folder",
            lambda s, workspace_base="": True,
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=False
        )

        assert str(folder) in result.get("deleted", [])

    def test_delete_session_folder_removes_folder_then_workspace(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """DELETE removes folder, then workspace file, then session record."""
        folder = tmp_path / "to_delete"
        folder.mkdir()
        (folder / "file.txt").write_text("test")
        workspace_file = tmp_path / "to_delete.code-workspace"
        workspace_file.write_text("{}")

        session = _session(folder)
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            lambda f: True,
        )

        result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is True
        assert not folder.exists()
        assert not workspace_file.exists()

    def test_delete_session_folder_handles_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Handles already-deleted folder gracefully (removes session record)."""
        session = _session(tmp_path / "nonexistent")
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            lambda f: True,
        )

        result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is True

    def test_delete_session_folder_uses_safe_delete(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Verifies safe_delete_folder is called for folder deletion."""
        folder = tmp_path / "test_folder"
        folder.mkdir()

        safe_delete_called: list[Path] = []

        def mock_safe_delete(path: Path, **kwargs: object) -> DeletionResult:
            safe_delete_called.append(path)
            if Path(path).exists():
                shutil.rmtree(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            lambda f: True,
        )

        session = _session(folder)
        result = delete_session_folder(session, workspace_base=str(tmp_path))

        assert result is True
        assert safe_delete_called == [folder]

    def test_cleanup_stale_sessions_empty(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Reports when no stale sessions."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [],
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=True
        )

        assert result == {"deleted": [], "skipped": []}
        assert "No stale sessions" in capsys.readouterr().out

    def test_cleanup_handles_missing_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """REMOVE_MISSING removes session when folder is missing."""
        folder = tmp_path / "missing_folder"  # not created
        session = _session(folder, issue_number=999)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (session, _assessment(folder, action=SessionAction.REMOVE_MISSING))
            ],
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            lambda f: True,
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=False
        )

        assert str(folder) in result.get("deleted", [])

    def test_cleanup_missing_unlinks_orphan_workspace_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """REMOVE_MISSING removes orphan ``.code-workspace`` file and session record.

        Reproduces the orphan-workspace -> false-active -> cleanup-skipped loop
        from issue #953: a session whose folder was deleted but whose
        ``.code-workspace`` file lingered in workspace_base.
        """
        folder_name = "missing_folder"
        folder = tmp_path / folder_name
        session = _session(folder, issue_number=999)

        orphan_workspace = tmp_path / f"{folder_name}.code-workspace"
        orphan_workspace.write_text("{}")

        removed_folders: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (session, _assessment(folder, action=SessionAction.REMOVE_MISSING))
            ],
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session",
            removed_folders.append,
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=False
        )

        assert not orphan_workspace.exists()
        assert removed_folders == [str(folder)]
        assert str(folder) in result.get("deleted", [])

    def test_cleanup_missing_dry_run_keeps_orphan_workspace_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Dry run reports REMOVE_MISSING without unlinking the orphan."""
        folder_name = "missing_folder"
        folder = tmp_path / folder_name
        session = _session(folder, issue_number=999)

        orphan_workspace = tmp_path / f"{folder_name}.code-workspace"
        orphan_workspace.write_text("{}")

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (session, _assessment(folder, action=SessionAction.REMOVE_MISSING))
            ],
        )

        cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=True
        )

        assert orphan_workspace.exists()

    def test_cleanup_skips_no_git_folder(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """SKIP action reports the decision reason and keeps the folder."""
        folder = tmp_path / "no_git_folder"
        folder.mkdir()
        (folder / "some_file.txt").write_text("x")
        session = _session(folder, issue_number=888)

        reason = "unverified git status (No Git), non-empty"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (session, _assessment(folder, action=SessionAction.SKIP, reason=reason))
            ],
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=False
        )

        assert folder.exists()
        assert str(folder) in result.get("skipped", [])
        assert reason in capsys.readouterr().out

    def test_cleanup_deletes_empty_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An empty folder decided DELETE upstream is deleted (no re-check here)."""
        folder = tmp_path / "empty_folder"
        folder.mkdir()  # empty folder, no files
        session = _session(folder, issue_number=888)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.get_stale_sessions",
            lambda assessments: [
                (
                    session,
                    _assessment(
                        folder, action=SessionAction.DELETE, reason="closed (empty)"
                    ),
                )
            ],
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.delete_session_folder",
            lambda s, workspace_base="": True,
        )

        result = cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments={}, dry_run=False
        )

        assert str(folder) in result.get("deleted", [])
        assert str(folder) not in result.get("skipped", [])


class TestCompositionScenarios:
    """Cross-cutting acceptance scenarios for the migrated cleanup path."""

    def test_orphan_workspace_file_end_to_end(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Scenario A — orphan workspace file + missing folder self-clean.

        One cleanup pass over a REMOVE_MISSING session whose folder is gone but
        whose ``.code-workspace`` file and ``.to_be_deleted`` entry linger must
        remove all three: session record, orphan workspace file, registry entry.
        The Missing branch must not attempt deletion of an absent folder.
        """
        from mcp_coder.workflows.vscodeclaude.sessions import load_sessions

        sessions_file = tmp_path / "sessions.json"
        folder_name = "mcp_coder_188"
        folder = tmp_path / folder_name  # absent on disk

        orphan_workspace = tmp_path / f"{folder_name}.code-workspace"
        orphan_workspace.write_text("{}")
        (tmp_path / TO_BE_DELETED_FILENAME).write_text(f"{folder_name}\n")

        session = _session(folder, issue_number=188)
        _patch_sessions_file(monkeypatch, sessions_file, [session])

        safe_delete_calls: list[Path] = []

        def mock_safe_delete(path: Path) -> DeletionResult:
            safe_delete_calls.append(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )

        assessments = {
            str(folder): _assessment(
                folder, action=SessionAction.REMOVE_MISSING, reason="folder missing"
            )
        }
        cleanup_stale_sessions(
            workspace_base=str(tmp_path), assessments=assessments, dry_run=False
        )

        # Session record removed from sessions.json.
        assert load_sessions()["sessions"] == []
        # Orphan workspace file unlinked.
        assert not orphan_workspace.exists()
        # .to_be_deleted entry cleared (folder already gone, no assessment-active).
        assert load_to_be_deleted(str(tmp_path)) == set()
        # Missing branch must not attempt deletion of an absent folder.
        assert safe_delete_calls == []

    def test_live_folder_spared_in_retry_queue(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Scenario B — a live folder in the retry queue is never retry-deleted.

        The ``.to_be_deleted`` entry whose assessment is ``verdict.active`` is
        spared: ``safe_delete_folder`` is never invoked, the folder survives, and
        the entry stays queued. Idempotent on replay.
        """
        sessions_file = tmp_path / "sessions.json"
        folder_name = "mcp_coder_937"
        folder = tmp_path / folder_name
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text(f"{folder_name}\n")

        session = _session(folder, issue_number=937)
        _patch_sessions_file(monkeypatch, sessions_file, [session])

        safe_delete_calls: list[Path] = []

        def mock_safe_delete(path: Path) -> DeletionResult:
            safe_delete_calls.append(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )

        assessments = {
            str(folder): _assessment(
                folder, active=True, action=SessionAction.KEEP_ACTIVE, reason="active"
            )
        }

        for _ in range(2):  # idempotent on replay
            cleanup_stale_sessions(
                workspace_base=str(tmp_path), assessments=assessments, dry_run=False
            )
            assert safe_delete_calls == []
            assert folder.exists()
            assert load_to_be_deleted(str(tmp_path)) == {folder_name}


def _kinds(outcomes: list[LaunchOutcome]) -> list[tuple[int | None, str, str]]:
    """Project outcomes to ``(issue, kind, reason)`` for comparison."""
    return [(o.issue, o.kind, o.reason) for o in outcomes]


class TestCleanupSession:
    """``cleanup_session``: one folder's decision, without the retry loop."""

    def test_delete_removes_folder_and_records_outcome(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """DELETE deletes the folder, removes the record and returns "deleted"."""
        folder = tmp_path / "clean_folder"
        folder.mkdir()
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder, issue_number=11),
            _assessment(folder, action=SessionAction.DELETE, reason="closed"),
            str(tmp_path),
            outcomes=outcomes,
        )

        assert kind == "deleted"
        assert not folder.exists()
        assert removed == [str(folder)]
        assert _kinds(outcomes) == [(11, "deleted", "closed")]
        assert f"Deleted: {folder}" in capsys.readouterr().out

    def test_delete_of_retried_folder_records_no_second_outcome(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A folder in ``retried`` already has its outcome; none is added."""
        folder = tmp_path / "retried_folder"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", lambda f: True
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder),
            _assessment(folder, action=SessionAction.DELETE),
            str(tmp_path),
            outcomes=outcomes,
            retried={str(folder)},
        )

        assert kind == "deleted"
        assert outcomes == []

    def test_failed_delete_queues_folder_and_returns_skipped(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A failed delete queues the folder, keeps the record, returns "skipped"."""
        folder = tmp_path / "locked_folder"
        folder.mkdir()
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            lambda path: DeletionResult(
                success=False, reason=DeletionFailureReason.PERMISSION_ERROR
            ),
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder, issue_number=12),
            _assessment(folder, action=SessionAction.DELETE),
            str(tmp_path),
            outcomes=outcomes,
        )

        assert kind == "skipped"
        assert folder.exists()
        assert removed == []
        assert load_to_be_deleted(str(tmp_path)) == {"locked_folder"}
        assert _kinds(outcomes) == [(12, "skipped", "delete failed (queued)")]
        assert f"Failed to delete: {folder}" in capsys.readouterr().out

    def test_remove_missing_unlinks_workspace_file_and_removes_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """REMOVE_MISSING unlinks the orphan launcher and returns "deleted"."""
        folder = tmp_path / "missing_folder"  # not created
        workspace_file = tmp_path / "missing_folder.code-workspace"
        workspace_file.write_text("{}")
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder, issue_number=13),
            _assessment(folder, action=SessionAction.REMOVE_MISSING),
            str(tmp_path),
            outcomes=outcomes,
        )

        assert kind == "deleted"
        assert not workspace_file.exists()
        assert removed == [str(folder)]
        assert _kinds(outcomes) == [(13, "removed_missing", "folder missing")]

    def test_skip_warns_and_records_outcome(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """SKIP logs and prints the reason, records "skipped", keeps the folder."""
        folder = tmp_path / "dirty_folder"
        folder.mkdir()
        outcomes: list[LaunchOutcome] = []

        with caplog.at_level(logging.DEBUG):
            kind = cleanup_session(
                _session(folder, issue_number=14),
                _assessment(folder, action=SessionAction.SKIP, reason="dirty"),
                str(tmp_path),
                outcomes=outcomes,
            )

        assert kind == "skipped"
        assert folder.exists()
        assert _kinds(outcomes) == [(14, "skipped", "dirty")]
        assert f"[WARN] Skipping (dirty): {folder}" in capsys.readouterr().out
        records = [r for r in caplog.records if "Skipping (dirty)" in r.getMessage()]
        assert [r.levelno for r in records] == [logging.WARNING]

    def test_skip_of_retried_folder_records_no_outcome(self, tmp_path: Path) -> None:
        """A SKIP for a folder in ``retried`` records nothing."""
        folder = tmp_path / "retried_skip"
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder),
            _assessment(folder, action=SessionAction.SKIP, reason="dirty"),
            str(tmp_path),
            outcomes=outcomes,
            retried={str(folder)},
        )

        assert kind == "skipped"
        assert outcomes == []

    def test_dry_run_delete_returns_none(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Dry-run DELETE only reports: ``None`` and a ``would_delete`` outcome."""
        folder = tmp_path / "stale_folder"
        folder.mkdir()
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder, issue_number=15),
            _assessment(folder, action=SessionAction.DELETE, reason="closed"),
            str(tmp_path),
            dry_run=True,
            outcomes=outcomes,
        )

        assert kind is None
        assert folder.exists()
        assert removed == []
        assert _kinds(outcomes) == [(15, "would_delete", "closed")]
        assert "Add --cleanup to delete (closed)" in capsys.readouterr().out

    def test_dry_run_remove_missing_returns_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Dry-run REMOVE_MISSING keeps the launcher and records nothing."""
        folder = tmp_path / "missing_folder"
        workspace_file = tmp_path / "missing_folder.code-workspace"
        workspace_file.write_text("{}")
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder),
            _assessment(folder, action=SessionAction.REMOVE_MISSING),
            str(tmp_path),
            dry_run=True,
            outcomes=outcomes,
        )

        assert kind is None
        assert workspace_file.exists()
        assert removed == []
        assert outcomes == []

    @pytest.mark.parametrize(
        "action",
        [SessionAction.RESTART, SessionAction.HOLD, SessionAction.KEEP_ACTIVE],
    )
    def test_other_actions_return_none_without_side_effects(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        action: SessionAction,
    ) -> None:
        """RESTART / HOLD / KEEP_ACTIVE are not cleanup's job: nothing happens."""
        folder = tmp_path / "other_folder"
        folder.mkdir()
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder),
            _assessment(folder, action=action),
            str(tmp_path),
            outcomes=outcomes,
        )

        assert kind is None
        assert folder.exists()
        assert removed == []
        assert outcomes == []
        assert capsys.readouterr().out == ""

    def test_leaves_other_queued_folders_alone(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Other ``.to_be_deleted`` entries are neither retried nor dropped."""
        folder = tmp_path / "own_folder"
        folder.mkdir()
        queued = tmp_path / "queued_folder"
        queued.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("queued_folder\ngone_folder\n")
        deleted_paths: list[Path] = []

        def mock_safe_delete(path: Path) -> DeletionResult:
            deleted_paths.append(Path(path))
            shutil.rmtree(path)
            return DeletionResult(success=True)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder",
            mock_safe_delete,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", lambda f: True
        )

        kind = cleanup_session(
            _session(folder),
            _assessment(folder, action=SessionAction.DELETE),
            str(tmp_path),
        )

        assert kind == "deleted"
        assert deleted_paths == [folder]
        assert queued.exists()
        assert load_to_be_deleted(str(tmp_path)) == {"queued_folder", "gone_folder"}
