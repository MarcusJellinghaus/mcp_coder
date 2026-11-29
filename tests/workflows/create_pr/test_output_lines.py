"""OUTPUT-level start and end lines of the create-pr workflow."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.create_pr.core import run_create_pr_workflow
from mcp_coder.workflows.create_pr.post_creation import run_post_creation
from mcp_coder.workflows.create_pr.pre_creation import _rebase_if_needed
from tests.section_pattern import SECTION_PATTERN

_CORE = "mcp_coder.workflows.create_pr.core"
_PRE = "mcp_coder.workflows.create_pr.pre_creation"
_POST = "mcp_coder.workflows.create_pr.post_creation"
_PR = {"number": 42, "url": "https://github.com/test/repo/pull/42"}
_END = "Create PR workflow completed successfully!"


def _output(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


@contextmanager
def _phase_b_patches() -> Iterator[None]:
    """Phase B without GitHub: clean PR, CI not verified, HEAD unchanged."""
    with (
        patch(f"{_POST}._check_mergeability_and_ci", return_value=("pr_created", None)),
        patch(f"{_POST}.get_latest_commit_sha", return_value="abc123"),
    ):
        yield


@pytest.fixture
def phase_b_mocks() -> Iterator[None]:
    """Phase B without GitHub."""
    with _phase_b_patches():
        yield


@pytest.fixture
def phase_a_mocks() -> Iterator[None]:
    """Phase A for a new PR: every step succeeds, cleanup has changes."""
    with (
        _phase_b_patches(),
        patch(f"{_CORE}._find_open_pr", return_value=None),
        patch(f"{_CORE}.check_prerequisites", return_value=True),
        patch(f"{_CORE}._rebase_if_needed"),
        patch(f"{_CORE}.generate_pr_summary", return_value=("Title", "Body")),
        patch(f"{_CORE}.cleanup_repository", return_value=True),
        patch(f"{_CORE}.is_working_directory_clean", return_value=False),
        patch(
            f"{_CORE}.commit_all_changes",
            return_value={"success": True, "commit_hash": "abc123"},
        ),
        patch(f"{_CORE}.git_push", return_value={"success": True}),
        patch(f"{_CORE}.create_pull_request", return_value=(_PR, None)),
        patch(f"{_CORE}.get_current_branch_name", return_value="5-feat"),
        patch(f"{_CORE}.detect_base_branch", return_value="main"),
        patch(f"{_CORE}._add_pr_assignee_best_effort"),
    ):
        yield


class TestStartLines:
    """Stage start lines open a Jenkins console section; the end line does not."""

    @pytest.mark.usefixtures("phase_a_mocks")
    def test_new_pr_run(self, caplog: pytest.LogCaptureFixture) -> None:
        """Steps 1-5 and the post-creation checks line match the section pattern."""
        caplog.set_level(OUTPUT)

        assert run_create_pr_workflow(Path("/test"), "claude") == 0

        lines = _output(caplog)
        starts = [m for m in lines if SECTION_PATTERN.search(m)]
        assert starts == [
            "PR creation step 1/5: Checking prerequisites...",
            "PR creation step 2/5: Generating PR summary...",
            "PR creation step 3/5: Cleaning up repository...",
            "PR creation step 4/5: Pushing commits...",
            "PR creation step 5/5: Creating pull request...",
            "PR creation: post-creation checks",
        ]
        assert _END in lines
        assert not SECTION_PATTERN.search(_END)

    @pytest.mark.usefixtures("phase_a_mocks")
    def test_cleanup_commit_uses_label(self) -> None:
        """The cleanup commit message carries the stage label."""
        with patch(
            f"{_CORE}.commit_all_changes",
            return_value={"success": True, "commit_hash": "abc123"},
        ) as mock_commit:
            assert run_create_pr_workflow(Path("/test"), "claude") == 0

        mock_commit.assert_called_once_with(
            "PR creation: remove pr_info/", Path("/test")
        )

    @pytest.mark.usefixtures("phase_b_mocks")
    def test_resume_run(self, caplog: pytest.LogCaptureFixture) -> None:
        """An open PR → resume line and post-creation checks line."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_CORE}._find_open_pr", return_value=_PR),
            patch(f"{_CORE}.get_current_branch_name", return_value="5-feat"),
        ):
            assert run_create_pr_workflow(Path("/test"), "claude") == 0

        starts = [m for m in _output(caplog) if SECTION_PATTERN.search(m)]
        assert starts == [
            "PR creation: PR #42 already exists - resuming at post-creation checks",
            "PR creation: post-creation checks",
        ]

    def test_unknown_branch_in_phase_b(self, caplog: pytest.LogCaptureFixture) -> None:
        """No current branch → post-creation checks line is still logged."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_CORE}._find_open_pr", return_value=_PR),
            patch(f"{_CORE}.get_current_branch_name", return_value=None),
            patch(f"{_CORE}.apply_post_creation_label", return_value=0) as label,
        ):
            assert run_create_pr_workflow(Path("/test"), "claude") == 0

        label.assert_called_once()
        assert "PR creation: post-creation checks" in _output(caplog)

    def test_behind_base_rebase_line(self, caplog: pytest.LogCaptureFixture) -> None:
        """Branch behind its base → labelled rebase start line."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_PRE}.get_current_branch_name", return_value="5-feat"),
            patch(f"{_PRE}.detect_base_branch", return_value="main"),
            patch(f"{_PRE}.needs_rebase", return_value=(True, "behind")),
            patch(f"{_PRE}.get_latest_commit_sha", return_value="before"),
            patch(
                f"{_PRE}._attempt_rebase_and_push",
                return_value=RebaseOutcome(reason="ok", base_branch="main"),
            ),
        ):
            _rebase_if_needed(Path("/test"))

        lines = _output(caplog)
        assert "PR creation: rebase onto origin/main" in lines
        assert SECTION_PATTERN.search("PR creation: rebase onto origin/main")
        assert not [m for m in lines if m.startswith("Branch is behind")]


class TestAutoMergeEndLine:
    """The auto-merge path logs the end line only when the merge finished fine."""

    @pytest.mark.parametrize(("rc", "logged"), [(0, True), (1, False)])
    def test_end_line_follows_finish_auto_merge(
        self, rc: int, logged: bool, caplog: pytest.LogCaptureFixture
    ) -> None:
        """finish_auto_merge → 0 logs the end line; → 1 does not."""
        caplog.set_level(OUTPUT)
        finish = MagicMock(return_value=rc)
        with (
            patch(
                f"{_POST}._check_mergeability_and_ci",
                return_value=("pr_created", "abc123"),
            ),
            patch(f"{_POST}.get_latest_commit_sha", return_value="abc123"),
            patch(f"{_POST}.run_auto_merge"),
            patch(f"{_POST}.finish_auto_merge", finish),
        ):
            result = run_post_creation(
                Path("/test"),
                "5-feat",
                "claude",
                issue_number=5,
                update_issue_labels=True,
                auto_merge=True,
            )

        assert result == rc
        finish.assert_called_once()
        assert (_END in _output(caplog)) is logged
