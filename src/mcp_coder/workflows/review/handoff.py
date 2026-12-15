"""Terminal-routing helpers for the shared review engine.

This module owns the *terminal* paths of the review loop — the points where a
run stops and hands control back to labels / comments / a human. Step 4
relocates the two existing terminal helpers here verbatim (:func:`_set_label`
and :func:`_fail`); Step 6 adds the round-log flush and needs-human routing
helpers alongside them.
"""

import logging
import time
from pathlib import Path

from mcp_coder.llm.error_summary import comment_safe
from mcp_coder.mcp_workspace_git import (
    commit_all_changes,
    commit_paths,
    stage_specific_files,
    unstage_paths,
)
from mcp_coder.mcp_workspace_github import IssueManager
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.commit import (
    BRANCH_MOVED_NEXT_STEP,
    PUSH_REJECTED_ERROR,
    format_best_effort,
    push_changes,
)
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP as REBASE_BRANCH_MOVED_NEXT_STEP,
)
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_REASON,
    RebaseOutcome,
)
from mcp_coder.workflow_utils.failure_handling import (
    CommentField,
    WorkflowAbort,
    WorkflowFailure,
    build_failure_comment,
    exception_summary,
    format_elapsed_time,
    handle_workflow_failure,
)
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.phase_log import log_phase

from .config import ReviewConfig
from .verdict import Verdict

logger = logging.getLogger(__name__)

# Message of the implementation lane's whole-tree commit before the dismiss
# round's CI gate.
FORMAT_BEFORE_GATE_MESSAGE = "style: format before the CI gate"

# reason -> (Category display, Error sentence used when `details` is None)
_FAIL_REASONS: dict[str, tuple[str, str]] = {
    "general": (
        "General",
        "The review stopped on an unrecoverable error; check the job log",
    ),
    "timeout": ("Llm Timeout", "An LLM call timed out"),
    "mcp_unavailable": ("Mcp Unavailable", "The MCP servers were unavailable"),
    "auth": ("Auth", "An LLM call failed to authenticate"),
    "ci": ("CI failed", "CI is still red after the review"),
    "tasks": ("Open tasks", "The task tracker still has unchecked tasks"),
    "ci_unknown": ("CI not proven green", "CI could not be proven green"),
    "commit-failed": ("Commit failed", "Committing the review fixes failed"),
    "push-failed": ("Push failed", "Pushing the review fixes failed"),
    "branch_moved": ("Branch moved", PUSH_REJECTED_ERROR),
}

# reason -> (Category, Reason, Next step)
_REBASE_HANDOFF: dict[str, tuple[str, str, str]] = {
    "dirty_tree": (
        "Uncommitted changes",
        "Rebase not attempted: the working tree has staged or modified tracked files",
        "Commit or discard the listed files, then re-run the review",
    ),
    "no_base": (
        "Base branch not detected",
        "Rebase not attempted: no base branch could be detected",
        "Add a `### Base Branch` section to the issue (only honoured when the "
        "issue body is trusted — see docs/repository-setup/github.md), then re-run",
    ),
    "base_missing": (
        "Base branch missing on origin",
        "Rebase not attempted: the base branch does not exist on origin",
        "Push or restore the base branch, or fix `### Base Branch`, then re-run",
    ),
    "conflict": (
        "Rebase conflict",
        "Rebase onto the base branch stopped on a conflict",
        "`/rebase`, then re-run the review",
    ),
    "rebase_failed": (
        "Rebase failed",
        "Rebase onto the base branch failed and was not classified as a conflict",
        "`/rebase` (may be a conflict that only appears while replaying "
        "commits); check the job log",
    ),
    "branch_moved": (
        "Branch moved",
        BRANCH_MOVED_REASON,
        REBASE_BRANCH_MOVED_NEXT_STEP,
    ),
    "push_failed": (
        "Rebase not pushed",
        "Rebase was not pushed",
        "Check the job log and `origin/<branch>`, update or discard the local "
        "checkout, then re-run",
    ),
}


