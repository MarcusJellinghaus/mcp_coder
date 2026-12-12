"""Tests for the staging helpers of folder deletion (_move_to_staging, _cleanup_staging)."""

import shutil
from pathlib import Path

import pytest

from mcp_coder.utils.folder_deletion import (
    _cleanup_staging,
    _move_to_staging,
)


class TestMoveToStaging:
    """Tests for _move_to_staging function."""

    def test_moves_file_with_uuid_suffix(self, tmp_path: Path) -> None:
        """Test that files are moved with UUID suffix."""
        source_file = tmp_path / "test_file.txt"
        source_file.write_text("content")
        staging_dir = tmp_path / "staging"

        result = _move_to_staging(source_file, staging_dir)

        assert result is True
        assert not source_file.exists()
        assert staging_dir.exists()

        # Check that file was moved with UUID suffix
        moved_files = list(staging_dir.iterdir())
        assert len(moved_files) == 1
        assert moved_files[0].name.startswith("test_file_")
        assert moved_files[0].suffix == ".txt"
        assert len(moved_files[0].stem) == len("test_file_") + 8  # 8-char UUID

    def test_moves_directory_with_uuid_suffix(self, tmp_path: Path) -> None:
        """Test that directories are moved with UUID suffix."""
        source_dir = tmp_path / "test_dir"
        source_dir.mkdir()
        (source_dir / "file.txt").write_text("content")
        staging_dir = tmp_path / "staging"

        result = _move_to_staging(source_dir, staging_dir)

        assert result is True
        assert not source_dir.exists()
        assert staging_dir.exists()

        # Check that directory was moved with UUID suffix
        moved_items = list(staging_dir.iterdir())
        assert len(moved_items) == 1
        assert moved_items[0].name.startswith("test_dir_")
        assert moved_items[0].is_dir()

    def test_handles_move_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that move failures are handled gracefully."""
        source_file = tmp_path / "test_file.txt"
        source_file.write_text("content")
        staging_dir = tmp_path / "staging"

        def mock_move(src: str, dst: str) -> str:
            raise PermissionError("Cannot move")

        monkeypatch.setattr(shutil, "move", mock_move)

        result = _move_to_staging(source_file, staging_dir)

        assert result is False
        assert source_file.exists()  # File should still exist

    def test_uses_default_staging_when_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that default staging directory is used when None."""
        source_file = tmp_path / "test_file.txt"
        source_file.write_text("content")

        # Mock the default staging dir to use tmp_path
        default_staging = tmp_path / "default_staging"
        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._get_default_staging_dir",
            lambda: default_staging,
        )

        result = _move_to_staging(source_file, None)

        assert result is True
        assert not source_file.exists()
        assert default_staging.exists()


class TestCleanupStaging:
    """Tests for _cleanup_staging function."""

    def test_deletes_unlocked_files(self, tmp_path: Path) -> None:
        """Test that unlocked files in staging are deleted."""
        staging_dir = tmp_path / "staging"
        staging_dir.mkdir()
        (staging_dir / "file1.txt").write_text("content1")
        (staging_dir / "file2.txt").write_text("content2")

        deleted, remaining = _cleanup_staging(staging_dir)

        assert deleted == 2
        assert remaining == 0
        assert not staging_dir.exists()  # Should be removed when empty

    def test_counts_remaining_locked_files(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that remaining locked files are counted."""
        staging_dir = tmp_path / "staging"
        staging_dir.mkdir()
        (staging_dir / "unlocked.txt").write_text("content1")
        locked_file = staging_dir / "locked.txt"
        locked_file.write_text("content2")

        # Mock unlink to fail for locked file
        original_unlink = Path.unlink

        def mock_unlink(self: Path, missing_ok: bool = False) -> None:
            if self.name == "locked.txt":
                raise PermissionError("File locked")
            original_unlink(self, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", mock_unlink)

        deleted, remaining = _cleanup_staging(staging_dir)

        assert deleted == 1
        assert remaining == 1
        assert locked_file.exists()

    def test_removes_empty_staging_dir(self, tmp_path: Path) -> None:
        """Test that empty staging directory is removed."""
        staging_dir = tmp_path / "staging"
        staging_dir.mkdir()
        (staging_dir / "file.txt").write_text("content")

        deleted, remaining = _cleanup_staging(staging_dir)

        assert deleted == 1
        assert remaining == 0
        assert not staging_dir.exists()

    def test_nonexistent_staging_dir(self, tmp_path: Path) -> None:
        """Test handling of non-existent staging directory."""
        staging_dir = tmp_path / "nonexistent"

        deleted, remaining = _cleanup_staging(staging_dir)

        assert deleted == 0
        assert remaining == 0

    def test_deletes_directories_in_staging(self, tmp_path: Path) -> None:
        """Test that directories in staging are deleted."""
        staging_dir = tmp_path / "staging"
        staging_dir.mkdir()
        subdir = staging_dir / "subdir"
        subdir.mkdir()
        (subdir / "file.txt").write_text("content")

        deleted, remaining = _cleanup_staging(staging_dir)

        assert deleted == 1
        assert remaining == 0
        assert not staging_dir.exists()

    def test_uses_default_staging_when_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that default staging directory is used when None."""
        default_staging = tmp_path / "default_staging"
        default_staging.mkdir()
        (default_staging / "file.txt").write_text("content")

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._get_default_staging_dir",
            lambda: default_staging,
        )

        deleted, remaining = _cleanup_staging(None)

        assert deleted == 1
        assert remaining == 0
