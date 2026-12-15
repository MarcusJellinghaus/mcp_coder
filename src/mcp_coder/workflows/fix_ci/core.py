"""The fix_ci workflow script and its entry point.

Reuses the CI auto-fix loop (``check_and_fix_ci``) to try to fix a PR's
failing CI, dispatched from ``status-82:fixing-ci`` via the ``fix-ci`` CLI
verb. The script holds step order and business decisions only; its steps do
the work and the workflow runtime reports the outcome.
"""

import logging
import time
from pathlib import Path

from mcp_coder.workflow_steps.branch import (
    current_branch,
    head_sha,
    refresh_if_head_moved,
)
from mcp_coder.workflow_steps.commit import require_formatter_config
from mcp_coder.workflow_steps.merge_finish import auto_merge_after_fix
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext, run_workflow

from .definition import FIX_CI
from .steps import fix_ci_until_green

logger = logging.getLogger(__name__)


def fix_ci(run: RunContext) -> int | None:
    """Fix the failing CI of the checked-out PR branch.

    Args:
        run: The run context.

    Returns:
        ``1`` when the branch cannot be determined, the auto-merge exit code
        with ``run.auto_merge``, else ``None`` (success).

    Raises:
        WorkflowAbort: From the step that failed, or ``ci_fix_exhausted`` when
            CI stays red after the maximum fix attempts.
    """
    # Formatter pre-flight: an unresolvable formatter would only surface after
    # an LLM fix attempt, at the formatting call in check_and_fix_ci.
    require_formatter_config(run, reason="general", stage="Formatter configuration")
    branch = current_branch(run)
    if branch is None:
        return 1
    head_before = head_sha(run)
    # Raises the branch-moved abort itself: no refresh for an unpushed commit.
    green, llm_abort = fix_ci_until_green(run, branch)
    # Runs while the issue is still at fixing_ci.
    refresh_if_head_moved(run, branch, head_before)
    if llm_abort:
        raise llm_abort
    if not green:
        raise WorkflowAbort(
            "ci_fix_exhausted",
            "CI pipeline fix",
            "CI check failed after maximum fix attempts",
        )
    if run.auto_merge:
        return auto_merge_after_fix(run, branch)
    return None


def run_fix_ci_workflow(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
    auto_merge: bool = False,
) -> int:
    """Run the CI auto-fix loop for status-82:fixing-ci.

    With ``auto_merge``, a passing CI hands over to the auto-merge helper.

    Returns:
        0 on CI passing, 1 on any handled or netted failure. With
        ``auto_merge``, a passing CI's exit code follows the merge outcome.
    """
    run = RunContext(
        project_dir=project_dir,
        issue_number=None,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        start_time=time.time(),
        definition=FIX_CI,
        auto_merge=auto_merge,
    )
    return run_workflow(run, fix_ci)
