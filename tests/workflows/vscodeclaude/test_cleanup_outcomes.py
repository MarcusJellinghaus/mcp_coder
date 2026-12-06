"""Outcome emitters of ``cleanup_stale_sessions`` and the queued-delete retry."""

import json
import shutil
from pathlib import Path

import pytest

from mcp_coder.utils.folder_deletion import DeletionResult
from mcp_coder.workflows.vscodeclaude.cleanup import cleanup_stale_sessions
from mcp_coder.workflows.vscodeclaude.helpers import (
    TO_BE_DELETED_FILENAME,
    load_to_be_deleted,
)
from mcp_coder.workflows.vscodeclaude.session_restart import restart_closed_sessions
from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome, SessionAction
from tests.workflows.vscodeclaude.conftest import make_assessment
from tests.workflows.vscodeclaude.test_cleanup import (
    _assessment,
    _patch_sessions_file,
    _session,
)

_SAFE_DELETE = "mcp_coder.workflows.vscodeclaude.cleanup.safe_delete_folder"


def _rmtree_delete(path: Path) -> DeletionResult:
    shutil.rmtree(path)
    return DeletionResult(success=True)


def _kinds(outcomes: list[LaunchOutcome]) -> list[tuple[str, int | None, str, str]]:
    return [(o.repo, o.issue, o.kind, o.reason) for o in outcomes]


def _stored_folders(sessions_file: Path) -> list[str]:
    data = json.loads(sessions_file.read_text())
    return [s["folder"] for s in data["sessions"]]


class TestCleanupEmitters:
    """One outcome per cleanup action; the return value is unchanged."""

    def test_delete_records_deleted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "s1"
        folder.mkdir()
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=1)]
        )
        monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path),
            {str(folder): _assessment(folder, reason="issue closed")},
            dry_run=False,
            outcomes=outcomes,
        )

        assert result == {"deleted": [str(folder)], "skipped": []}
        assert _kinds(outcomes) == [("owner/repo", 1, "deleted", "issue closed")]

    def test_failed_delete_records_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "s1"
        folder.mkdir()
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=1)]
        )
        monkeypatch.setattr(_SAFE_DELETE, lambda path: DeletionResult(success=False))
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path),
            {str(folder): _assessment(folder)},
            dry_run=False,
            outcomes=outcomes,
        )

        assert result == {"deleted": [], "skipped": [str(folder)]}
        assert _kinds(outcomes) == [
            ("owner/repo", 1, "skipped", "delete failed (queued)")
        ]

    def test_remove_missing_records_removed_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "gone"
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=3)]
        )
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path),
            {str(folder): _assessment(folder, action=SessionAction.REMOVE_MISSING)},
            dry_run=False,
            outcomes=outcomes,
        )

        assert result == {"deleted": [str(folder)], "skipped": []}
        assert _kinds(outcomes) == [
            ("owner/repo", 3, "removed_missing", "folder missing")
        ]

    @pytest.mark.parametrize("dry_run", [True, False])
    def test_skip_records_skipped_with_reason(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dry_run: bool
    ) -> None:
        folder = tmp_path / "dirty"
        folder.mkdir()
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=4)]
        )
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path),
            {
                str(folder): _assessment(
                    folder, action=SessionAction.SKIP, reason="dirty"
                )
            },
            dry_run=dry_run,
            outcomes=outcomes,
        )

        assert result == {"deleted": [], "skipped": [str(folder)]}
        assert _kinds(outcomes) == [("owner/repo", 4, "skipped", "dirty")]

    def test_dry_run_delete_records_would_delete(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "s1"
        folder.mkdir()
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=1)]
        )
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path),
            {str(folder): _assessment(folder, reason="issue closed")},
            dry_run=True,
            outcomes=outcomes,
        )

        assert result == {"deleted": [], "skipped": []}
        assert folder.exists()
        assert _kinds(outcomes) == [("owner/repo", 1, "would_delete", "issue closed")]

    def test_dry_run_remove_missing_records_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "gone"
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=3)]
        )
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path),
            {str(folder): _assessment(folder, action=SessionAction.REMOVE_MISSING)},
            dry_run=True,
            outcomes=outcomes,
        )

        assert result == {"deleted": [], "skipped": []}
        assert not outcomes


