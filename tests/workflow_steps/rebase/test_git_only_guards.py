"""Tests for the dirty-tree and missing-base guards of attempt_rebase_and_push."""

import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.rebase import (
    RebaseOutcome,
    attempt_rebase_and_push,
)

_MODULE = "mcp_coder.workflow_steps.rebase.git_only"
_FULL_SHA = "abc1234def5678abc1234def5678abc1234def56"


def _probe(status: str, files: list[str] | None = None) -> dict[str, object]:
    """Build a RebaseProbe-shaped dict for the mocked ``probe_rebase_conflicts``."""
    return {
        "success": status == "clean",
        "error": None if status in ("clean", "conflict") else status,
        "status": status,
        "files": files or [],
    }


@pytest.fixture(autouse=True)
def mock_check_base_on_origin() -> Iterator[MagicMock]:
    """Treat every base branch as present on origin unless a test overrides it."""
    with patch(
        f"{_MODULE}.check_base_branch_on_origin",
        return_value=None,
    ) as mock_check:
        yield mock_check


@pytest.fixture(autouse=True)
def mock_probe() -> Iterator[MagicMock]:
    """Keep the rebase conflict probe off real git."""
    with patch(
        f"{_MODULE}.probe_rebase_conflicts", return_value=_probe("error")
    ) as mock_probe_fn:
        yield mock_probe_fn


@pytest.fixture(autouse=True)
def mock_remote_sha() -> Iterator[MagicMock]:
    """Keep the origin/<base> sha lookup off real git; it finds nothing."""
    with patch(
        f"{_MODULE}.get_remote_branch_commit_sha", return_value=None
    ) as mock_sha:
        yield mock_sha


@pytest.fixture(autouse=True)
def mock_rebase_in_progress() -> Iterator[MagicMock]:
    """Report a rebase still in progress, so failed outcomes keep branch_unchanged False."""
    with patch(
        f"{_MODULE}.is_rebase_in_progress", return_value=True
    ) as mock_in_progress:
        yield mock_in_progress


@pytest.fixture(autouse=True)
def mock_branch_check() -> Iterator[None]:
    """Keep the branch-moved check off real git; it passes."""
    with (
        patch(f"{_MODULE}.get_latest_commit_sha", return_value=_FULL_SHA),
        patch(f"{_MODULE}.get_current_branch_name", return_value="feature"),
        patch(f"{_MODULE}.git_merge_base", return_value="true"),
    ):
        yield


class TestDirtyWorkingTreeGuard:
    """Tests for the dirty-working-tree guard in attempt_rebase_and_push."""

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only.get_full_status")
    def test_dirty_tree_skips_rebase(
        self,
        mock_status: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test a modified tracked file skips the rebase, logged at INFO."""
        mock_status.return_value = {
            "staged": [],
            "modified": ["src/foo.py"],
            "untracked": [],
        }

        with caplog.at_level(logging.INFO):
            result = attempt_rebase_and_push(tmp_path)

        assert result == RebaseOutcome("dirty_tree", files=("src/foo.py",))
        mock_get_target.assert_not_called()
        mock_rebase.assert_not_called()
        mock_push.assert_not_called()
        assert any(r.levelno == logging.INFO for r in caplog.records)
        assert not any(r.levelno >= logging.WARNING for r in caplog.records)

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only.get_full_status")
    def test_ignored_artifact_alone_still_skips_rebase(
        self,
        mock_status: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test a modified uv.lock alone also skips: git refuses it like any other."""
        mock_status.return_value = {
            "staged": [],
            "modified": ["uv.lock"],
            "untracked": [],
        }

        with caplog.at_level(logging.INFO):
            result = attempt_rebase_and_push(tmp_path)

        assert result.reason == "dirty_tree"
        assert result.files == ("uv.lock",)
        mock_rebase.assert_not_called()
        mock_push.assert_not_called()
        assert any(r.levelno == logging.INFO for r in caplog.records)
        assert not any(r.levelno >= logging.WARNING for r in caplog.records)

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only.get_full_status")
    def test_untracked_only_proceeds_to_rebase(
        self,
        mock_status: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test untracked files alone do not block: git rebase tolerates them."""
        mock_status.return_value = {
            "staged": [],
            "modified": [],
            "untracked": ["notes.txt"],
        }
        mock_get_target.return_value = "main"
        mock_rebase.return_value = True
        mock_push.return_value = True

        result = attempt_rebase_and_push(tmp_path)

        assert result.ok
        mock_rebase.assert_called_once_with(tmp_path, "main")

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only.get_full_status")
    def test_clean_tree_proceeds_to_rebase(
        self,
        mock_status: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test a clean tree reaches the rebase and succeeds."""
        mock_status.return_value = {"staged": [], "modified": [], "untracked": []}
        mock_get_target.return_value = "main"
        mock_rebase.return_value = True
        mock_push.return_value = True

        result = attempt_rebase_and_push(tmp_path)

        assert result.ok
        mock_rebase.assert_called_once_with(tmp_path, "main")


class TestMissingBaseGuard:
    """Tests for the missing-on-origin guard in attempt_rebase_and_push."""

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only.get_full_status")
    def test_missing_base_skips_rebase(
        self,
        mock_status: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        mock_check_base_on_origin: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test a base branch missing on origin skips the rebase, logged at INFO."""
        mock_status.return_value = {"staged": [], "modified": [], "untracked": []}
        mock_get_target.return_value = "epic/x"
        mock_check_base_on_origin.return_value = (
            "Base branch 'epic/x' does not exist on origin"
        )

        with caplog.at_level(logging.INFO):
            result = attempt_rebase_and_push(tmp_path)

        assert result == RebaseOutcome("base_missing", "epic/x")
        mock_check_base_on_origin.assert_called_once_with(tmp_path, "epic/x")
        mock_rebase.assert_not_called()
        mock_push.assert_not_called()
        assert any(
            r.levelno == logging.INFO and "epic/x" in r.getMessage()
            for r in caplog.records
        )
        assert not any(r.levelno >= logging.WARNING for r in caplog.records)
