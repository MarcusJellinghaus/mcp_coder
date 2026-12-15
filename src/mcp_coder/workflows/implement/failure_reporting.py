"""Failure reporting helpers for the implement workflow.

Builds GitHub failure comments via the shared builder and coordinates label
updates / comment posting when the implement workflow fails. Failure *reasons*
are plain strings mapped to stage-specific label IDs via
:data:`~mcp_coder.workflows.implement.definition.FAILURE_LABELS`; the
deliberate failure path is :func:`_fail`, while the net (SIGTERM / unexpected
exit) path is handled by
:func:`mcp_coder.workflow_utils.failure_handling.run_guarded`.
"""

import time
from dataclasses import dataclass
from pathlib import Path

from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    build_failure_comment,
    handle_workflow_failure,
)

from .definition import FAILURE_LABELS, comment_parts


@dataclass
class Progress:
    """Mutable per-run task counter (completed this run, round-cap total).

    Attributes:
        completed: Number of tasks completed so far.
        total: Total number of tasks discovered for this run.
    """

    completed: int = 0
    total: int = 0


def _fail(
    project_dir: Path,
    reason: str,
    *,
    stage: str,
    message: str,
    start_time: float,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
    next_step: str | None = None,
    work_saved: str | None = None,
) -> int:
    """Handle a deliberate implement failure: build comment, set label, log.

    Maps ``reason`` to its stage-specific label via ``FAILURE_LABELS``,
    builds the failure comment from the tracker progress and elapsed time, and
    delegates to the shared :func:`handle_workflow_failure`.

    Args:
        project_dir: Path to the project git repository.
        reason: Failure reason string (key of ``FAILURE_LABELS``).
        stage: Workflow stage where the failure occurred.
        message: Human-readable error description.
        start_time: Workflow start timestamp; elapsed is derived from it.
        update_issue_labels: Whether to attempt a label transition.
        post_issue_comments: Whether to post a failure comment.
        next_step: Recovery instructions for the comment; omitted when None.
        work_saved: What the rescue commit saved; omitted when None.

    Returns:
        Always ``1`` (a deliberate, terminal failure exit code).
    """
    elapsed = time.time() - start_time
    fields, extra = comment_parts(reason, project_dir)
    comment_body = build_failure_comment(
        project_dir,
        title="Implementation",
        kind="Failed",
        fields=[
            ("Stage", stage),
            ("Error", message),
            ("Work saved", work_saved),
            ("Next step", next_step),
            *fields,
        ],
        elapsed=elapsed,
        extra_section=extra,
    )
    category = FAILURE_LABELS.get(reason, FAILURE_LABELS["general"])
    handle_workflow_failure(
        failure=WorkflowFailure(
            category=category,
            stage=stage,
            message=message,
            elapsed_time=elapsed,
        ),
        comment_body=comment_body,
        project_dir=project_dir,
        from_label_id="implementing",
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )
    return 1
