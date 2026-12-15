"""Steps of the create_pr workflow: phase A and the entry point's lookups.

The entry-point steps (:func:`linked_issue`, :func:`open_pr_number`,
:func:`issue_from_pr`) run before the runtime and never raise. The phase A
steps return their result or raise :class:`WorkflowAbort`.
"""

import logging

from mcp_coder.mcp_workspace_git import get_current_branch_name
from mcp_coder.mcp_workspace_github import detect_base_branch
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.pr_description import ensure_closing_reference
from mcp_coder.workflow_steps.prerequisites import check_git_clean
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext, log_step
from mcp_coder.workflows.create_pr import pr_ops
from mcp_coder.workflows.create_pr.pr_ops import (
    add_pr_assignee_best_effort,
    create_pull_request,
    resolve_issue_from_pr,
    validate_branch_issue_linkage,
)
from mcp_coder.workflows.create_pr.pre_creation import _find_open_pr, _rebase_if_needed
from mcp_coder.workflows.create_pr.prerequisites import check_prerequisites
from mcp_coder.workflows.create_pr.summary import generate_pr_summary

logger = logging.getLogger(__name__)


# --- entry-point steps (before the runtime; never raise) ---------------------


def linked_issue(run: RunContext) -> int | None:
    """Return the issue the current branch is linked to, if any.

    Used for the PR body's closing reference and for the final label.

    Args:
        run: The run context.

    Returns:
        The linked issue number, or ``None`` (not linked or lookup failed).
    """
    issue_number = validate_branch_issue_linkage(run.project_dir)
    if issue_number:
        logger.info("Branch linked to issue #%s", issue_number)
    else:
        logger.warning("Branch not linked to any issue")
    return issue_number


def open_pr_number(run: RunContext) -> int | None:
    """Return the number of the open PR for the current branch, if any.

    An open PR means phase A already ran: the workflow resumes.

    Args:
        run: The run context.

    Returns:
        The open PR's number, or ``None`` (none, or lookup failed).
    """
    pr = _find_open_pr(run.project_dir)
    return pr["number"] if pr else None


def issue_from_pr(run: RunContext, pr_number: int) -> int | None:
    """Return the first issue the PR closes (closing-references fallback).

    Args:
        run: The run context.
        pr_number: Number of the pull request.

    Returns:
        The issue number, or ``None`` when none is found or the lookup fails.
    """
    return resolve_issue_from_pr(run.project_dir, pr_number)


# --- phase A steps -----------------------------------------------------------


def log_resume(run: RunContext, pr_number: int) -> None:
    """Log that the PR already exists and the run resumes at phase B.

    Args:
        run: The run context.
        pr_number: Number of the open PR.
    """
    log_step(run.definition, "resume", number=pr_number)


def has_pr_info(run: RunContext) -> bool:
    """Return whether ``pr_info/`` is still in the project directory.

    Args:
        run: The run context.

    Returns:
        True when ``pr_info/`` exists.
    """
    return (run.project_dir / "pr_info").exists()


def require_clean_tree(run: RunContext) -> None:
    """Require a clean working tree before the resume cleanup.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``general`` at stage ``resume_cleanup`` when the tree
            is not clean.
    """
    if not check_git_clean(run.project_dir):
        raise WorkflowAbort("general", "resume_cleanup", "Working tree is not clean")


def cleanup_commit_push(run: RunContext) -> None:
    """Remove ``pr_info/`` and profiler output, commit, push.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``general`` at stage ``cleanup`` or ``push`` when a
            part fails.
    """
    # Module-qualified: this step shares the helper's name.
    failure = pr_ops.cleanup_commit_push(run.project_dir)
    if failure:
        stage, message = failure
        raise WorkflowAbort("general", stage, message)


def require_prerequisites(run: RunContext) -> None:
    """Check the prerequisites of PR creation.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``general`` at stage ``prerequisites`` when the check
            fails.
    """
    log_step(run.definition, "prerequisites")
    if not check_prerequisites(run.project_dir):
        logger.error("Prerequisites check failed")
        raise WorkflowAbort("general", "prerequisites", "Prerequisites check failed")


def rebase_if_behind(run: RunContext) -> None:
    """Rebase onto the base branch when behind; never fails the workflow.

    Args:
        run: The run context.
    """
    _rebase_if_needed(run.project_dir)


def generate_summary(run: RunContext) -> tuple[str, str]:
    """Generate the PR title and body with the LLM.

    Args:
        run: The run context.

    Returns:
        The PR title and body.

    Raises:
        WorkflowAbort: At stage ``summary_generation`` when the LLM call
            fails; the reason is classified (``timeout``, ``mcp_unavailable``,
            ``auth``, else ``general``).
    """  # noqa: DOC501, DOC502 - from_llm_error builds the WorkflowAbort
    log_step(run.definition, "summary")
    try:
        return generate_pr_summary(
            run.project_dir, run.provider, run.mcp_config, run.settings_file
        )
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.error(f"Failed to generate PR summary: {e}")
        raise WorkflowAbort.from_llm_error(e, "summary_generation") from e


def open_pull_request(run: RunContext, title: str, body: str) -> int:
    """Open the pull request; the body closes the linked issue when known.

    Args:
        run: The run context.
        title: PR title.
        body: PR body.

    Returns:
        The new PR's number.

    Raises:
        WorkflowAbort: ``general`` at stage ``pr_creation`` when the PR
            cannot be created.
    """
    log_step(run.definition, "create")
    if run.issue_number is not None:
        body = ensure_closing_reference(body, run.issue_number)
    pr_result, pr_error = create_pull_request(run.project_dir, title, body)
    if not pr_result:
        error_msg = pr_error or "Failed to create pull request"
        logger.error(error_msg)
        raise WorkflowAbort("general", "pr_creation", error_msg)

    pr_number = pr_result["number"]
    pr_url = pr_result.get("url", "")
    current_branch = get_current_branch_name(run.project_dir)
    base_branch = detect_base_branch(run.project_dir, current_branch=current_branch)
    logger.log(OUTPUT, "PR #%s: %s", pr_number, title)
    logger.log(OUTPUT, "PR URL: %s (%s → %s)", pr_url, current_branch, base_branch)
    return pr_number


def assign_pr(run: RunContext, pr_number: int) -> None:
    """Assign the PR to the authenticated user on the auto-review path only.

    Best-effort: never fails the workflow.

    Args:
        run: The run context.
        pr_number: Number of the new PR.
    """
    add_pr_assignee_best_effort(run.project_dir, pr_number)
