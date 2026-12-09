"""Create pull request workflow script.

This module orchestrates the complete PR creation workflow.
"""

import logging
import time
from pathlib import Path

from mcp_coder.constants import DEFAULT_IGNORED_BUILD_ARTIFACTS
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.mcp_workspace_git import (
    commit_all_changes,
    extract_issue_number_from_branch,
    get_current_branch_name,
    git_push,
    is_working_directory_clean,
)
from mcp_coder.mcp_workspace_github import (
    IssueBranchManager,
    PullRequestData,
    PullRequestManager,
    detect_base_branch,
    get_authenticated_username,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.repo_config import get_repo_flag
from mcp_coder.workflow_utils.base_branch import check_base_branch_on_origin
from mcp_coder.workflow_utils.branch_linkage import is_branch_linked_to_issue
from mcp_coder.workflow_utils.failure_handling import (
    format_mcp_unavailable_message,
    llm_failure_reason,
    run_guarded,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflows.create_pr.cleanup import cleanup_repository
from mcp_coder.workflows.create_pr.helpers import (
    PR_CREATION_LABEL,
)
from mcp_coder.workflows.create_pr.helpers import (
    ensure_closing_reference as ensure_closing_reference,
)
from mcp_coder.workflows.create_pr.helpers import (
    handle_create_pr_failure as _handle_create_pr_failure_impl,
)
from mcp_coder.workflows.create_pr.helpers import parse_pr_summary as parse_pr_summary
from mcp_coder.workflows.create_pr.post_creation import (
    apply_post_creation_label,
    run_post_creation,
)
from mcp_coder.workflows.create_pr.pre_creation import (
    _find_open_pr,
    _rebase_if_needed,
    _resume_cleanup,
)
from mcp_coder.workflows.create_pr.prerequisites import check_prerequisites
from mcp_coder.workflows.create_pr.summary import generate_pr_summary

# Setup logger
logger = logging.getLogger(__name__)


# Re-export parse_pr_summary for backward compatibility
# (imported from helpers above)


@log_phase("pr_create")
def create_pull_request(
    project_dir: Path, title: str, body: str
) -> tuple[PullRequestData | None, str | None]:
    """Create GitHub pull request using PullRequestManager.

    Args:
        project_dir: Path to project directory
        title: PR title
        body: PR body/description

    Returns:
        Tuple of (PullRequestData dict, None) on success,
        (None, error_message) on failure.
    """
    logger.info("Creating GitHub pull request...")

    # Get current and base branches
    current_branch = get_current_branch_name(project_dir)
    if current_branch is None:
        logger.error("Could not determine current branch")
        return None, "Could not determine current branch"

    base_branch = detect_base_branch(project_dir, current_branch=current_branch)
    if base_branch is None:
        logger.error(
            "Could not detect base branch for PR creation.\n"
            "Tip: Add '### Base Branch' section to your GitHub issue (only honoured "
            "when the issue body is trusted — see docs/repository-setup/github.md)."
        )
        return None, "Could not detect base branch for PR creation"

    missing_err = check_base_branch_on_origin(project_dir, base_branch)
    if missing_err:
        logger.error(missing_err)
        return None, missing_err

    try:
        # Create PR using PullRequestManager
        pr_manager = PullRequestManager(project_dir)
        pr_result = pr_manager.create_pull_request(
            title=title,
            head_branch=current_branch,
            base_branch=base_branch,
            body=body,
        )

        return pr_result, None

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error creating pull request: {e}")
        return None, f"Error creating pull request: {e}"


@log_phase("branch_linkage")
def validate_branch_issue_linkage(project_dir: Path) -> int | None:
    """Validate current branch is linked to an issue.

    "Linked" means the branch is a linked branch of the issue, or the head
    of an open PR that closes the issue.

    Args:
        project_dir: Path to the project directory

    Returns:
        Issue number if branch is linked, None otherwise (not linked,
        lookup failed, or an error occurred)
    """
    try:
        # 1. Get current branch name
        branch_name = get_current_branch_name(project_dir)
        if not branch_name:
            logger.warning("Could not determine current branch name")
            return None

        # 2. Extract issue number from branch name
        issue_number = extract_issue_number_from_branch(branch_name)
        if issue_number is None:
            logger.warning(
                f"Branch name '{branch_name}' does not start with issue number"
            )
            return None

        # 3. Check linked branches and open closing PRs (helper logs outcome)
        branch_manager = IssueBranchManager(project_dir=project_dir)
        if is_branch_linked_to_issue(branch_manager, issue_number, branch_name):
            return issue_number
        return None

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error validating branch-issue linkage: {e}")
        return None


# Backward-compatible alias for a function moved to the helpers module.
# Tests patch this name at "mcp_coder.workflows.create_pr.core.*",
# so keeping it in this module's namespace is required.
_handle_create_pr_failure = _handle_create_pr_failure_impl


@log_phase("pr_assignee")
def _add_pr_assignee_best_effort(project_dir: Path, pr_number: int) -> None:
    """Assign the PR to the authenticated user on the auto-review path only.

    No-op when auto_review_implementation is off for the repo. Best-effort:
    logs a warning on failure, never raises.

    Args:
        project_dir: Path to the project directory (git remote → repo config).
        pr_number: Number of the freshly created pull request.
    """
    if not get_repo_flag(project_dir, "auto_review_implementation"):
        return

    try:
        username = get_authenticated_username()
        PullRequestManager(project_dir).add_assignees(pr_number, username)
        logger.info("Assigned PR #%s to %s", pr_number, username)
    except Exception as e:  # pylint: disable=broad-exception-caught  # best-effort; never fail the workflow
        logger.warning("assignee-add failed (non-blocking): %s", e)


@log_phase("cleanup")
def _cleanup_commit_push(project_dir: Path) -> tuple[str, str] | None:
    """Clean up pr_info/ and profiler output, commit, push.

    Args:
        project_dir: Path to the project directory.

    Returns:
        None on success, else (stage, message) for _handle_create_pr_failure.
    """
    # Step 3: Clean up repository
    logger.log(OUTPUT, "%s step 3/5: Cleaning up repository...", PR_CREATION_LABEL)
    if not cleanup_repository(project_dir):
        logger.error("Repository cleanup failed")
        return "cleanup", "Repository cleanup failed"

    # Check if there are changes to commit
    if not is_working_directory_clean(
        project_dir, ignore_files=DEFAULT_IGNORED_BUILD_ARTIFACTS
    ):
        # Commit cleanup changes
        logger.info("Committing cleanup changes...")
        commit_result = commit_all_changes(
            f"{PR_CREATION_LABEL}: remove pr_info/", project_dir
        )

        if not commit_result["success"]:
            # Ignore "No staged files" - this is expected when cleanup had no effect
            error_msg = commit_result.get("error") or ""
            if "No staged files" not in error_msg:
                logger.error(
                    f"Failed to commit cleanup changes: {commit_result['error']}"
                )
                return "cleanup", f"Failed to commit cleanup: {commit_result['error']}"
            logger.info("No cleanup changes to commit (files were already clean)")
        else:
            logger.info("Cleanup committed: %s", commit_result["commit_hash"])
    else:
        logger.info("No cleanup changes to commit")

    # Step 4: Push commits
    logger.log(OUTPUT, "%s step 4/5: Pushing commits...", PR_CREATION_LABEL)
    push_result = git_push(project_dir)
    if not push_result["success"]:
        logger.error(f"Failed to push commits: {push_result['error']}")
        return "push", push_result.get("error", "Unknown push error")
    logger.info("Commits pushed successfully")
    return None


@log_phase("closing_refs_fallback")
def _resolve_issue_from_pr(project_dir: Path, pr_number: int) -> int | None:
    """Closing-references fallback: first issue the PR closes, or None. Never raises.

    Args:
        project_dir: Path to the project directory.
        pr_number: Number of the pull request to query.

    Returns:
        The first closing issue number, or None if none found or lookup failed.
    """
    logger.info("Attempting fallback: querying PR closing issues references...")
    try:
        pr_mgr = PullRequestManager(project_dir)
        closing_issues = pr_mgr.get_closing_issue_numbers(pr_number)
        if len(closing_issues) == 1:
            logger.info("Fallback found closing issue #%s from PR", closing_issues[0])
            return closing_issues[0]
        if len(closing_issues) > 1:
            logger.warning(
                "Multiple closing issues found: %s, using first (#%s)",
                closing_issues,
                closing_issues[0],
            )
            return closing_issues[0]
        logger.debug("No closing issues found for PR #%s", pr_number)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to query closing issues (non-blocking): %s", e)
    return None


def run_create_pr_workflow(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
    auto_merge: bool = False,
) -> int:
    """Main workflow orchestration function - creates PR and cleans up repository.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        update_issue_labels: If True, update GitHub issue labels on success
        post_issue_comments: If True, post comments on the issue on failure
        auto_merge: If True, squash-merge the PR once CI is really green on HEAD

    Returns:
        int: Exit code. 0 once the PR exists and phase B ends on pr_created,
        merge_conflict or failing_ci (10 / 71 / 81); 1 when the final label
        could not be applied, on merge_conflict with no label written (no
        ``update_issue_labels`` or no linked issue), when phase A fails, or
        when either phase crashes. With ``auto_merge``, the merge outcome
        decides: 1 on pr_merge_conflict (74) / merge_failed (99f).

    Note:
        The workflow runs as two phases, each wrapped in :func:`run_guarded`.
        Phase A (prerequisites → PR creation) nets SIGTERM / unexpected exits
        into the general ``pr_creating_failed`` label. Deliberate failure
        sites still call :func:`_handle_create_pr_failure` and ``return 1``;
        the summary-generation catch classifies the LLM failure into
        ``pr_creating_timeout`` / ``pr_creating_mcp`` / ``pr_creating_failed``.
        Phase B (mergeability check, CI wait, final label) always runs once
        the PR exists, also with ``update_issue_labels=False``; a crash there
        posts a crash comment and sets ``pr_created``.
    """
    logger.info("Starting create PR workflow...")
    logger.info("Using project directory: %s", project_dir)

    start_time = time.time()

    # Branch-issue linkage, used for the PR body's closing reference and for
    # the final label. It usually still resolves after PR creation (via open
    # closing PRs). It is None only when the branch lacks the issue prefix,
    # the PR has no closing reference, or the lookup fails; phase A's
    # closing-references fallback covers the first case.
    cached_issue_number: int | None = validate_branch_issue_linkage(project_dir)
    if cached_issue_number:
        logger.info("Branch linked to issue #%s", cached_issue_number)
    else:
        logger.warning("Branch not linked to any issue")

    # Resume: an open PR for this branch means phase A already ran.
    existing_pr = _find_open_pr(project_dir)
    if existing_pr and update_issue_labels and cached_issue_number is None:
        cached_issue_number = _resolve_issue_from_pr(project_dir, existing_pr["number"])

    def fail(stage: str, message: str, category: str = "pr_creating_failed") -> int:
        """Report a deliberate phase A failure.

        Returns:
            Exit code 1.
        """
        _handle_create_pr_failure(
            stage=stage,
            message=message,
            project_dir=project_dir,
            update_issue_labels=update_issue_labels,
            post_issue_comments=post_issue_comments,
            elapsed_time=time.time() - start_time,
            issue_number=cached_issue_number,
            category=category,
        )
        return 1

    def phase_a() -> int:
        nonlocal cached_issue_number

        if existing_pr:
            logger.log(
                OUTPUT,
                "%s: PR #%s already exists - resuming at post-creation checks",
                PR_CREATION_LABEL,
                existing_pr["number"],
            )
            failure = _resume_cleanup(project_dir, _cleanup_commit_push)
            return fail(*failure) if failure else 0

        # Step 1: Check prerequisites
        logger.log(OUTPUT, "%s step 1/5: Checking prerequisites...", PR_CREATION_LABEL)
        if not check_prerequisites(project_dir):
            logger.error("Prerequisites check failed")
            return fail("prerequisites", "Prerequisites check failed")

        # Rebase onto the base branch when behind (never fails the workflow)
        _rebase_if_needed(project_dir)

        # Step 2: Generate PR summary
        logger.log(OUTPUT, "%s step 2/5: Generating PR summary...", PR_CREATION_LABEL)
        try:
            title, body = generate_pr_summary(
                project_dir, provider, mcp_config, settings_file
            )
        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error(f"Failed to generate PR summary: {e}")
            reason = llm_failure_reason(e) or "general"
            category = {
                "timeout": "pr_creating_timeout",
                "mcp_unavailable": "pr_creating_mcp",
            }.get(reason, "pr_creating_failed")
            message = (
                format_mcp_unavailable_message(e)
                if isinstance(e, McpServersUnavailableError)
                else str(e)
            )
            return fail("summary_generation", message, category)

        # Steps 3-4: Clean up repository, commit, push
        failure = _cleanup_commit_push(project_dir)
        if failure:
            return fail(*failure)

        # Step 5: Create pull request
        logger.log(OUTPUT, "%s step 5/5: Creating pull request...", PR_CREATION_LABEL)
        if cached_issue_number:
            body = ensure_closing_reference(body, cached_issue_number)
        pr_result, pr_error = create_pull_request(project_dir, title, body)
        if not pr_result:
            error_msg = pr_error or "Failed to create pull request"
            logger.error(error_msg)
            return fail("pr_creation", error_msg)

        pr_number = pr_result["number"]
        pr_url = pr_result.get("url", "")
        pr_title = title
        current_branch = get_current_branch_name(project_dir)
        base_branch = detect_base_branch(project_dir, current_branch=current_branch)
        logger.log(OUTPUT, "PR #%s: %s", pr_number, pr_title)
        logger.log(OUTPUT, "PR URL: %s (%s → %s)", pr_url, current_branch, base_branch)

        # Auto-review path only: assign the PR to the authenticated user
        # (best-effort — never fails the workflow or flips a label).
        _add_pr_assignee_best_effort(project_dir, pr_number)

        # Fallback: query closingIssuesReferences if no issue found from branch
        if update_issue_labels and cached_issue_number is None:
            cached_issue_number = _resolve_issue_from_pr(project_dir, pr_number)
        return 0

    def phase_b() -> int:
        logger.log(OUTPUT, "%s: post-creation checks", PR_CREATION_LABEL)
        branch = get_current_branch_name(project_dir)
        if branch is None:
            logger.error("Could not determine current branch; skipping PR checks")
            return apply_post_creation_label(
                project_dir,
                "pr_created",
                issue_number=cached_issue_number,
                update_issue_labels=update_issue_labels,
            )
        return run_post_creation(
            project_dir,
            branch,
            provider,
            mcp_config,
            settings_file,
            issue_number=cached_issue_number,
            update_issue_labels=update_issue_labels,
            post_issue_comments=post_issue_comments,
            auto_merge=auto_merge,
        )

    rc = run_guarded(
        phase_a,
        project_dir=project_dir,
        from_label_id="pr_creating",
        general_category="pr_creating_failed",
        workflow_title="PR Creation",
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        issue_number=cached_issue_number,
    )
    if rc != 0:
        return rc
    # Read after phase A, so an issue found by the closing-references fallback is used.
    return run_guarded(
        phase_b,
        project_dir=project_dir,
        from_label_id="pr_creating",
        general_category="pr_created",
        workflow_title="PR Creation",
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        issue_number=cached_issue_number,
    )