def _set_label(
    config: ReviewConfig,
    project_dir: Path,
    to_label_id: str,
    update_issue_labels: bool,
) -> int:
    """Apply the final label transition from the busy label, if gating allows.

    Mirrors ``implement/core.py``: gated on ``update_issue_labels`` and applied
    via ``apply_final_label`` (one retry, never raises).

    Args:
        config: The review workflow config (provides ``busy_label_id``).
        project_dir: Repository root.
        to_label_id: Terminal label id to transition to.
        update_issue_labels: When False, this is a no-op.

    Returns:
        0 when applied or skipped, 1 if the label could not be applied.
    """
    if not update_issue_labels:
        return 0
    return apply_final_label(project_dir, config.busy_label_id, to_label_id)


def _fail(
    config: ReviewConfig,
    project_dir: Path,
    reason: str,
    *,
    update_issue_labels: bool,
    post_issue_comments: bool,
    round_number: int | None = None,
    verdict: Verdict | None = None,
    elapsed: float | None = None,
    details: str | None = None,
    exc: BaseException | None = None,
) -> int:
    """Route a terminal error through the shared failure handler; return ``1``.

    Posts a structured ``## ❌ <Lane> Failed`` comment built by
    :func:`build_failure_comment`: Category and the default Error sentence come
    from ``_FAIL_REASONS`` (unknown reasons fall back to ``general``), Stage
    names the lane plus the round when given, and Verdict / Elapsed are added
    when supplied. ``branch_moved`` also adds a Next step with the recovery.

    Args:
        config: The review workflow config (provides busy + failure labels).
        project_dir: Repository root.
        reason: Failure reason key into ``config.failure_labels``.
        update_issue_labels: Whether to apply the failure label transition.
        post_issue_comments: Whether to post a failure comment on the issue.
        round_number: Current review round, added to Stage when given.
        verdict: Most recent verdict, whose ``decision`` is the Verdict field.
        elapsed: Elapsed seconds since the run started, rendered when given.
        details: Human-readable cause; replaces the reason's default Error
            sentence when given.
        exc: The exception that stopped the run. When given it is logged with
            its traceback, its summary is appended to the banner message, and
            its comment-safe summary replaces the default Error sentence unless
            ``details`` is given.

    Returns:
        Always ``1``.
    """
    label = config.failure_labels.get(reason, config.failure_labels["general"])
    message = f"{config.name} review failed: {reason}"
    summary = exception_summary(exc) if exc is not None else None
    if summary is not None:
        logger.error("%s: %s", message, summary, exc_info=exc)
        message = f"{message}: {summary}"
    failure = WorkflowFailure(
        category=label,
        stage="Review",
        message=message,
        elapsed_time=elapsed,
    )
    category, sentence = _FAIL_REASONS.get(reason, _FAIL_REASONS["general"])
    error_text = details or (comment_safe(summary) if summary is not None else sentence)
    stage = (
        f"{config.display_name}, round {round_number}"
        if round_number is not None
        else config.display_name
    )
    next_step = (
        f"{BRANCH_MOVED_NEXT_STEP} Then set `status-17:code-review-bot`."
        if reason == "branch_moved"
        else None
    )
    comment_body = build_failure_comment(
        project_dir,
        title=config.display_name,
        kind="Failed",
        fields=[
            ("Category", category),
            ("Stage", stage),
            ("Error", error_text),
            ("Verdict", verdict.decision if verdict else None),
            ("Next step", next_step),
        ],
        elapsed=elapsed,
    )
    handle_workflow_failure(
        failure,
        comment_body,
        project_dir,
        from_label_id=config.busy_label_id,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )
    return 1


