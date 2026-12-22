"""Post-creation steps (phase B) for the create-pr workflow.

After the PR is opened, mergeability is checked before CI, in the same order
as PR-health: a ``dirty`` PR gets one rebase-and-push, and if it is still
``dirty`` the CI wait is skipped because CI results on a conflicting branch
are moot, and the PR is handed to fix-conflict (``merge_conflict``).
Otherwise the CI run for the pushed HEAD is awaited. This phase only waits
and applies a final label - it never fixes CI or conflicts.

The steps take the run context; the phase B script in
:mod:`mcp_coder.workflows.create_pr.core` decides their order.
"""

import logging

from mcp_coder.mcp_workspace_git import get_current_branch_name, get_latest_commit_sha
from mcp_coder.mcp_workspace_github import CIResultsManager
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.ci_polling import _poll_for_ci_completion
from mcp_coder.workflow_steps.merge import run_auto_merge
from mcp_coder.workflow_steps.merge_check import is_real_green
from mcp_coder.workflow_steps.merge_finish import finish_auto_merge
from mcp_coder.workflow_steps.notices import post_branch_moved_notice
from mcp_coder.workflow_steps.rebase import (
    poll_mergeable_state,
    rebase_and_push_or_reset,
)
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.runtime import RunContext, log_step

logger = logging.getLogger(__name__)

_COMPLETED = "Create PR workflow completed successfully!"


def start_post_creation(run: RunContext) -> str | None:
    """Log the phase B step line and return the checked-out branch.

    Args:
        run: The run context.

    Returns:
        The branch name, or ``None`` when it cannot be determined.
    """
    log_step(run.definition, "post_creation")
    branch = get_current_branch_name(run.project_dir)
    if branch is None:
        logger.error("Could not determine current branch; skipping PR checks")
    return branch


def check_mergeability_and_ci(run: RunContext, branch: str) -> tuple[str, str | None]:
    """Check mergeability (rebasing once on ``dirty``), then wait for CI.

    A rebase stopped on ``branch_moved`` posts the branch-moved notice; the
    run continues with the PR's settled state.

    Args:
        run: The run context.
        branch: Head branch of the PR.

    Returns:
        Tuple of the label ID ("merge_conflict", "failing_ci" or
        "pr_created") and the HEAD SHA CI really passed on, or None when CI
        was not verified green on HEAD.
    """
    project_dir = run.project_dir
    state = poll_mergeable_state(project_dir, branch)
    logger.info("PR mergeable_state: %s", state)
    if state == "dirty":
        # Resets an unpushed rebase: the CI wait and the description refresh
        # must see the HEAD the PR actually has.
        outcome = rebase_and_push_or_reset(
            project_dir,
            branch,
            "After PR creation: ",
            suffix="; continuing without rebase",
        )
        if outcome.reason == "branch_moved":
            post_branch_moved_notice(
                run,
                issue_number=run.issue_number,
                stage="Post-creation rebase",
                llm_detail=None,
            )
        state = poll_mergeable_state(project_dir, branch)
        if state == "dirty":
            logger.log(
                OUTPUT,
                "PR still has merge conflicts after rebase; skipping CI wait; "
                "handing to fix-conflict",
            )
            return "merge_conflict", None

    try:
        ci_manager = CIResultsManager(project_dir)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.log(OUTPUT, "CI_API_ERROR: could not create CI manager (%s)", e)
        return "pr_created", None

    # Read after any rebase, so it is the HEAD that was actually pushed.
    expected_sha = get_latest_commit_sha(project_dir)
    ci_status, ci_ok = _poll_for_ci_completion(
        ci_manager, branch, expected_sha=expected_sha, log_level=OUTPUT
    )
    if ci_status is not None and not ci_ok:
        return "failing_ci", None
    verified = is_real_green(ci_status, ci_ok, expected_sha)
    return "pr_created", (expected_sha if verified else None)


def auto_merge_verified(run: RunContext, branch: str, verified_sha: str) -> int:
    """Terminal outcome step: squash-merge the PR CI really passed on.

    The merge outcome decides the final label (moved from ``pr_creating``).

    Args:
        run: The run context.
        branch: Head branch of the PR.
        verified_sha: HEAD SHA CI really passed on.

    Returns:
        The exit code of :func:`finish_auto_merge`.
    """
    outcome = run_auto_merge(run.project_dir, branch, verified_sha=verified_sha)
    rc = finish_auto_merge(
        run.project_dir,
        outcome,
        from_label_id="pr_creating",
        issue_number=run.issue_number,
        update_issue_labels=run.update_issue_labels,
        post_issue_comments=run.post_issue_comments,
    )
    if rc == 0:
        logger.log(OUTPUT, _COMPLETED)
    return rc


def skip_auto_merge(run: RunContext) -> None:
    """Log that auto-merge is skipped because CI is not verified green on HEAD.

    Args:
        run: The run context.
    """
    logger.warning(
        "Auto-merge skipped: CI not verified green on HEAD; keeping pr-created"
    )


def apply_outcome_label(run: RunContext, label: str) -> int:
    """Terminal outcome step: move the issue from ``pr_creating`` to ``label``.

    Args:
        run: The run context; its issue number must be set.
        label: Final label ID: "merge_conflict", "failing_ci" or "pr_created".

    Returns:
        The exit code of the label write: 1 when it fails, else 0.
    """
    rc = apply_final_label(run.project_dir, "pr_creating", label, run.issue_number)
    if rc != 0:
        logger.error("Create PR workflow failed: final issue label not applied")
    else:
        logger.log(OUTPUT, _COMPLETED)
    return rc


def log_label_not_updated(run: RunContext, label: str) -> None:
    """Log the phase B outcome when no label is written.

    Args:
        run: The run context.
        label: Final label ID that was not written.
    """
    if run.update_issue_labels:
        logger.warning("Skipping label update: branch was not linked to an issue")
    logger.log(OUTPUT, "Post-creation outcome: %s (label not updated)", label)


def conflict_not_handed_over(run: RunContext) -> int:
    """Terminal outcome step: a conflicting PR that nothing hands to fix-conflict.

    Args:
        run: The run context.

    Returns:
        1.
    """
    logger.error("PR still has merge conflicts and fix-conflict was not triggered")
    return 1


def log_completed(run: RunContext, *, with_warnings: bool) -> int:
    """Terminal outcome step: log the completion line.

    Args:
        run: The run context.
        with_warnings: If True, the run completed with warnings (labels were
            requested but no issue is linked).

    Returns:
        0.
    """
    if with_warnings:
        logger.log(OUTPUT, "Create PR workflow completed with warnings")
    else:
        logger.log(OUTPUT, _COMPLETED)
    return 0
