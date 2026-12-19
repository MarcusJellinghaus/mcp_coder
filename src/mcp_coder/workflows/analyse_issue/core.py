"""The analyse-issue workflow script and its entry point.

The script holds step order and business decisions only; its steps
(:mod:`.steps`, :mod:`.finish`) do the work and the workflow runtime reports
an abort. The issue is claimed before ``run_workflow``: a refused start exits
with 1 and changes nothing on the issue.
"""

import logging
import time
from functools import partial
from pathlib import Path

from mcp_coder.workflow_utils.runtime import RunContext, run_workflow

from .approval import check_approval
from .body import open_question_count, run_kind
from .comments import RunSummary, find_last_read, last_read, new_answers, unread
from .definition import ANALYSE_ISSUE, ANALYSE_ISSUE_AUTO, SUCCESS_LABEL_ID
from .finish import (
    WriteOutcome,
    finish,
    post_rerun_notice,
    post_summary,
    write_body,
)
from .steps import (
    IssueData,
    Snapshot,
    analyse_with_llm,
    build_body,
    checkout_snapshot,
    claim_issue,
    read_comments,
    read_linked_issues,
    require_known_layout,
    require_trusted_body,
    require_valid_base_branch,
    token_user,
    trusted_logins,
)

__all__ = ["analyse_issue", "run_analyse_issue_workflow"]

logger = logging.getLogger(__name__)


def _fully_read(snapshot: Snapshot) -> bool:
    """Return True when branch, HEAD and status were all read."""
    return None not in (snapshot.branch, snapshot.head, snapshot.status)


def _checkout_changed(before: Snapshot, after: Snapshot) -> bool:
    """Return True when the checkout changed or a part could not be read."""
    return before != after or not (_fully_read(before) and _fully_read(after))


def _other_base_branch(issue: IssueData, before: Snapshot) -> str | None:
    """Return the issue's base branch when it differs from the checkout."""
    base_branch = issue.get("base_branch")
    if base_branch and base_branch != before.branch:
        return base_branch
    return None


def analyse_issue(run: RunContext, *, start: IssueData) -> int:
    """Analyse the claimed issue, rewrite its body and hand it back.

    In auto mode (``run.definition`` is ``ANALYSE_ISSUE_AUTO``) the approval
    is checked after the write and before the summary, so the summary names
    the outcome and the final label is set last.

    Args:
        run: The run context.
        start: The issue as read when it was claimed.

    Returns:
        0 when the issue was closed or moved on during the run; otherwise the
        exit code of :func:`finish`.

    Raises:
        WorkflowAbort: From the step that failed.
    """  # noqa: DOC502 - raised by the steps
    require_trusted_body(run, start)
    require_valid_base_branch(run, start)
    comments = read_comments(run)
    has_summary, last_id = find_last_read(comments, token_user(run))
    kind = run_kind(start["body"], has_summary)
    require_known_layout(run, kind)
    trusted = trusted_logins(run)
    answers = new_answers(comments, last_id, trusted)
    linked = read_linked_issues(run, start)

    before = checkout_snapshot(run)
    result = analyse_with_llm(run, start, kind, answers, linked)
    after = checkout_snapshot(run)

    outcome, written = write_body(
        run, start, build_body(run, start, kind, result.draft)
    )
    if outcome is WriteOutcome.CLOSED_OR_MOVED:
        return 0
    if outcome is WriteOutcome.BODY_CHANGED:
        post_rerun_notice(run)
        return finish(run, SUCCESS_LABEL_ID)

    checkout_changed = _checkout_changed(before, after)
    other = _other_base_branch(start, before)
    label_id: str | None = SUCCESS_LABEL_ID
    line: str | None = None
    if run.definition is ANALYSE_ISSUE_AUTO:
        label_id, line = check_approval(
            run,
            start=start,
            written=written,
            answers=answers,
            last_read_id=last_id,
            trusted=trusted,
            result=result,
            checkout_changed=checkout_changed,
            other_base_branch=other is not None,
        )

    post_summary(
        run,
        RunSummary(
            answer_urls=[answer["url"] for answer in answers],
            comments_read=len(unread(comments, last_id)),
            last_read_id=last_read(comments),
            open_questions=open_question_count(result.draft),
            questions_left_out=result.questions_left_out,
            unreadable_links=list(linked.unreadable),
            unlisted_links=list(linked.unlisted),
            blockers_unreadable=linked.blockers_unreadable,
            checkout_changed=checkout_changed,
            other_base_branch=other,
            approval_line=line,
        ),
    )
    return 0 if label_id is None else finish(run, label_id)


def run_analyse_issue_workflow(
    issue_number: int,
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    auto_approve: bool = False,
) -> int:
    """Analyse a GitHub issue and rewrite its body.

    Labels and comments are always on: the CLI refuses to start unless the
    repo config switches both on.

    Args:
        issue_number: GitHub issue to analyse.
        project_dir: Path to the project directory.
        provider: LLM provider (e.g. ``"claude"``).
        mcp_config: Optional path to the MCP configuration file.
        settings_file: Optional path to the LLM settings file.
        auto_approve: Run in auto-approve mode, under its own busy label.

    Returns:
        Exit code: 0 on success, 1 for a refused start or an abort.
    """
    start_time = time.time()
    logger.info("Starting issue analysis for issue #%d", issue_number)

    definition = ANALYSE_ISSUE_AUTO if auto_approve else ANALYSE_ISSUE
    start = claim_issue(project_dir, issue_number, definition.busy_label_id)
    if start is None:
        return 1

    run = RunContext(
        project_dir=project_dir,
        issue_number=issue_number,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        update_issue_labels=True,
        post_issue_comments=True,
        start_time=start_time,
        definition=definition,
    )
    return run_workflow(run, partial(analyse_issue, start=start))
