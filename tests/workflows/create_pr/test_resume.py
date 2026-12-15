"""Tests for the create-pr resume path: an open PR for the branch skips phase A."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflows.create_pr.core import run_create_pr_workflow
from mcp_coder.workflows.create_pr.definition import PHASE_B

_CORE = "mcp_coder.workflows.create_pr.core"
_STEPS = "mcp_coder.workflows.create_pr.steps"
_PR_OPS = "mcp_coder.workflows.create_pr.pr_ops"
_FAILURE = "mcp_coder.workflow_utils.failure_handling"
_PR = {"number": 42, "url": "https://github.com/test/repo/pull/42"}


@dataclass
class _Mocks:
    linkage: MagicMock
    find_pr: MagicMock
    cleanup: MagicMock
    resolve: MagicMock
    post_creation: MagicMock
    handle_failure: MagicMock
    git_clean: MagicMock
    prereqs: MagicMock
    generate: MagicMock
    create_pr: MagicMock


@pytest.fixture
def mocks() -> Iterator[_Mocks]:
    """Patch every collaborator of the resume path; an open PR exists."""
    with (
        patch(f"{_STEPS}.validate_branch_issue_linkage", return_value=5) as linkage,
        patch(f"{_STEPS}._find_open_pr", return_value=_PR) as find_pr,
        patch(f"{_PR_OPS}.cleanup_commit_push", return_value=None) as cleanup,
        patch(f"{_STEPS}.resolve_issue_from_pr", return_value=None) as resolve,
        patch(f"{_CORE}.post_creation_checks", return_value=0) as post,
        patch(f"{_FAILURE}.handle_workflow_failure") as handle_failure,
        patch(f"{_FAILURE}._branch_head", return_value=("5-feat", "abc1234")),
        patch(f"{_STEPS}.check_prerequisites") as prereqs,
        patch(f"{_STEPS}.generate_pr_summary") as generate,
        patch(f"{_STEPS}.create_pull_request") as create_pr,
        patch(f"{_STEPS}.check_git_clean", return_value=True) as git_clean,
    ):
        yield _Mocks(
            linkage=linkage,
            find_pr=find_pr,
            cleanup=cleanup,
            resolve=resolve,
            post_creation=post,
            handle_failure=handle_failure,
            git_clean=git_clean,
            prereqs=prereqs,
            generate=generate,
            create_pr=create_pr,
        )


class TestResumePath:
    """run_create_pr_workflow with an open PR for the current branch."""

    def test_no_pr_info_skips_to_phase_b(self, mocks: _Mocks, tmp_path: Path) -> None:
        """Phase A creation steps are skipped; phase B and the final label run."""
        result = run_create_pr_workflow(tmp_path, "claude", update_issue_labels=True)

        assert result == 0
        mocks.prereqs.assert_not_called()
        mocks.generate.assert_not_called()
        mocks.create_pr.assert_not_called()
        mocks.cleanup.assert_not_called()
        mocks.post_creation.assert_called_once()
        run = mocks.post_creation.call_args.args[0]
        assert run.definition is PHASE_B
        assert (run.project_dir, run.provider, run.mcp_config, run.settings_file) == (
            tmp_path,
            "claude",
            None,
            None,
        )
        assert run.issue_number == 5
        assert run.update_issue_labels is True
        assert run.post_issue_comments is False
        assert run.auto_merge is False

    def test_pr_info_clean_runs_cleanup_then_phase_b(
        self, mocks: _Mocks, tmp_path: Path
    ) -> None:
        """pr_info/ left over → cleanup/commit/push, then phase B."""
        (tmp_path / "pr_info").mkdir()
        manager = MagicMock()
        manager.attach_mock(mocks.cleanup, "cleanup")
        manager.attach_mock(mocks.post_creation, "post_creation")

        result = run_create_pr_workflow(tmp_path, "claude")

        assert result == 0
        mocks.cleanup.assert_called_once_with(tmp_path)
        assert [c[0] for c in manager.mock_calls] == ["cleanup", "post_creation"]

    def test_pr_info_dirty_tree_fails(self, mocks: _Mocks, tmp_path: Path) -> None:
        """Dirty tree with pr_info/ → resume_cleanup failure, no phase B."""
        (tmp_path / "pr_info").mkdir()
        mocks.git_clean.return_value = False

        result = run_create_pr_workflow(tmp_path, "claude")

        assert result == 1
        mocks.cleanup.assert_not_called()
        mocks.handle_failure.assert_called_once()
        failure = mocks.handle_failure.call_args.args[0]
        assert failure.stage == "resume_cleanup"
        assert failure.message == "Working tree is not clean"
        assert failure.category == "pr_creating_failed"
        mocks.post_creation.assert_not_called()

    def test_push_failure_fails(self, mocks: _Mocks, tmp_path: Path) -> None:
        """Cleanup push rejected → failure handler with stage push, no phase B."""
        (tmp_path / "pr_info").mkdir()
        mocks.cleanup.return_value = ("push", "rejected")

        result = run_create_pr_workflow(tmp_path, "claude")

        assert result == 1
        failure = mocks.handle_failure.call_args.args[0]
        assert failure.stage == "push"
        assert failure.message == "rejected"
        mocks.post_creation.assert_not_called()

    def test_issue_resolved_from_pr_when_not_linked(
        self, mocks: _Mocks, tmp_path: Path
    ) -> None:
        """Linkage None → closing-references fallback feeds failure and label."""
        mocks.linkage.return_value = None
        mocks.resolve.return_value = 5
        (tmp_path / "pr_info").mkdir()
        mocks.git_clean.return_value = False

        result = run_create_pr_workflow(tmp_path, "claude", update_issue_labels=True)

        assert result == 1
        mocks.resolve.assert_called_once_with(tmp_path, 42)
        assert mocks.handle_failure.call_args.kwargs["issue_number"] == 5

        mocks.handle_failure.reset_mock()
        mocks.git_clean.return_value = True

        result = run_create_pr_workflow(tmp_path, "claude", update_issue_labels=True)

        assert result == 0
        mocks.handle_failure.assert_not_called()
        assert mocks.post_creation.call_args.args[0].issue_number == 5

    def test_no_resolve_without_label_updates(
        self, mocks: _Mocks, tmp_path: Path
    ) -> None:
        """The closing-references fallback keeps the update_issue_labels gate."""
        mocks.linkage.return_value = None

        result = run_create_pr_workflow(tmp_path, "claude")

        assert result == 0
        mocks.resolve.assert_not_called()

    @patch(
        "mcp_coder.workflow_utils.failure_handling._branch_head",
        return_value=("5-feat", "abc1234"),
    )
    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    def test_crash_in_cleanup_netted_by_phase_a_guard(
        self,
        mock_workflow_failure: MagicMock,
        _mock_branch_head: MagicMock,
        mocks: _Mocks,
        tmp_path: Path,
    ) -> None:
        """A crash in the resume cleanup → pr_creating_failed with the resolved issue."""
        mocks.linkage.return_value = None
        mocks.resolve.return_value = 5
        (tmp_path / "pr_info").mkdir()
        mocks.cleanup.side_effect = RuntimeError("boom")

        result = run_create_pr_workflow(tmp_path, "claude", update_issue_labels=True)

        assert result == 1
        mock_workflow_failure.assert_called_once()
        failure = mock_workflow_failure.call_args.args[0]
        assert failure.category == "pr_creating_failed"
        assert mock_workflow_failure.call_args.kwargs["issue_number"] == 5
        mocks.post_creation.assert_not_called()
