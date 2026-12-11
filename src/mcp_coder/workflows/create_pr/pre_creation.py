"""Pre-creation steps for the create-pr workflow.

Runs before the PR summary is generated. Kept out of ``core.py`` so that
module stays under the CI file-size gate. Must not import ``create_pr.core``.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from mcp_coder.mcp_workspace_git import (
    get_current_branch_name,
    get_latest_commit_sha,
    needs_rebase,
)
from mcp_coder.mcp_workspace_github import (
    PullRequestData,
    PullRequestManager,
    detect_base_branch,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.prerequisites import check_git_clean
from mcp_coder.workflow_steps.rebase import (
    WARN_REASONS,
    _attempt_rebase_and_push,
    _reset_hard,
    rebase_outcome_line,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflows.create_pr.helpers import PR_CREATION_LABEL

logger = logging.getLogger(__name__)


@log_phase("pr_resume_lookup")
def _find_open_pr(project_dir: Path) -> PullRequestData | None:
    """Open PR whose head is the current branch, or None (also on lookup error).

    Never raises: a lookup failure falls back to the normal PR creation path.

    Args:
        project_dir: Path to the project directory.

    Returns:
        The first open PR for the current branch, or None.
    """
    try:
        branch = get_current_branch_name(project_dir)
        if branch is None:
            return None
        prs = PullRequestManager(project_dir).find_pull_request_by_head(branch)
        return prs[0] if prs else None
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.warning("Open PR lookup failed (non-blocking): %s", e)
        return None


def _resume_cleanup(
    project_dir: Path,
    cleanup_commit_push: Callable[[Path], tuple[str, str] | None],
) -> tuple[str, str] | None:
    """On resume: if pr_info/ exists, require a clean tree, then run cleanup_commit_push.

    Args:
        project_dir: Path to the project directory.
        cleanup_commit_push: Cleanup/commit/push step (``core._cleanup_commit_push``).

    Returns:
        None on success or nothing to do, else (stage, message).
    """
    if not (project_dir / "pr_info").exists():
        return None
    if not check_git_clean(project_dir):
        return "resume_cleanup", "Working tree is not clean"
    return cleanup_commit_push(project_dir)


@log_phase("rebase_precheck")
def _rebase_if_needed(project_dir: Path) -> None:
    """Rebase onto the base branch and push, only when the branch is behind.

    Never fails the workflow: a missing base, a ``needs_rebase`` error, a
    failed rebase or any exception is logged and skipped. A resulting
    ``dirty`` PR is handled after creation.

    Args:
        project_dir: Path to the project directory.
    """
    try:
        branch = get_current_branch_name(project_dir)
        base = detect_base_branch(project_dir, current_branch=branch)
        if base is None:
            logger.warning("Could not detect base branch; skipping rebase before PR")
            return

        needed, reason = needs_rebase(project_dir, base)
        if not needed:
            if reason.startswith("error:"):
                logger.warning(
                    "Rebase check failed for origin/%s (non-blocking): %s",
                    base,
                    reason,
                )
            else:
                logger.info("Branch is up to date with origin/%s", base)
            return

        logger.log(OUTPUT, "%s: rebase onto origin/%s", PR_CREATION_LABEL, base)
        head_before = get_latest_commit_sha(project_dir)
        outcome = _attempt_rebase_and_push(project_dir)
        if not outcome.ok:
            level = logging.WARNING if outcome.reason in WARN_REASONS else OUTPUT
            logger.log(
                level,
                "%s; continuing without rebase",
                rebase_outcome_line(outcome, branch, "Before PR creation: "),
            )
        if outcome.reason == "push_failed" and head_before:
            # Undo the unpushed rebase so the later plain push fast-forwards.
            _reset_hard(project_dir, head_before)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.warning("Rebase before PR failed (non-blocking): %s", e)
