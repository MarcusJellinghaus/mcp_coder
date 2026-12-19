"""End sequence of the analyse-issue workflow: write, comments, final label.

The body is written only when the issue is still open, still at the busy
label, unchanged since the run read it and still from a trusted author. After
the write the issue is read again and compared, so a silent write failure
never passes for success. Failure messages are fixed texts: neither exception
text nor issue text reaches a failure comment.
"""

import logging
from enum import Enum

from mcp_coder.mcp_workspace_github import (
    BodyTrust,
    GitHubRateLimitError,
    IssueData,
    IssueManager,
)
from mcp_coder.utils.fs import normalize_line_endings
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.issue_trust import evaluate_body_trust
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.runtime import RunContext

from .comments import RunSummary, rerun_comment, summary_comment
from .definition import SUCCESS_LABEL_ID, busy_label_name

__all__ = [
    "AFTER_WRITE_MESSAGE",
    "WriteOutcome",
    "finish",
    "post_rerun_notice",
    "post_summary",
    "write_body",
]

logger = logging.getLogger(__name__)

WRITE_STAGE = "Write body"
READ_MESSAGE = "Could not read the issue before writing"
TRUST_MESSAGE = "The issue body is not from a trusted author; nothing was rewritten"
AFTER_WRITE_MESSAGE = (
    "The issue body may already be updated; check it before running again"
)
SUMMARY_MESSAGE = "The body was updated but the summary comment could not be posted"


class WriteOutcome(Enum):
    """Result of :func:`write_body`; drives the script's end branches."""

    WRITTEN = "written"
    BODY_CHANGED = "body_changed"
    CLOSED_OR_MOVED = "closed_or_moved"


def _number(run: RunContext) -> int:
    """Return the run's issue number.

    Raises:
        WorkflowAbort: If the run has no issue number.
    """
    if run.issue_number is None:
        raise WorkflowAbort("general", "Setup", "No issue number was given")
    return run.issue_number


def write_body(
    run: RunContext, start: IssueData, new_body: str
) -> tuple[WriteOutcome, IssueData]:
    """Write ``new_body`` when the issue is unchanged since ``start``.

    Args:
        run: The run context.
        start: The issue as read at the start of the run.
        new_body: The complete body to write.

    Returns:
        The outcome and the issue as last read: the read-back after a
        verified write (:attr:`WriteOutcome.WRITTEN`), else the read before
        writing. The outcome is :attr:`WriteOutcome.CLOSED_OR_MOVED` when the
        issue is closed or no longer busy, :attr:`WriteOutcome.BODY_CHANGED`
        when its body changed (raw comparison), else
        :attr:`WriteOutcome.WRITTEN`.

    Raises:
        WorkflowAbort: If a read fails, the body is no longer trusted, or the
            write could not be verified.
    """
    number = _number(run)
    try:
        manager = IssueManager(run.project_dir)
        fresh = manager.get_issue_or_raise(number)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise WorkflowAbort("general", WRITE_STAGE, READ_MESSAGE) from exc

    busy_name = busy_label_name(run.definition.busy_label_id)
    if fresh["state"] != "open" or busy_name not in fresh["labels"]:
        logger.log(OUTPUT, "Issue #%d was closed or moved on; nothing written", number)
        return WriteOutcome.CLOSED_OR_MOVED, fresh
    if fresh["body"] != start["body"]:
        logger.log(OUTPUT, "Issue #%d: the body changed during the run", number)
        return WriteOutcome.BODY_CHANGED, fresh

    try:
        trust = evaluate_body_trust(manager, fresh)
    except GitHubRateLimitError as exc:
        raise WorkflowAbort("general", WRITE_STAGE, TRUST_MESSAGE) from exc
    if trust.status is not BodyTrust.TRUSTED:
        raise WorkflowAbort("general", WRITE_STAGE, TRUST_MESSAGE)

    try:
        manager.edit_issue(number, body=new_body)
        check = manager.get_issue_or_raise(number)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise WorkflowAbort("general", WRITE_STAGE, AFTER_WRITE_MESSAGE) from exc
    if normalize_line_endings(check["body"]) != normalize_line_endings(new_body):
        logger.error("Issue #%d: the body read back differs from the write", number)
        raise WorkflowAbort("general", WRITE_STAGE, AFTER_WRITE_MESSAGE)

    logger.log(OUTPUT, "Issue #%d: body written", number)
    return WriteOutcome.WRITTEN, check


def post_summary(run: RunContext, summary: RunSummary) -> None:
    """Post the summary comment.

    Raises:
        WorkflowAbort: If the comment could not be posted.
    """
    number = _number(run)
    try:
        comment = IssueManager(run.project_dir).add_comment(
            number, summary_comment(summary)
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise WorkflowAbort("general", "Summary comment", SUMMARY_MESSAGE) from exc
    if not comment.get("id"):
        raise WorkflowAbort("general", "Summary comment", SUMMARY_MESSAGE)
    logger.log(OUTPUT, "Issue #%d: summary comment posted", number)


def post_rerun_notice(run: RunContext) -> None:
    """Post the "please run again" comment; a failure is only logged."""
    number = run.issue_number
    if number is None:
        logger.warning("No issue number; the rerun notice was not posted")
        return
    try:
        comment = IssueManager(run.project_dir).add_comment(
            number, rerun_comment(number)
        )
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Issue #%d: the rerun notice could not be posted", number)
        return
    if not comment.get("id"):
        logger.warning("Issue #%d: the rerun notice could not be posted", number)
        return
    logger.log(OUTPUT, "Issue #%d: rerun notice posted", number)


def finish(run: RunContext, label_id: str = SUCCESS_LABEL_ID) -> int:
    """Replace the run's busy label with ``label_id``.

    Args:
        run: The run context.
        label_id: Internal ID of the final label; the success label
            (back to the user) by default.

    Returns:
        0 when the label was set, 1 when both attempts failed.
    """
    return apply_final_label(
        run.project_dir,
        run.definition.busy_label_id,
        label_id,
        run.issue_number,
    )
