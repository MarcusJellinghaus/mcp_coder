"""Shared branch steps: current branch, HEAD and the PR description refresh.

Steps for workflows run by :func:`~mcp_coder.workflow_utils.runtime.run_workflow`;
they take the run context and never raise ``WorkflowAbort``.
"""

import logging

from mcp_coder.mcp_workspace_git import get_current_branch_name, get_latest_commit_sha
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.pr_description import refresh_pr_description
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.runtime import RunContext

logger = logging.getLogger(__name__)

__all__ = ["current_branch", "head_sha", "refresh_if_head_moved"]


def current_branch(run: RunContext) -> str | None:
    """Return the checked-out branch, inside the ``branch_lookup`` phase.

    The phase ends with ``error`` when no branch is found; the ERROR line is
    logged after the phase end line.

    Args:
        run: The run context; only its project directory is used.

    Returns:
        The branch name, or ``None`` when it cannot be determined.
    """
    with log_phase("branch_lookup") as phase:
        branch = get_current_branch_name(run.project_dir)
        if branch is None:
            phase.fail()
    if branch is None:
        logger.error("Could not determine current branch")
    return branch


def head_sha(run: RunContext) -> str | None:
    """Return the SHA of the local HEAD commit.

    Args:
        run: The run context; only its project directory is used.

    Returns:
        The HEAD commit SHA, or ``None`` when it cannot be read.
    """
    return get_latest_commit_sha(run.project_dir)


def refresh_if_head_moved(
    run: RunContext, branch: str, head_before: str | None
) -> None:
    """Refresh the PR description when HEAD moved since ``head_before``.

    A moved HEAD means the run pushed commits. Never raises: the refresh is
    best-effort.

    Args:
        run: The run context.
        branch: The PR's head branch.
        head_before: HEAD SHA taken before the commits could be pushed.
    """
    if get_latest_commit_sha(run.project_dir) == head_before:
        return
    logger.log(OUTPUT, "New commits were pushed; refreshing PR description")
    refresh_pr_description(
        run.project_dir, branch, run.provider, run.mcp_config, run.settings_file
    )