def review_abort(
    config: ReviewConfig,
    reason: str,
    *,
    round_number: int | None = None,
    verdict: Verdict | None = None,
    details: str | None = None,
    exc: BaseException | None = None,
) -> WorkflowAbort:
    """Build the :class:`WorkflowAbort` of a terminal review error.

    Reports nothing itself: the caller raises it and the runtime posts the
    ``## ❌ <Lane> Failed`` comment and applies the failure label. Category
    and the default Error sentence come from ``_FAIL_REASONS`` (unknown
    reasons fall back to ``general``), Stage names the lane plus the round
    when given, and Verdict is added when supplied. ``branch_moved`` adds a
    Next step with the recovery to the comment only, never to the banner.

    Args:
        config: The review workflow config (provides the lane name).
        reason: Failure reason key into ``config.failure_labels``.
        round_number: Current review round, added to Stage when given.
        verdict: Most recent verdict, whose ``decision`` is the Verdict field.
        details: Human-readable cause; replaces the reason's default Error
            sentence when given.
        exc: The exception that stopped the run. When given it is logged with
            its traceback, its summary is appended to the banner message, and
            its comment-safe summary replaces the default Error sentence unless
            ``details`` is given.

    Returns:
        The abort, with stage ``"Review"`` and the comment fields set.
    """
    message = f"{config.name} review failed: {reason}"
    summary = exception_summary(exc) if exc is not None else None
    if summary is not None:
        logger.error("%s: %s", message, summary, exc_info=exc)
        message = f"{message}: {summary}"
    category, sentence = _FAIL_REASONS.get(reason, _FAIL_REASONS["general"])
    error_text = details or (comment_safe(summary) if summary is not None else sentence)
    stage = (
        f"{config.display_name}, round {round_number}"
        if round_number is not None
        else config.display_name
    )
    next_step = (
        f"{BRANCH_MOVED_NEXT_STEP} Then set `status-17:code-review-bot`."
        if reason == "branch_moved"
        else None
    )
    return WorkflowAbort(
        reason,
        "Review",
        message,
        fields=(
            ("Category", category),
            ("Stage", stage),
            ("Error", error_text),
            ("Verdict", verdict.decision if verdict else None),
            ("Next step", next_step),
        ),
    )


def _unstage_path(only: Path, project_dir: Path) -> None:
    """Drop one path's index entry again after a failed flush; best-effort.

    A failed ``only=`` commit would otherwise leave the round log *staged*,
    which is strictly more blocking than the state the flush found: on a run's
    first flush the log is untracked, and ``git rebase`` tolerates untracked
    files, while ``_uncommitted_tracked_files`` refuses on a staged
    entry. So a failed flush would turn a rebase that would have succeeded into
    a needs-human handoff.

    ``unstage_paths`` restores that one index entry from HEAD and touches
    nothing else: a previously untracked log becomes untracked again, and a
    tracked-and-modified log keeps its working-tree modification (which blocks
    a rebase either way — the goal is only not to *add* blocking state). Other
    staged entries are left alone. A path outside ``project_dir`` is rejected
    by ``unstage_paths`` itself and only warned here.

    Args:
        only: The round-log path whose index entry should be restored.
        project_dir: Repository root; the unstage runs here.
    """
    result = unstage_paths([only], project_dir)
    if not result["success"]:
        logger.warning(
            "Could not unstage the round log %s after the failed commit: %s",
            only,
            (result["stderr"] or "").strip() or result["error"],
        )


def round_log_message(config: ReviewConfig, run_number: int, round_number: int) -> str:
    """Return the commit message of a round-log commit.

    Args:
        config: The review workflow config (provides the stage label).
        run_number: 1-based review run.
        round_number: Round whose log the commit lands.

    Returns:
        ``"<round label>: add review log"``.
    """
    return f"{config.round_label(run_number, round_number)}: add review log"


