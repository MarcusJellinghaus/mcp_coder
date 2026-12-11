"""End of an auto-merge: final issue label, failure comment and exit code."""

import logging
from pathlib import Path

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.merge import MergeOutcome
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    build_failure_comment,
    log_failure_banner,
    post_issue_comment,
)
from mcp_coder.workflow_utils.github_target import Target
from mcp_coder.workflow_utils.label_transitions import apply_final_label

logger = logging.getLogger(__name__)

__all__ = ["finish_auto_merge", "finish_merge_outcome"]

_EXIT_1_LABELS = frozenset({"pr_merge_conflict", "merge_failed"})


def finish_merge_outcome(
    target: Target,
    outcome: MergeOutcome,
    *,
    from_label_id: str,
    issue_number: int | None,
    update_issue_labels: bool,
    post_issue_comments: bool,
) -> tuple[int, bool]:
    """Write the outcome's label and failure comment; return (rc, label_written).

    The label is written before the comment; the comment is best-effort.

    Args:
        target: Project directory or GitHub repo URL.
        outcome: Result of :func:`run_auto_merge`.
        from_label_id: Internal id of the workflow's busy label.
        issue_number: Issue whose label is written; None skips the label
            write and the comment.
        update_issue_labels: Whether to write the final label.
        post_issue_comments: Whether to post the failure comment.

    Returns:
        ``rc``: 1 when the label write failed or the outcome is
        ``pr_merge_conflict`` / ``merge_failed``, otherwise 0;
        ``label_written``: True only when the label write succeeded.
    """
    rc = 0
    label_written = False
    if update_issue_labels:
        if issue_number is None:
            logger.warning("Skipping label update: branch not linked to an issue")
        else:
            rc = apply_final_label(
                target, from_label_id, outcome.label_id, issue_number
            )
            label_written = rc == 0
    if outcome.comment_fields and post_issue_comments and issue_number is not None:
        body = build_failure_comment(
            target,
            title="Auto-merge",
            kind="Failed",
            fields=outcome.comment_fields,
        )
        post_issue_comment(target, issue_number, body)
    logger.log(OUTPUT, "Auto-merge outcome: %s", outcome.label_id)
    return rc or (1 if outcome.label_id in _EXIT_1_LABELS else 0), label_written


def finish_auto_merge(
    project_dir: Path,
    outcome: MergeOutcome,
    *,
    from_label_id: str,
    issue_number: int | None,
    update_issue_labels: bool,
    post_issue_comments: bool,
) -> int:
    """Apply the outcome's label, post its failure comment, map the exit code.

    For ``pr_merge_conflict`` / ``merge_failed`` the WORKFLOW FAILED banner is
    logged first, before the label write and regardless of the label and
    comment settings. The label is written before the comment; the comment is
    best-effort.

    Args:
        project_dir: Path to the project directory.
        outcome: Result of :func:`run_auto_merge`.
        from_label_id: Internal id of the workflow's busy label.
        issue_number: Issue whose label is written; None skips the label
            write and the comment.
        update_issue_labels: Whether to write the final label.
        post_issue_comments: Whether to post the failure comment.

    Returns:
        1 when the label write failed or the outcome is ``pr_merge_conflict``
        / ``merge_failed``; otherwise 0.
    """
    if outcome.label_id in _EXIT_1_LABELS:
        fields = dict(outcome.comment_fields)
        log_failure_banner(
            WorkflowFailure(
                category=outcome.label_id,
                stage=fields.get("Stage") or "Auto-merge",
                message=fields.get("Error") or fields.get("Reason") or outcome.label_id,
            )
        )
    return finish_merge_outcome(
        project_dir,
        outcome,
        from_label_id=from_label_id,
        issue_number=issue_number,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )[0]
