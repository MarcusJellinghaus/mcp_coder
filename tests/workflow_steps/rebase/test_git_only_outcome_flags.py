"""Tests for the branch_unchanged flag and the start line of attempt_rebase_and_push."""

import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import RebaseOutcome, attempt_rebase_and_push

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


@patch(f"{_MODULE}.push_changes")
@patch(f"{_MODULE}.rebase_onto_branch")
@patch(f"{_MODULE}.detect_base_branch")
@patch(f"{_MODULE}.get_full_status")
class TestBranchUnchanged:
    """Tests for RebaseOutcome.branch_unchanged after a failed git-only rebase."""

    _CLEAN: dict[str, list[str]] = {"staged": [], "modified": [], "untracked": []}

    def _failed_rebase(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        tmp_path: Path,
    ) -> RebaseOutcome:
        mock_status.return_value = self._CLEAN
        mock_detect.return_value = "main"
        mock_rebase.return_value = False
        return attempt_rebase_and_push(tmp_path)

    @pytest.mark.parametrize(
        ("probe_status", "reason"),
        [("conflict", "conflict"), ("clean", "rebase_failed")],
    )
    def test_true_when_aborted_and_head_unchanged(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        mock_probe: MagicMock,
        mock_rebase_in_progress: MagicMock,
        tmp_path: Path,
        probe_status: str,
        reason: str,
    ) -> None:
        """Test no rebase in progress and HEAD at the pre-rebase SHA sets the flag."""
        mock_probe.return_value = _probe(probe_status, ["a.py"])
        mock_rebase_in_progress.return_value = False

        outcome = self._failed_rebase(mock_status, mock_detect, mock_rebase, tmp_path)

        assert outcome.reason == reason
        assert outcome.branch_unchanged is True
        mock_rebase_in_progress.assert_called_once_with(tmp_path)
        mock_push.assert_not_called()

    def test_false_when_rebase_in_progress(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        mock_rebase_in_progress: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test a rebase left in progress is not reported as unchanged."""
        mock_rebase_in_progress.return_value = True

        outcome = self._failed_rebase(mock_status, mock_detect, mock_rebase, tmp_path)

        assert outcome.reason == "rebase_failed"
        assert outcome.branch_unchanged is False

    def test_false_when_head_moved(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        mock_rebase_in_progress: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test HEAD differing from the pre-rebase SHA is not reported as unchanged."""
        mock_rebase_in_progress.return_value = False

        with patch(
            f"{_MODULE}.get_latest_commit_sha", side_effect=[_FULL_SHA, "f" * 40]
        ):
            outcome = self._failed_rebase(
                mock_status, mock_detect, mock_rebase, tmp_path
            )

        assert outcome.branch_unchanged is False

    def test_false_when_check_raises(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        mock_rebase_in_progress: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test an exception from the in-progress check is reported as not unchanged."""
        mock_rebase_in_progress.side_effect = RuntimeError("boom")

        outcome = self._failed_rebase(mock_status, mock_detect, mock_rebase, tmp_path)

        assert outcome.reason == "rebase_failed"
        assert outcome.branch_unchanged is False

    def test_false_on_success(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        mock_rebase_in_progress: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test a successful rebase never sets the flag."""
        mock_status.return_value = self._CLEAN
        mock_detect.return_value = "main"
        mock_rebase.return_value = True
        mock_push.return_value = True
        mock_rebase_in_progress.return_value = False

        outcome = attempt_rebase_and_push(tmp_path)

        assert outcome.ok
        assert outcome.branch_unchanged is False


@patch(f"{_MODULE}.push_changes", return_value=True)
@patch(f"{_MODULE}.rebase_onto_branch", return_value=True)
@patch(f"{_MODULE}.detect_base_branch", return_value="main")
@patch(
    f"{_MODULE}.get_full_status",
    return_value={"staged": [], "modified": [], "untracked": []},
)
class TestStartLine:
    """Tests for the configurable start line of attempt_rebase_and_push."""

    def test_default_info_line(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test the default start line is INFO 'Rebasing onto origin/<base>...'."""
        with caplog.at_level(logging.DEBUG, logger=_MODULE):
            attempt_rebase_and_push(tmp_path)

        assert any(
            r.levelno == logging.INFO
            and r.getMessage() == "Rebasing onto origin/main..."
            for r in caplog.records
        )

    def test_custom_level_and_message(
        self,
        mock_status: MagicMock,
        mock_detect: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test start_level / start_message replace the default start line."""
        with caplog.at_level(logging.DEBUG, logger=_MODULE):
            attempt_rebase_and_push(
                tmp_path,
                start_level=OUTPUT,
                start_message="Rebase 1/2: git-only rebase onto origin/%s",
            )

        messages = [(r.levelno, r.getMessage()) for r in caplog.records]
        assert (OUTPUT, "Rebase 1/2: git-only rebase onto origin/main") in messages
        assert not any(m == "Rebasing onto origin/main..." for _, m in messages)