@log_phase("round_log_flush")
def _flush_round_log(
    project_dir: Path,
    message: str,
    *,
    only: Path | None = None,
    push: bool = True,
) -> None:
    """Commit (and usually push) an already-written round log; best-effort.

    The round body always *writes* its log to the working tree. Two kinds of
    caller land that entry in the *committed* review log: the ``_fail`` paths,
    which commit the whole tree and push; and the scoped callers — the top of
    the round loop and :func:`_route_to_human` — which commit that one file and
    nothing else (``only=``), the loop additionally without pushing
    (``push=False``) so the next round's rebase is not refused for unstaged
    changes. Neither re-writes the log — the caller wrote it first.

    The whole-tree flush formats the tree first (:func:`format_best_effort`,
    which never raises, so a formatter failure cannot skip the commit). The
    scoped flush does not format: the formatter cannot be limited to one path,
    and the unresolved-rebase handoff reaches it with a dirty tree.

    The push is skipped when the commit failed, when there was nothing to
    commit (``nothing_to_commit``, or ``commit_hash is None``), and whenever
    ``push=False``.

    A failed ``only=`` commit also has its index entry restored
    (:func:`_unstage_path`), so the failed flush leaves the tree no more
    blocking to the next rebase than it found it.

    Every git call reports failure by return value rather than by raising
    (``stage_specific_files``/``push_changes`` return ``bool``;
    ``commit_all_changes``/``commit_paths`` return a ``CommitResult``), so each
    falsy result is checked and warned. A broad ``try/except`` additionally
    swallows any unexpected raise so a broken-commit terminal path never
    recurses into a second failure.

    Args:
        project_dir: Repository root; git ops target this.
        message: Commit message for the round-log commit.
        only: When given, commit *only* this path — ``stage_specific_files``
            (a first flush finds the log untracked) plus ``commit_paths``
            instead of ``commit_all_changes``, so neither a dirty tree nor
            unrelated staged entries can ride along under ``message``. Those
            entries stay staged and uncommitted for
            ``_attempt_rebase_and_push``'s tripwire to name.
        push: When False, leave the commit local; the caller's own push carries
            it.
    """
    try:
        if only is not None:
            if not stage_specific_files([only], project_dir):
                logger.warning(
                    "Could not stage the round log %s - not committing", only
                )
                return
            result = commit_paths(message, [only], project_dir)
        else:
            format_best_effort(project_dir, "round-log commit")
            result = commit_all_changes(message, project_dir)
        if result["error_category"] == "nothing_to_commit":
            logger.debug("Round-log commit had nothing to commit")
            return
        if not result["success"]:
            logger.warning(
                "Round-log commit did not succeed: %s",
                result.get("error") or "unknown error",
            )
            if only is not None:
                # The log is staged but uncommitted, which blocks the next
                # round's rebase harder than the untracked file this started
                # from; see _unstage_path.
                _unstage_path(only, project_dir)
            return
        if result["commit_hash"] is None:
            logger.debug("Round-log commit had nothing to commit")
            return
        if not push:
            return
        if not push_changes(project_dir):
            logger.warning("Round-log push did not succeed")
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Round-log flush failed: %s", exc)


