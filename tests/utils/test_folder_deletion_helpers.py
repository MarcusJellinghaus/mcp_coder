"""Tests for the internal helper functions of folder deletion."""

import os
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from mcp_coder.utils.folder_deletion import (
    _get_default_staging_dir,
    _rmtree_remove_readonly,
    _try_delete_empty_directory,
    is_directory_empty,
)


class TestHelperFunctions:
    """Tests for helper functions."""

    def test_get_default_staging_dir(self) -> None:
        """Test _get_default_staging_dir returns expected path."""
        result = _get_default_staging_dir()

        assert result.name == "safe_delete_staging"
        assert result.parent == Path(tempfile.gettempdir())

    def test_is_directory_empty_true(self, tmp_path: Path) -> None:
        """Test is_directory_empty returns True for empty directory."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        result = is_directory_empty(empty_dir)

        assert result is True

    def test_is_directory_empty_false(self, tmp_path: Path) -> None:
        """Test is_directory_empty returns False for non-empty directory."""
        non_empty_dir = tmp_path / "non_empty"
        non_empty_dir.mkdir()
        (non_empty_dir / "file.txt").write_text("content")

        result = is_directory_empty(non_empty_dir)

        assert result is False

    def test_is_directory_empty_permission_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test is_directory_empty returns False on permission error."""
        dir_path = tmp_path / "locked"
        dir_path.mkdir()

        def mock_iterdir(self: Path) -> Any:
            raise PermissionError("Access denied")

        monkeypatch.setattr(Path, "iterdir", mock_iterdir)

        result = is_directory_empty(dir_path)

        assert result is False

    def test_rmtree_remove_readonly(self, tmp_path: Path) -> None:
        """Test _rmtree_remove_readonly removes readonly flag and calls func."""
        readonly_file = tmp_path / "readonly.txt"
        readonly_file.write_text("content")
        os.chmod(readonly_file, stat.S_IRUSR)

        mock_func = Mock()

        _rmtree_remove_readonly(mock_func, str(readonly_file), None)

        mock_func.assert_called_once_with(str(readonly_file))
        # File should now be writable
        assert os.access(readonly_file, os.W_OK)

    def test_try_delete_empty_directory_success(self, tmp_path: Path) -> None:
        """Test _try_delete_empty_directory succeeds for unlocked directory."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        result = _try_delete_empty_directory(empty_dir, None)

        assert result is True
        assert not empty_dir.exists()

    def test_try_delete_empty_directory_locked_moves_to_staging(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test _try_delete_empty_directory moves locked directory to staging."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        staging_dir = tmp_path / "staging"

        # Mock rmdir to fail
        def mock_rmdir(self: Path) -> None:
            raise PermissionError("Directory locked")

        monkeypatch.setattr(Path, "rmdir", mock_rmdir)
        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion.time.sleep", lambda _: None
        )

        result = _try_delete_empty_directory(empty_dir, staging_dir)

        assert result is True
        assert not empty_dir.exists()
        assert staging_dir.exists()

    def test_try_delete_empty_directory_all_fail(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test _try_delete_empty_directory returns False when all methods fail."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        staging_dir = tmp_path / "staging"

        # Mock rmdir to fail
        def mock_rmdir(self: Path) -> None:
            raise PermissionError("Directory locked")

        monkeypatch.setattr(Path, "rmdir", mock_rmdir)
        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion.time.sleep", lambda _: None
        )

        # Mock move to fail
        def mock_move(src: str, dst: str) -> str:
            raise PermissionError("Cannot move")

        monkeypatch.setattr(shutil, "move", mock_move)

        result = _try_delete_empty_directory(empty_dir, staging_dir)

        assert result is False
        assert empty_dir.exists()

    def test_try_delete_empty_directory_retries_rmdir_before_staging(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test rmdir is retried 3 times before _move_to_staging is attempted."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        staging_dir = tmp_path / "staging"

        rmdir_call_count = 0

        def mock_rmdir(self: Path) -> None:
            nonlocal rmdir_call_count
            rmdir_call_count += 1
            raise PermissionError("Directory locked")

        monkeypatch.setattr(Path, "rmdir", mock_rmdir)
        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion.time.sleep", lambda _: None
        )

        move_to_staging_called = False

        def mock_move_to_staging(path: Path, _staging: Path | None) -> bool:
            nonlocal move_to_staging_called
            move_to_staging_called = True
            return True

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._move_to_staging", mock_move_to_staging
        )

        result = _try_delete_empty_directory(empty_dir, staging_dir)

        assert rmdir_call_count == 3
        assert result is True

    def test_try_delete_empty_directory_succeeds_on_second_attempt(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test early exit when rmdir succeeds on the second attempt."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        staging_dir = tmp_path / "staging"

        rmdir_call_count = 0
        original_rmdir = Path.rmdir

        def mock_rmdir(self: Path) -> None:
            nonlocal rmdir_call_count
            rmdir_call_count += 1
            if rmdir_call_count == 1:
                raise PermissionError("Directory locked")
            original_rmdir(self)

        monkeypatch.setattr(Path, "rmdir", mock_rmdir)
        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion.time.sleep", lambda _: None
        )

        move_to_staging_called = False

        def mock_move_to_staging(path: Path, _staging: Path | None) -> bool:
            nonlocal move_to_staging_called
            move_to_staging_called = True
            return True

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._move_to_staging", mock_move_to_staging
        )

        result = _try_delete_empty_directory(empty_dir, staging_dir)

        assert result is True
        assert move_to_staging_called is False

    def test_try_delete_empty_directory_sleep_called_between_retries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test time.sleep(1) is called between retry attempts."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        staging_dir = tmp_path / "staging"

        def mock_rmdir(self: Path) -> None:
            raise PermissionError("Directory locked")

        monkeypatch.setattr(Path, "rmdir", mock_rmdir)

        sleep_calls: list[int | float] = []

        def mock_sleep(seconds: int | float) -> None:
            sleep_calls.append(seconds)

        monkeypatch.setattr("mcp_coder.utils.folder_deletion.time.sleep", mock_sleep)

        monkeypatch.setattr(
            "mcp_coder.utils.folder_deletion._move_to_staging",
            lambda path, _staging: True,
        )

        _try_delete_empty_directory(empty_dir, staging_dir)

        assert len(sleep_calls) == 2
        assert all(s == 1 for s in sleep_calls)
