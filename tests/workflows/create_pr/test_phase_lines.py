"""Phase start/end lines of the create-pr workflow."""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.create_pr.pr_ops import (
    _add_pr_assignee_best_effort,
    _cleanup_commit_push,
    _resolve_issue_from_pr,
    create_pull_request,
    validate_branch_issue_linkage,
)
from mcp_coder.workflows.create_pr.pre_creation import _find_open_pr, _rebase_if_needed
from mcp_coder.workflows.create_pr.prerequisites import check_prerequisites
from mcp_coder.workflows.create_pr.summary import generate_pr_summary

_PR_OPS = "mcp_coder.workflows.create_pr.pr_ops"
_PREREQ = "mcp_coder.workflows.create_pr.prerequisites"
_SUMMARY = "mcp_coder.workflows.create_pr.summary"
_PRE = "mcp_coder.workflows.create_pr.pre_creation"
_PROJECT = Path("/test/project")

PhaseLines = Callable[[], list[dict[str, str]]]


def _of(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    """Return the lines of one phase."""
    return [line for line in lines if line["phase"] == phase]


def _assert_one_pair(lines: list[dict[str, str]], phase: str, status: str) -> None:
    """Assert exactly one start and one end line with the given status."""
    selected = _of(lines, phase)
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == status


def test_check_prerequisites_logs_one_pair(phase_lines: PhaseLines) -> None:
    """Passing prerequisites log one prerequisites pair with status ok."""
    with (
        patch(f"{_PREREQ}.check_git_clean", return_value=True),
        patch(f"{_PREREQ}.get_incomplete_tasks", return_value=[]),
        patch(f"{_PREREQ}.get_current_branch_name", return_value="feature-branch"),
        patch(f"{_PREREQ}.detect_base_branch", return_value="main"),
    ):
        assert check_prerequisites(_PROJECT) is True

    _assert_one_pair(phase_lines(), "prerequisites", "ok")


def test_generate_pr_summary_llm_failure_logs_error(phase_lines: PhaseLines) -> None:
    """An LLM failure logs pr_summary error and propagates."""
    with (
        patch(f"{_SUMMARY}.get_current_branch_name", return_value="feature-branch"),
        patch(f"{_SUMMARY}.detect_base_branch", return_value="main"),
        patch(f"{_SUMMARY}.get_pr_diff", return_value="diff content"),
        patch(f"{_SUMMARY}.get_prompt", return_value="template [git_diff_content]"),
        patch(f"{_SUMMARY}.get_branch_name_for_logging", return_value="feature-branch"),
        patch(f"{_SUMMARY}.prepare_llm_environment", return_value={}),
        patch(f"{_SUMMARY}.prompt_llm", side_effect=RuntimeError("llm down")),
        pytest.raises(RuntimeError, match="llm down"),
    ):
        generate_pr_summary(_PROJECT, "claude")

    _assert_one_pair(phase_lines(), "pr_summary", "error")


def test_find_open_pr_logs_one_pair(phase_lines: PhaseLines) -> None:
    """The open-PR lookup logs one pr_resume_lookup pair."""
    with (
        patch(f"{_PRE}.get_current_branch_name", return_value="feat"),
        patch(f"{_PRE}.PullRequestManager") as manager_class,
    ):
        manager_class.return_value.find_pull_request_by_head.return_value = []
        assert _find_open_pr(_PROJECT) is None

    _assert_one_pair(phase_lines(), "pr_resume_lookup", "ok")


def test_add_pr_assignee_swallowed_failure_logs_ok(phase_lines: PhaseLines) -> None:
    """A swallowed assignee failure still logs pr_assignee ok."""
    with (
        patch(f"{_PR_OPS}.get_repo_flag", return_value=True),
        patch(f"{_PR_OPS}.get_authenticated_username", return_value="octocat"),
        patch(f"{_PR_OPS}.PullRequestManager", side_effect=RuntimeError("boom")),
    ):
        _add_pr_assignee_best_effort(_PROJECT, 42)

    _assert_one_pair(phase_lines(), "pr_assignee", "ok")


def test_resolve_issue_from_pr_logs_one_pair(phase_lines: PhaseLines) -> None:
    """The closing-references fallback logs one pair and returns the issue."""
    with patch(f"{_PR_OPS}.PullRequestManager") as manager_class:
        manager_class.return_value.get_closing_issue_numbers.return_value = [7]
        assert _resolve_issue_from_pr(_PROJECT, 42) == 7

    _assert_one_pair(phase_lines(), "closing_refs_fallback", "ok")


def test_validate_branch_issue_linkage_logs_one_pair(
    tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """The real linkage check logs one branch_linkage pair."""
    manager = MagicMock()
    manager.get_linked_branch_and_closing_prs_or_none.return_value = (
        ["123-feature"],
        [],
    )
    with (
        patch(f"{_PR_OPS}.get_current_branch_name", return_value="123-feature"),
        patch(f"{_PR_OPS}.IssueBranchManager", return_value=manager),
    ):
        assert validate_branch_issue_linkage(tmp_path) == 123

    _assert_one_pair(phase_lines(), "branch_linkage", "ok")


def test_create_pull_request_logs_one_pair(phase_lines: PhaseLines) -> None:
    """The real create_pull_request logs exactly one pr_create pair."""
    with (
        patch(f"{_PR_OPS}.get_current_branch_name", return_value="feature-branch"),
        patch(f"{_PR_OPS}.detect_base_branch", return_value="main"),
        patch(f"{_PR_OPS}.check_base_branch_on_origin", return_value=None),
        patch(f"{_PR_OPS}.PullRequestManager") as manager_class,
    ):
        manager_class.return_value.create_pull_request.return_value = {
            "number": 123,
            "url": "https://github.com/owner/repo/pull/123",
        }
        result, error = create_pull_request(_PROJECT, "Title", "Body")

    assert error is None
    assert result is not None
    _assert_one_pair(phase_lines(), "pr_create", "ok")


def test_cleanup_commit_push_logs_one_pair(phase_lines: PhaseLines) -> None:
    """The real _cleanup_commit_push logs exactly one cleanup pair."""
    with (
        patch(f"{_PR_OPS}.cleanup_repository", return_value=True),
        patch(f"{_PR_OPS}.is_working_directory_clean", return_value=False),
        patch(
            f"{_PR_OPS}.commit_all_changes",
            return_value={"success": True, "commit_hash": "abc"},
        ),
        patch(f"{_PR_OPS}.git_push", return_value={"success": True}),
    ):
        assert _cleanup_commit_push(_PROJECT) is None

    _assert_one_pair(phase_lines(), "cleanup", "ok")


def test_rebase_if_needed_logs_one_pair(phase_lines: PhaseLines) -> None:
    """The real _rebase_if_needed logs exactly one rebase_precheck pair."""
    with (
        patch(f"{_PRE}.get_current_branch_name", return_value="feat"),
        patch(f"{_PRE}.detect_base_branch", return_value="main"),
        patch(f"{_PRE}.needs_rebase", return_value=(True, "behind by 2 commits")),
        patch(
            "mcp_coder.workflow_steps.rebase.git_only.attempt_rebase_and_push",
            return_value=RebaseOutcome(reason="ok", base_branch="main"),
        ),
        patch(
            "mcp_coder.workflow_steps.rebase.git_only.get_latest_commit_sha",
            return_value="before",
        ),
        patch(
            "mcp_coder.workflow_steps.rebase.git_only._reset_hard", return_value=True
        ),
    ):
        _rebase_if_needed(_PROJECT)

    _assert_one_pair(phase_lines(), "rebase_precheck", "ok")
