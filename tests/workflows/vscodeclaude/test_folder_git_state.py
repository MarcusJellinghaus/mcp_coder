"""Tests for get_folder_git_state: uncommitted, unpushed and stashed work."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflows.vscodeclaude.status import (
    get_folder_git_state,
    get_folder_git_status,
)

_MODULE = "mcp_coder.workflows.vscodeclaude.status"

_HEAD = "# branch.oid abc123\n# branch.head feature"
_UPSTREAM = "# branch.upstream origin/feature"


def _wt(clean: bool = True, success: bool = True) -> dict[str, Any]:
    """Build a fake get_working_tree_status result."""
    return {
        "success": success,
        "error": None if success else "git status failed (exit 128)",
        "returncode": 0 if success else 128,
        "stderr": "",
        "clean": clean,
        "staged": [],
        "modified": [] if clean else ["file.py"],
        "untracked": [],
    }


class _Git:
    """Patched git calls of the status module."""

    def __init__(self) -> None:
        self.wt = MagicMock(return_value=_wt())
        self.status = MagicMock(return_value=f"{_HEAD}\n{_UPSTREAM}\n# branch.ab +0 -0")
        self.branch = MagicMock(return_value="  origin/feature")


@pytest.fixture(name="git")
def fixture_git() -> Iterator[_Git]:
    fake = _Git()
    with (
        patch(f"{_MODULE}.is_git_repository", return_value=True),
        patch(f"{_MODULE}.get_working_tree_status", fake.wt),
        patch(f"{_MODULE}.git_status", fake.status),
        patch(f"{_MODULE}.git_branch", fake.branch),
    ):
        yield fake


def test_clean_with_upstream_in_sync(git: _Git, tmp_path: Path) -> None:
    assert get_folder_git_state(tmp_path) == ("Clean", None)
    git.status.assert_called_once_with(
        tmp_path, ["--porcelain=v2", "--branch", "--show-stash"]
    )
    git.branch.assert_not_called()


def test_ahead_of_upstream_is_unpushed(git: _Git, tmp_path: Path) -> None:
    git.status.return_value = f"{_HEAD}\n{_UPSTREAM}\n# branch.ab +2 -0"
    assert get_folder_git_state(tmp_path) == ("Dirty", "unpushed")


def test_no_upstream_and_on_no_remote_branch_is_unpushed(
    git: _Git, tmp_path: Path
) -> None:
    git.status.return_value = _HEAD
    git.branch.return_value = "No branches found."
    assert get_folder_git_state(tmp_path) == ("Dirty", "unpushed")
    git.branch.assert_called_once_with(tmp_path, ["-r", "--contains", "HEAD"])


def test_no_upstream_but_on_a_remote_branch_is_clean(git: _Git, tmp_path: Path) -> None:
    git.status.return_value = _HEAD
    git.branch.return_value = "  origin/main"
    assert get_folder_git_state(tmp_path) == ("Clean", None)


def test_gone_upstream_counts_as_pushed(git: _Git, tmp_path: Path) -> None:
    git.status.return_value = f"{_HEAD}\n{_UPSTREAM}"
    assert get_folder_git_state(tmp_path) == ("Clean", None)
    git.branch.assert_not_called()


def test_stash_is_dirty(git: _Git, tmp_path: Path) -> None:
    git.status.return_value = f"{_HEAD}\n{_UPSTREAM}\n# branch.ab +0 -0\n# stash 1"
    assert get_folder_git_state(tmp_path) == ("Dirty", "stash")


def test_uncommitted_skips_the_branch_check(git: _Git, tmp_path: Path) -> None:
    git.wt.return_value = _wt(clean=False)
    assert get_folder_git_state(tmp_path) == ("Dirty", "uncommitted")
    git.status.assert_not_called()


def test_git_status_failure_is_error(git: _Git, tmp_path: Path) -> None:
    git.status.side_effect = RuntimeError("git exploded")
    assert get_folder_git_state(tmp_path) == ("Error", None)


def test_working_tree_failure_is_error(git: _Git, tmp_path: Path) -> None:
    git.wt.return_value = _wt(success=False, clean=False)
    assert get_folder_git_state(tmp_path) == ("Error", None)
    git.status.assert_not_called()


def test_missing_folder(tmp_path: Path) -> None:
    assert get_folder_git_state(tmp_path / "gone") == ("Missing", None)


def test_not_a_repo(tmp_path: Path) -> None:
    with patch(f"{_MODULE}.is_git_repository", return_value=False):
        assert get_folder_git_state(tmp_path) == ("No Git", None)


def test_get_folder_git_status_returns_the_status(git: _Git, tmp_path: Path) -> None:
    git.status.return_value = f"{_HEAD}\n{_UPSTREAM}\n# branch.ab +1 -0"
    assert get_folder_git_status(tmp_path) == "Dirty"
