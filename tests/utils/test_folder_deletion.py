"""Tests for folder deletion utilities.

This module contains mock-based tests for safe folder deletion functionality,
ensuring reliable CI execution without actual file locking dependencies.
"""

import os
import shutil
import stat
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.utils.folder_deletion import (
    DeletionFailureReason,
    _cleanup_staging,
    is_directory_empty,
    safe_delete_folder,
)


class TestSafeDeleteFolder:
    """Tests for safe_delete_folder function."""

    def test_nonexistent_folder_returns_true(self, tmp_path: Path) -> None:
        """Test that deleting a non-existent folder returns True (idempotent)."""
        nonexistent = tmp_path / "does_not_exist"

        result = safe_delete_folder(nonexistent)

        assert result.success is True
        assert not nonexistent.exists()

    def test_empty_folder_deleted(self, tmp_path: Path) -> None:
        """Test that an empty folder is deleted successfully."""
        folder = tmp_path / "empty_folder"
        folder.mkdir()

        result = safe_delete_folder(folder)

        assert result.success is True
        assert not folder.exists()

    def test_folder_with_files_deleted(self, tmp_path: Path) -> None:
        """Test that a folder with files is deleted successfully."""
        folder = tmp_path / "folder_with_files"
        folder.mkdir()
        (folder / "file1.txt").write_text("content1")
        (folder / "file2.txt").write_text("content2")
        subfolder = folder / "subfolder"
        subfolder.mkdir()
        (subfolder / "nested.txt").write_text("nested content")

        result = safe_delete_folder(folder)

        assert result.success is True
        assert not folder.exists()

    def test_readonly_files_handled(self, tmp_path: Path) -> None:
        """Test that read-only files are handled correctly."""
        folder = tmp_path / "readonly_folder"
        folder.mkdir()
        readonly_file = folder / "readonly.txt"
        readonly_file.write_text("readonly content")

        # Make file read-only
        os.chmod(readonly_file, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

        try:
            result = safe_delete_folder(folder)

            assert result.success is True
            assert not folder.exists()
        finally:
            # Cleanup in case test fails
            if readonly_file.exists():
                os.chmod(readonly_file, stat.S_IWUSR)

    def test_locked_file_moved_to_staging(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that locked files are moved to staging directory."""
        folder = tmp_path / "locked_folder"
        folder.mkdir()
        locked_file = folder / "locked.txt"
        locked_file.write_text("locked content")

        staging_dir = tmp_path / "staging"
        call_count = 0

        # Mock rmtree to fail on first call with PermissionError, succeed on second
        original_rmtree = shutil.rmtree

        def mock_rmtree(path: Any, **kwargs: Any) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                error = PermissionError("Access denied")
                error.filename = str(locked_file)
                raise error
            # On retry, the file should be gone (moved), so simulate empty folder
            if Path(path).exists():
                original_rmtree(path, **kwargs)

        monkeypatch.setattr(shutil, "rmtree", mock_rmtree)

        # Mock move to succeed and actually remove the file
        def mock_move(src: str, dst: str) -> str:
            # Actually delete the source to simulate move
            src_path = Path(src)
            if src_path.is_file():
                src_path.unlink()
            elif src_path.is_dir():
                original_rmtree(src_path)
            return dst

        monkeypatch.setattr(shutil, "move", mock_move)

        result = safe_delete_folder(folder, staging_dir=staging_dir)

        assert result.success is True

    def test_cleanup_staging_false_skips_cleanup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that cleanup_staging=False skips staging cleanup."""
        folder = tmp_path / "test_folder"
        folder.mkdir()

        cleanup_called = False

        original_cleanup = _cleanup_staging

        def mock_cleanup(staging_dir: Path | None) -> tuple[int, int]:
            nonlocal cleanup_called
            cleanup_called = True
            return original_cleanup(staging_dir)

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._cleanup_staging", mock_cleanup
        )

        result = safe_delete_folder(folder, cleanup_staging=False)

        assert result.success is True
        assert cleanup_called is False

    def test_cleanup_staging_true_runs_cleanup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that cleanup_staging=True runs staging cleanup."""
        folder = tmp_path / "test_folder"
        folder.mkdir()

        cleanup_called = False

        original_cleanup = _cleanup_staging

        def mock_cleanup(staging_dir: Path | None) -> tuple[int, int]:
            nonlocal cleanup_called
            cleanup_called = True
            return original_cleanup(staging_dir)

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._cleanup_staging", mock_cleanup
        )

        result = safe_delete_folder(folder, cleanup_staging=True)

        assert result.success is True
        assert cleanup_called is True

    def test_max_retries_exceeded_returns_false(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that exceeding MAX_RETRIES returns False."""
        folder = tmp_path / "persistent_folder"
        folder.mkdir()
        (folder / "file.txt").write_text("content")

        # Mock rmtree to always raise PermissionError
        def mock_rmtree(path: Any, **kwargs: Any) -> None:
            error = PermissionError("Access denied")
            error.filename = str(folder / "file.txt")
            raise error

        monkeypatch.setattr(shutil, "rmtree", mock_rmtree)

        # Mock move to always fail
        def mock_move(src: str, dst: str) -> str:
            raise PermissionError("Cannot move")

        monkeypatch.setattr(shutil, "move", mock_move)

        result = safe_delete_folder(folder, cleanup_staging=False)

        assert result.success is False
        assert result.reason == DeletionFailureReason.MAX_RETRIES
        assert folder.exists()

    def test_empty_locked_directory_handled(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that empty locked directories are handled correctly."""
        folder = tmp_path / "empty_locked"
        folder.mkdir()

        staging_dir = tmp_path / "staging"
        rmdir_attempts = 0

        def mock_rmdir(self: Path) -> None:
            nonlocal rmdir_attempts
            rmdir_attempts += 1
            raise PermissionError("Directory locked")

        monkeypatch.setattr(Path, "rmdir", mock_rmdir)

        # Mock move - just mark folder as moved
        def mock_move_simple(src: str, dst: str) -> str:
            # Mark folder as non-existent after move
            return dst

        monkeypatch.setattr(shutil, "move", mock_move_simple)

        # Mock exists to return False after move attempt
        exists_call_count = 0
        original_exists = Path.exists

        def mock_exists(self: Path) -> bool:
            nonlocal exists_call_count
            if self == folder:
                exists_call_count += 1
                # After move attempt (2nd call to exists), pretend it's gone
                if exists_call_count > 2:
                    return False
            return original_exists(self)

        monkeypatch.setattr(Path, "exists", mock_exists)

        result = safe_delete_folder(folder, staging_dir=staging_dir)

        assert result.success is True
        assert rmdir_attempts > 0  # Confirm rmdir was attempted

    def test_directory_becomes_empty_during_deletion(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test handling when directory becomes empty during deletion."""
        folder = tmp_path / "becomes_empty"
        folder.mkdir()
        (folder / "file.txt").write_text("content")

        call_count = 0
        original_rmtree = shutil.rmtree

        def mock_rmtree(path: Any, **kwargs: Any) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # First call: raise error pointing to the folder itself
                # (simulates folder becoming empty during deletion)
                error = PermissionError("Access denied")
                error.filename = str(folder)
                raise error
            # Second call: succeed
            original_rmtree(path, **kwargs)

        monkeypatch.setattr(shutil, "rmtree", mock_rmtree)

        # Make is_directory_empty return True after first rmtree attempt
        empty_check_count = 0
        original_is_empty = is_directory_empty

        def mock_is_empty(path: Path) -> bool:
            nonlocal empty_check_count
            empty_check_count += 1
            if path == folder and empty_check_count > 1:
                return True
            return original_is_empty(path)

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion.is_directory_empty", mock_is_empty
        )

        # Make _try_delete_empty_directory succeed
        def mock_try_delete_empty(path: Path, staging_dir: Path | None) -> bool:
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
            return True

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._try_delete_empty_directory",
            mock_try_delete_empty,
        )

        result = safe_delete_folder(folder, cleanup_staging=False)

        assert result.success is True

    def test_string_path_accepted(self, tmp_path: Path) -> None:
        """Test that string paths are accepted and converted."""
        folder = tmp_path / "string_path_folder"
        folder.mkdir()
        (folder / "file.txt").write_text("content")

        result = safe_delete_folder(str(folder))

        assert result.success is True
        assert not folder.exists()

    def test_custom_staging_dir(self, tmp_path: Path) -> None:
        """Test that custom staging directory is used."""
        folder = tmp_path / "folder"
        folder.mkdir()

        custom_staging = tmp_path / "custom_staging"

        result = safe_delete_folder(folder, staging_dir=custom_staging)

        assert result.success is True
        # Staging dir created only if needed (not for successful direct delete)

    def test_string_staging_dir_accepted(self, tmp_path: Path) -> None:
        """Test that string staging_dir is accepted and converted."""
        folder = tmp_path / "folder"
        folder.mkdir()

        custom_staging = tmp_path / "custom_staging"

        result = safe_delete_folder(folder, staging_dir=str(custom_staging))

        assert result.success is True