class TestRetryDedupe:
    """A retried queued folder records exactly one ``deleted`` outcome."""

    def test_retried_queued_folder_with_session_records_one_deleted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "queued"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("queued\n")
        sessions_file = tmp_path / "sessions.json"
        _patch_sessions_file(
            monkeypatch, sessions_file, [_session(folder, issue_number=7)]
        )
        monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
        outcomes: list[LaunchOutcome] = []

        # The DELETE assessment also reaches the stale pass after the retry.
        result = cleanup_stale_sessions(
            str(tmp_path),
            {str(folder): _assessment(folder, reason="issue closed")},
            dry_run=False,
            outcomes=outcomes,
        )

        assert not folder.exists()
        assert load_to_be_deleted(str(tmp_path)) == set()
        assert _stored_folders(sessions_file) == []
        assert result == {"deleted": [str(folder)], "skipped": []}
        assert _kinds(outcomes) == [
            ("owner/repo", 7, "deleted", "queued delete retried")
        ]

    def test_retried_queued_folder_with_skip_decision_records_one_deleted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "queued"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("queued\n")
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=7)]
        )
        monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
        outcomes: list[LaunchOutcome] = []

        # The retry deletes the folder; the SKIP assessment still reaches the
        # stale pass, which must not record a second outcome for it.
        cleanup_stale_sessions(
            str(tmp_path),
            {
                str(folder): _assessment(
                    folder, action=SessionAction.SKIP, reason="dirty"
                )
            },
            dry_run=False,
            outcomes=outcomes,
        )

        assert not folder.exists()
        assert _kinds(outcomes) == [
            ("owner/repo", 7, "deleted", "queued delete retried")
        ]

    @pytest.mark.parametrize("action", [SessionAction.HOLD, SessionAction.RESTART])
    def test_retried_folder_reported_to_deleted_by_retry(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: SessionAction
    ) -> None:
        folder = tmp_path / "queued"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("queued\n")
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=7)]
        )
        monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
        outcomes: list[LaunchOutcome] = []
        deleted_by_retry: set[str] = set()

        cleanup_stale_sessions(
            str(tmp_path),
            {str(folder): _assessment(folder, action=action)},
            dry_run=False,
            outcomes=outcomes,
            deleted_by_retry=deleted_by_retry,
        )

        assert not folder.exists()
        assert deleted_by_retry == {str(folder)}
        assert _kinds(outcomes) == [
            ("owner/repo", 7, "deleted", "queued delete retried")
        ]

    def test_retried_queued_folder_without_assessment_records_one_deleted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "queued"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("queued\n")
        _patch_sessions_file(
            monkeypatch, tmp_path / "sessions.json", [_session(folder, issue_number=7)]
        )
        monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path), {}, dry_run=False, outcomes=outcomes
        )

        assert result == {"deleted": [], "skipped": []}
        assert _kinds(outcomes) == [
            ("owner/repo", 7, "deleted", "queued delete retried")
        ]

    def test_retried_queued_folder_without_session_records_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "orphan"
        folder.mkdir()
        (tmp_path / TO_BE_DELETED_FILENAME).write_text("orphan\n")
        _patch_sessions_file(monkeypatch, tmp_path / "sessions.json", [])
        monkeypatch.setattr(_SAFE_DELETE, _rmtree_delete)
        outcomes: list[LaunchOutcome] = []

        result = cleanup_stale_sessions(
            str(tmp_path), {}, dry_run=False, outcomes=outcomes
        )

        assert not folder.exists()
        assert result == {"deleted": [], "skipped": []}
        assert not outcomes


class TestRemoveMissingOnceAcrossCleanupAndRestart:
    """REMOVE_MISSING records one outcome per session across cleanup + restart."""

    @pytest.mark.parametrize("dry_run", [False, True], ids=["cleanup", "no_cleanup"])
    def test_one_removed_missing_outcome(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dry_run: bool
    ) -> None:
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos",
            lambda: {"owner/repo"},
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart.get_ignore_labels", set
        )
        folder = tmp_path / "gone"
        sessions_file = tmp_path / "sessions.json"
        _patch_sessions_file(
            monkeypatch, sessions_file, [_session(folder, issue_number=9)]
        )
        assessments = {
            str(folder): make_assessment(
                str(folder), action=SessionAction.REMOVE_MISSING
            )
        }
        outcomes: list[LaunchOutcome] = []

        cleanup_stale_sessions(
            str(tmp_path), assessments, dry_run=dry_run, outcomes=outcomes
        )
        restart_closed_sessions(
            assessments, cached_issues_by_repo={}, outcomes=outcomes
        )

        assert _kinds(outcomes) == [
            ("owner/repo", 9, "removed_missing", "folder missing")
        ]
        assert _stored_folders(sessions_file) == []
