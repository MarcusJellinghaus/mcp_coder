"""Test ``cleanup_session``: one folder's decision, without the retry loop."""

import logging
import shutil
from pathlib import Path

import pytest

from mcp_coder.utils.folder_deletion import DeletionFailureReason, DeletionResult
from mcp_coder.workflows.vscodeclaude.cleanup import cleanup_session
from mcp_coder.workflows.vscodeclaude.helpers import (
    TO_BE_DELETED_FILENAME,
    load_to_be_deleted,
)
from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome, SessionAction
from tests.workflows.vscodeclaude.test_cleanup import _assessment, _session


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

    def test_dry_run_remove_missing_removes_session(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A dry run does not hold back REMOVE_MISSING: launcher and record go."""
        folder = tmp_path / "missing_folder"
        workspace_file = tmp_path / "missing_folder.code-workspace"
        workspace_file.write_text("{}")
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )
        outcomes: list[LaunchOutcome] = []

        kind = cleanup_session(
            _session(folder, issue_number=16),
            _assessment(folder, action=SessionAction.REMOVE_MISSING),
            str(tmp_path),
            dry_run=True,
            outcomes=outcomes,
        )

        assert kind == "deleted"
        assert not workspace_file.exists()
        assert removed == [str(folder)]
        assert _kinds(outcomes) == [(16, "removed_missing", "folder missing")]
        assert f"Removed session (folder missing): {folder}" in capsys.readouterr().out

    @pytest.mark.parametrize("dry_run", [True, False])
    def test_remove_missing_locked_workspace_file_still_removes_record(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
        dry_run: bool,
    ) -> None:
        """A locked launcher is logged as a warning; the record still goes."""
        folder = tmp_path / "missing_locked"
        workspace_file = tmp_path / "missing_locked.code-workspace"
        workspace_file.write_text("{}")
        original_unlink = Path.unlink

        def mock_unlink(self_path: Path, missing_ok: bool = False) -> None:
            if self_path == workspace_file:
                raise PermissionError("locked")
            original_unlink(self_path, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", mock_unlink)
        removed: list[str] = []
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.cleanup.remove_session", removed.append
        )

        with caplog.at_level(logging.WARNING):
            kind = cleanup_session(
                _session(folder),
                _assessment(folder, action=SessionAction.REMOVE_MISSING),
                str(tmp_path),
                dry_run=dry_run,
            )

        assert kind == "deleted"
        assert workspace_file.exists()
        assert removed == [str(folder)]
        assert "Failed to delete workspace file" in caplog.text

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