def _route_to_human(
    config: ReviewConfig,
    project_dir: Path,
    *,
    issue_number: int | None,
    update_issue_labels: bool,
    post_issue_comments: bool,
    log_path: Path | None,
    run_number: int,
    round_number: int,
    start_time: float,
    category: str | None = None,
    reason: str | None = None,
    rebase: RebaseOutcome | None = None,
) -> int:
    """Hand a converged-but-unresolved run off to a human; return ``0``.

    A needs-human terminal path (escalate verdict, unresolved rebase, or the
    rounds cap): flush the last round's log to the committed review log, log a
    ``REVIEW HANDED OFF`` warning banner, post a structured
    ``## ❌ <Lane> Handed Off`` comment (gated), then transition to the
    ``escalate_label_id`` recovery label. Unlike :func:`_fail`, this is **not**
    an error — it returns ``0`` and never touches a failure label.

    A rebase hand-off passes only ``rebase``; its reason selects Category,
    Reason and Next step from ``_REBASE_HANDOFF``, and the outcome adds the
    Base line, the ``LLM rebase`` line (when the LLM fallback left a
    ``llm_detail``) and the files involved.

    The flush is scoped to ``log_path``. The unresolved-rebase handoff is
    reached *because* the working tree was dirty, so committing the whole tree
    here would push exactly the dirt ``_attempt_rebase_and_push``'s tripwire
    refused to rebase over — repairing silently the condition it just named.

    Args:
        config: The review workflow config (provides ``escalate_label_id``).
        project_dir: Repository root.
        issue_number: Issue to comment on, or ``None`` to skip the comment.
        update_issue_labels: Whether to apply the escalate label transition.
        post_issue_comments: Whether to post the handoff comment.
        log_path: The round log to land, or ``None`` when no round wrote one
            (nothing is committed then). Required, so a new handoff site cannot
            fall back to committing the whole tree by omission.
        run_number: Review run, part of the round-log commit message.
        round_number: Round the run handed off in, shown in Stage and in the
            round-log commit message.
        start_time: ``time.time()`` at run start, for the Elapsed field.
        category: Category field for non-rebase hand-offs.
        reason: Reason field for non-rebase hand-offs.
        rebase: Outcome of the failed rebase gate; overrides ``category`` /
            ``reason`` when its reason is in ``_REBASE_HANDOFF``.

    Returns:
        ``0``, or ``1`` if the escalate label could not be applied.
    """
    if log_path is not None:
        _flush_round_log(
            project_dir,
            round_log_message(config, run_number, round_number),
            only=log_path,
        )
    next_step: str | None = None
    if rebase is not None and rebase.reason in _REBASE_HANDOFF:
        category, reason, next_step = _REBASE_HANDOFF[rebase.reason]
    fields: list[CommentField] = [
        ("Category", category),
        ("Stage", f"{config.display_name}, round {round_number}"),
        ("Reason", reason),
        ("Base", _base_value(rebase)),
        ("Next step", next_step),
        ("LLM rebase", rebase.llm_detail if rebase is not None else None),
    ]
    if rebase is not None and rebase.files:
        files_label = (
            "Likely conflicting files"
            if rebase.reason == "conflict"
            else "Uncommitted files"
        )
        fields.append((files_label, ", ".join(f"`{f}`" for f in rebase.files)))
    logger.warning("=" * 60)
    logger.warning("REVIEW HANDED OFF")
    logger.warning("Lane: %s", config.display_name)
    logger.warning("Reason: %s", reason)
    logger.warning("Round: %d", round_number)
    logger.warning("Target label: %s", config.escalate_label_id)
    logger.warning("=" * 60)
    comment_body = build_failure_comment(
        project_dir,
        title=config.display_name,
        kind="Handed Off",
        fields=fields,
        elapsed=time.time() - start_time,
    )
    if post_issue_comments and issue_number is not None:
        try:
            IssueManager(project_dir).add_comment(issue_number, comment_body)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("Failed to post handoff comment: %s", exc)
    rc = _set_label(config, project_dir, config.escalate_label_id, update_issue_labels)
    if rc == 0:
        logger.log(
            OUTPUT,
            "%s: handed off after %d round(s) (%s) in %s",
            config.stage_label,
            round_number,
            reason,
            format_elapsed_time(time.time() - start_time),
        )
    return rc


def _base_value(rebase: RebaseOutcome | None) -> str | None:
    """Render the Base field of a rebase hand-off.

    Args:
        rebase: Outcome of the failed rebase gate, if any.

    Returns:
        ``origin/<base> @ <sha>`` when the SHA is known, ``origin/<base>``
        when only the branch is known, ``None`` without a base branch.
    """
    if rebase is None or not rebase.base_branch:
        return None
    if rebase.base_sha:
        return f"origin/{rebase.base_branch} @ {rebase.base_sha}"
    return f"origin/{rebase.base_branch}"
