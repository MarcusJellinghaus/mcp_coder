"""The create_pr workflow scripts and their entry point.

Phase A opens the PR (prerequisites, rebase, summary, cleanup, PR creation)
or resumes when the branch already has an open PR. Phase B checks
mergeability, waits for CI and ends with the auto-merge (the shared merge
check, review state included) or the final label. Each phase is a
separate runtime call with its own definition, so a crash in phase B, where
the PR already exists, sets ``pr_created`` instead of ``pr_creating_failed``.
"""

import logging
import time
from dataclasses import replace
from functools import partial
from pathlib import Path

from mcp_coder.workflow_steps.branch import head_sha, refresh_if_head_moved
from mcp_coder.workflow_utils.runtime import (
    RunContext,
    run_workflow,
    run_workflow_result,
)
from mcp_coder.workflows.create_pr.definition import PHASE_A, PHASE_B, PhaseAResult
from mcp_coder.workflows.create_pr.post_creation import (
    apply_outcome_label,
    auto_merge_verified,
    check_mergeability_and_ci,
    conflict_not_handed_over,
    log_completed,
    log_label_not_updated,
    skip_auto_merge,
    start_post_creation,
)
from mcp_coder.workflows.create_pr.steps import (
    assign_pr,
    cleanup_commit_push,
    generate_summary,
    has_pr_info,
    issue_from_pr,
    linked_issue,
    log_resume,
    open_pr_number,
    open_pull_request,
    rebase_if_behind,
    require_clean_tree,
    require_prerequisites,
)

logger = logging.getLogger(__name__)


def create_pr(run: RunContext, *, existing_pr: int | None) -> PhaseAResult:
    """Phase A: open the PR, or resume when it already exists.

    Args:
        run: The run context.
        existing_pr: Number of the branch's open PR, or ``None``.

    Returns:
        The issue phase B labels: the linked issue, else (with label updates)
        the issue the new PR closes.
    """
    if existing_pr is not None:
        log_resume(run, existing_pr)
        if has_pr_info(run):
            require_clean_tree(run)
            cleanup_commit_push(run)
        return PhaseAResult(run.issue_number)

    require_prerequisites(run)
    rebase_if_behind(run)
    title, body = generate_summary(run)
    cleanup_commit_push(run)
    pr_number = open_pull_request(run, title, body)
    assign_pr(run, pr_number)
    issue = run.issue_number
    if run.update_issue_labels and issue is None:
        issue = issue_from_pr(run, pr_number)
    return PhaseAResult(issue)


def post_creation_checks(run: RunContext) -> int:
    """Phase B: mergeability check, CI wait, then auto-merge or the final label.

    No fixing. If this phase pushed new commits (a rebase), the PR description
    is refreshed before any merge or label; the refresh never changes the
    outcome. With ``run.auto_merge`` and CI really green on HEAD, the
    auto-merge runs the shared merge check (alert gate, review state, head)
    and its outcome decides the final label.

    Args:
        run: The run context.

    Returns:
        Exit code: 1 on the auto-merge outcomes "pr_merge_conflict" /
        "merge_failed" and on an unreadable review state ("pr_created"), on
        "merge_conflict" with no label written, or when the label write
        fails, else 0.
    """
    branch = start_post_creation(run)
    if branch is None:
        return _finish(run, "pr_created")
    head_before = head_sha(run)
    label, verified_sha = check_mergeability_and_ci(run, branch)
    refresh_if_head_moved(run, branch, head_before)
    if run.auto_merge and label == "pr_created":
        if verified_sha:
            return auto_merge_verified(run, branch, verified_sha)
        skip_auto_merge(run)
    return _finish(run, label)


def _finish(run: RunContext, label: str) -> int:
    """Apply phase B's final label, or report why it is not written.

    Args:
        run: The run context.
        label: Final label ID: "merge_conflict", "failing_ci" or "pr_created".

    Returns:
        Exit code: the label write's, else 1 on "merge_conflict" (nothing
        hands the PR to fix-conflict), else 0.
    """
    if run.update_issue_labels and run.issue_number is not None:
        return apply_outcome_label(run, label)
    log_label_not_updated(run, label)
    if label == "merge_conflict":
        return conflict_not_handed_over(run)
    return log_completed(run, with_warnings=run.update_issue_labels)


def run_create_pr_workflow(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
    auto_merge: bool = False,
) -> int:
    """Create the PR and clean up the repository, then run the post-creation checks.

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
        decides: 1 on pr_merge_conflict (74) / merge_failed (99f) and on an
        unreadable review state (pr_created, 10).

    Note:
        Phase A runs under ``PHASE_A``: a failure is reported with
        ``pr_creating_failed`` / ``pr_creating_timeout`` / ``pr_creating_mcp``,
        a crash with ``pr_creating_failed``. Phase B always runs once the PR
        exists, also with ``update_issue_labels=False``; it runs under
        ``PHASE_B``, where a crash sets ``pr_created``.
    """
    logger.info("Starting create PR workflow...")
    logger.info("Using project directory: %s", project_dir)

    run = RunContext(
        project_dir=project_dir,
        issue_number=None,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        start_time=time.time(),
        definition=PHASE_A,
        auto_merge=auto_merge,
    )
    run = replace(run, issue_number=linked_issue(run))
    pr = open_pr_number(run)
    if pr is not None and update_issue_labels and run.issue_number is None:
        run = replace(run, issue_number=issue_from_pr(run, pr))

    rc, result = run_workflow_result(run, partial(create_pr, existing_pr=pr))
    if rc:
        return rc
    issue = (
        result.issue_number if isinstance(result, PhaseAResult) else run.issue_number
    )
    return run_workflow(
        replace(run, definition=PHASE_B, issue_number=issue), post_creation_checks
    )
