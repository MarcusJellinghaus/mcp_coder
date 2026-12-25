"""The fix_conflict workflow script and its entry point.

Rebases the current branch onto its base - git-only first, then the LLM
rebase on conflict / rebase_failed - polls the resulting PR's
``mergeable_state`` until it settles, and transitions the workflow label
accordingly. Runs inside the Jenkins job's own checkout, dispatched from
``status-71:merge-conflict`` via the ``fix-conflict`` CLI verb. The script
holds step order and business decisions only; its steps do the work and the
workflow runtime reports the outcome.
"""

import logging
import time
from pathlib import Path

from mcp_coder.workflow_steps.branch import current_branch
from mcp_coder.workflow_steps.merge_finish import auto_merge_after_fix
from mcp_coder.workflow_utils.runtime import RunContext, run_workflow

from .definition import FIX_CONFLICT
from .steps import (
    end_as_merged,
    head_sha,
    log_end_line,
    log_merge_state_unknown,
    log_second_round,
    merge_verdict,
    notify_branch_moved,
    rebase_onto_base,
    verdict_abort,
)

logger = logging.getLogger(__name__)


def fix_conflict(run: RunContext) -> int | None:
    """Rebase the checked-out PR branch and judge the PR's merge state.

    When the rebase was ``ok`` but the PR is still ``dirty``, the base branch
    moved during the run: one second rebase round runs and is judged again.
    Everything after the verdict uses the last round's outcome. When no open
    PR exists but a merged PR has one of the run's HEAD SHAs (or
    ``origin/<branch>``) as head, the run ends as merged, without auto-merge.

    Args:
        run: The run context.

    Returns:
        ``1`` when the branch cannot be determined, the ``merged`` label's
        exit code for an already merged PR, the auto-merge exit code with
        ``run.auto_merge``, else ``None`` (success).

    Raises:
        WorkflowAbort: The merge-conflict verdict when the PR is still
            conflicting, has no open PR, or its state is unknown after a
            failed rebase.
    """  # noqa: DOC501, DOC502 - verdict_abort builds the WorkflowAbort
    branch = current_branch(run)
    if branch is None:
        return 1
    shas = [head_sha(run)]
    outcome = rebase_onto_base(run)
    shas.append(head_sha(run))
    state, verdict, merged_pr = merge_verdict(
        run, branch, outcome, shas, retry=outcome.ok
    )
    if outcome.ok and state == "dirty":
        log_second_round(run)
        outcome = rebase_onto_base(run)
        shas.append(head_sha(run))
        state, verdict, merged_pr = merge_verdict(run, branch, outcome, shas)
    if merged_pr:
        return end_as_merged(run, branch, merged_pr)
    if verdict:
        raise verdict_abort(verdict, outcome, branch)
    if outcome.reason == "branch_moved":
        notify_branch_moved(run, branch, outcome)
    if state == "unknown":
        log_merge_state_unknown(run)
    log_end_line(run, outcome, branch)
    if run.auto_merge:
        return auto_merge_after_fix(run, branch)
    return None


def run_fix_conflict_workflow(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_override: str | None = None,
    auto_merge: bool = False,
) -> int:
    """Rebase the current branch and resolve the merge-conflict escalation.

    A PR still ``dirty`` after an ok rebase and push gets one second rebase
    round (the base branch moved during the run); the verdict follows the
    last round.

    With ``auto_merge``, a resolved conflict hands over to the auto-merge
    helper instead of returning to status-10; its CI poll waits for CI on
    the rebased HEAD before merging.

    No open PR but a merged PR with one of the run's HEAD SHAs (or
    ``origin/<branch>``) as head → status-99:merged, without auto-merge.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider for the fallback rebase session
        mcp_config: MCP config path for the fallback rebase session
        settings_override: Already-resolved settings path; None uses the
            least-privilege rebase settings.
        auto_merge: Hand a resolved conflict over to the auto-merge helper.

    Returns:
        0 on status-10: a settled non-dirty state, or "unknown" after a
        successful rebase. 0 on status-99 for an already merged PR (also
        when the branch has no issue number, then without a label).
        1 on status-74 ("dirty" after the last round, no open or merged
        PR, or "unknown" after a failed rebase; posted with a comment),
        when the current branch cannot be determined, when the final
        label could not be applied after one retry, or on a netted
        crash - the Jenkins shell template's watchdog line is a further
        safety net for a silent crash, this is just the reported exit code.
        With ``auto_merge``, a resolved conflict's exit code follows the
        merge outcome: 0 on merged / pr_created / failing_ci, 1 on
        pr_merge_conflict / merge_failed or a failed label write.
    """
    run = RunContext(
        project_dir=project_dir,
        issue_number=None,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_override,
        update_issue_labels=True,
        post_issue_comments=True,
        start_time=time.time(),
        definition=FIX_CONFLICT,
        auto_merge=auto_merge,
    )
    return run_workflow(run, fix_conflict)
