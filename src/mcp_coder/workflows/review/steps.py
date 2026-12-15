"""Step wrappers of the review script, plus the loop constants.

One function per script line. Each takes the run context, gets the lane config
via :func:`review_config`, calls the technical helpers and returns a result or
raises :class:`WorkflowAbort`. The terminal outcome steps
(:func:`finish_dismissed`, :func:`hand_off`) return an exit code and may touch
labels and comments.

Steps read :class:`~mcp_coder.workflows.review.core.RoundState` but never
assign its fields; only the script does.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, NoReturn

from mcp_coder.checks.branch_status import (
    BranchStatusReport,
    CIStatus,
    collect_branch_status,
)
from mcp_coder.mcp_workspace_git import get_latest_commit_sha
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.commit import (
    check_formatter_config,
    commit_changes,
    push_changes,
    run_formatters,
)
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflow_utils.failure_handling import (
    format_elapsed_time,
    llm_failure_reason,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.runtime import RunContext

from . import after_steps, reviewer
from .definition import review_config
from .gates import check_ci_proven_gate, check_open_tasks_gate
from .handoff import (
    FORMAT_BEFORE_GATE_MESSAGE,
    _flush_round_log,
    _route_to_human,
    _set_label,
    review_abort,
    round_log_message,
)
from .review_log import write_round_log
from .severity import _apply_severity_floor
from .verdict import Verdict, format_verdict

if TYPE_CHECKING:
    from pathlib import Path

    from .core import RoundState

logger = logging.getLogger(__name__)

REVIEW_MAX_ROUNDS = 5
# Bounded inner retry on a whitespace-only reviewer report: re-invokes the
# fresh reviewer without consuming a round; on exhaustion the run fails general.
EMPTY_REPORT_RETRIES = 3

# CI-as-finding note (implementation lane only): when a mid-loop `tasks` round
# leaves CI red, this text is carried into the *next* fresh reviewer prompt so
# the reviewer re-surfaces the failure and the supervisor triages it within the
# rounds cap (rather than failing the run immediately).
CI_NOTE = (
    "NOTE — open CI finding: the most recent CI run on this branch is red and "
    "could not be auto-fixed. Treat this as a finding: investigate the CI "
    "failure yourself and include it in your structured report. Treat this CI "
    "failure as `critical` severity in your structured report."
)


def require_formatter_config(run: RunContext) -> None:
    """Refuse to start when the project's formatter cannot be resolved.

    Both lanes: an unresolvable formatter would otherwise only surface after an
    LLM round, at the formatting call of the first ``tasks`` round.

    Raises:
        WorkflowAbort: ``general``, with the formatter error as Error.
    """  # noqa: DOC501, DOC502 - review_abort builds the WorkflowAbort
    config = review_config(run)
    error = check_formatter_config(run.project_dir, warn_legacy_key=True)
    if error:
        raise review_abort(config, "general", details=error)


def require_no_open_tasks(run: RunContext) -> None:
    """Gate 1: refuse to start while the tracker's ``## Tasks`` has open items.

    The human is pointed at ``/implementation_finalise`` rather than starting
    a doomed review round.

    Raises:
        WorkflowAbort: ``tasks``, with the gate's details as Error.
    """  # noqa: DOC501, DOC502 - review_abort builds the WorkflowAbort
    config = review_config(run)
    reason, details = check_open_tasks_gate(config, run.project_dir)
    if reason:
        raise review_abort(config, reason, details=details)


def land_round_log(run: RunContext, state: RoundState, *, push: bool) -> None:
    """Commit the round log a previous ``tasks`` round left uncommitted.

    Scoped to that one file so unrelated dirt is never swept in. The commit
    message keeps the label of the round that wrote the log. No-op without a
    pending log.

    Args:
        run: The run context.
        state: The loop state; ``pending_log`` names the file and its round.
        push: Whether to push the commit; at the top of a round the round's
            own push carries it.
    """
    if state.pending_log is None:
        return
    config = review_config(run)
    path, logged_round = state.pending_log
    _flush_round_log(
        run.project_dir,
        round_log_message(config, state.run_number, logged_round),
        only=path,
        push=push,
    )


def capture_head(run: RunContext) -> str | None:
    """Return the HEAD SHA at the start of the round.

    Returns:
        The SHA, or ``None`` when it could not be read.
    """
    return get_latest_commit_sha(run.project_dir)


def fetch_pr_feedback(
    run: RunContext, round_number: int
) -> tuple[BranchStatusReport, str | None]:
    """Fetch fresh branch status and the PR-feedback note of this round.

    Fetched each round so resolved comments drop out. The feedback is threaded
    into both the reviewer prompt and the supervisor report.

    Args:
        run: The run context.
        round_number: Current round, for the warning.

    Returns:
        ``(status, pr_note)``.
    """
    with log_phase("branch_status"):
        status = collect_branch_status(run.project_dir)
    if status.pr_feedback_undeterminable or status.ci_status is CIStatus.UNKNOWN:
        # Distinguish a failed fetch from "no open feedback" in the logs. A total
        # collection failure upstream yields an empty report with
        # ci_status=UNKNOWN and the undeterminable flag left at its default
        # False, so both are checked. Informational only: the round proceeds
        # unchanged.
        logger.warning(
            "Round %d: PR review feedback undeterminable "
            "(feedback or status collection failed); reviewing "
            "without it",
            round_number,
        )
    return status, reviewer._pr_feedback_note(status.pr_feedback_text)


def run_reviewer(
    run: RunContext, state: RoundState, round_number: int, pr_note: str | None
) -> tuple[str, str | None]:
    """Run the fresh reviewer of this round and return its report.

    A bounded empty-report retry (an inner loop that consumes no round)
    re-invokes the reviewer on a whitespace-only report. Exceptions are never
    retried: they are categorized and abort immediately.

    Args:
        run: The run context.
        state: The loop state (base branch, pending CI note, last verdict).
        round_number: Current round.
        pr_note: The PR-feedback note, or ``None``.

    Returns:
        ``(report, reviewer_sid)``.

    Raises:
        WorkflowAbort: The LLM failure reason (else ``general``) when the
            reviewer raises; ``general`` when every retry returned an empty
            report.
    """  # noqa: DOC501, DOC502 - review_abort builds the WorkflowAbort
    config = review_config(run)
    logger.log(
        OUTPUT,
        "%s: reviewer starting",
        config.round_label(state.run_number, round_number),
    )
    for retry in range(EMPTY_REPORT_RETRIES):
        try:
            response = reviewer._run_reviewer(
                config,
                run.project_dir,
                run.provider,
                run.mcp_config,
                run.settings_file,
                run.issue_number,
                state.base_branch,
                round_number=round_number,
                max_rounds=REVIEW_MAX_ROUNDS,
                session_id=None,
                tasks=None,
                ci_note=state.pending_ci_note,
                pr_note=pr_note,
                retry=retry,
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            raise review_abort(
                config,
                llm_failure_reason(exc) or "general",
                round_number=round_number,
                verdict=state.last_verdict,
                exc=exc,
            ) from exc
        report = reviewer.report_text(response)
        if report.strip():
            return report, response["session_id"]
    raise review_abort(
        config,
        "general",
        round_number=round_number,
        verdict=state.last_verdict,
        details=f"Reviewer returned an empty report {EMPTY_REPORT_RETRIES} times",
    )


def get_verdict(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    status: BranchStatusReport | None,
) -> tuple[Verdict, str | None]:
    """Ask the persistent supervisor for this round's verdict.

    Impl lane: PR feedback and the PR-state line ride along with the report so
    the supervisor triages them with the reviewer's findings.

    Args:
        run: The run context.
        state: The loop state (supervisor session, no-op note, last verdict).
        round_number: Current round.
        report: The reviewer's report.
        status: The round's branch status, or ``None`` (plan lane).

    Returns:
        ``(verdict, supervisor_sid)``.

    Raises:
        WorkflowAbort: The LLM failure reason (else ``general``) when the
            supervisor raises; ``general`` when the verdict could not be
            parsed after the repair retries.
    """  # noqa: DOC501, DOC502 - review_abort builds the WorkflowAbort
    config = review_config(run)
    supervisor_report = reviewer.supervisor_input(
        report, status, state.pending_noop_note
    )
    logger.log(
        OUTPUT,
        "%s: supervisor triage",
        config.round_label(state.run_number, round_number),
    )
    try:
        verdict, supervisor_sid = reviewer._get_verdict(
            config,
            run.project_dir,
            run.provider,
            run.mcp_config,
            run.settings_file,
            state.supervisor_sid,
            supervisor_report,
            round_number=round_number,
            max_rounds=REVIEW_MAX_ROUNDS,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise review_abort(
            config,
            llm_failure_reason(exc) or "general",
            round_number=round_number,
            verdict=state.last_verdict,
            exc=exc,
        ) from exc
    if verdict is None:
        raise review_abort(
            config,
            "general",
            round_number=round_number,
            verdict=state.last_verdict,
            details="Supervisor verdict could not be parsed after repair retries",
        )
    return verdict, supervisor_sid


def floor_verdict(
    run: RunContext,
    state: RoundState,
    round_number: int,
    verdict: Verdict,
    report: str,
) -> Verdict:
    """Apply the severity backstop and log the round's verdict line.

    At/after the lane's strict round a ``tasks`` verdict with no critical/high
    finding is rewritten to ``dismiss`` so the dismiss branch converges the
    loop (deterministic guarantee for when the supervisor ignores the advisory
    prompt rule). A pending CI or no-op note exempts the round.

    Args:
        run: The run context.
        state: The loop state (pending notes).
        round_number: Current round.
        verdict: The verdict as parsed.
        report: The reviewer's report.

    Returns:
        The verdict the round acts on.
    """
    config = review_config(run)
    label = config.round_label(state.run_number, round_number)
    verdict = _apply_severity_floor(
        verdict,
        report,
        round_number,
        config,
        state.pending_ci_note or state.pending_noop_note,
        label,
    )
    logger.log(OUTPUT, "%s verdict: '%s'", label, verdict.decision)
    return verdict


def format_before_ci_gate(run: RunContext) -> None:
    """Commit the formatted tree before the dismiss round's CI gate.

    The rebase push in the after-steps carries this commit, so the commit
    ``check_ci_proven_gate`` judges is formatted.
    """
    _flush_round_log(run.project_dir, FORMAT_BEFORE_GATE_MESSAGE, push=False)


def run_after_steps(
    run: RunContext, state: RoundState, round_number: int, *, is_dismiss: bool
) -> tuple[str | None, RebaseOutcome | None, str | None]:
    """Run the after-steps (rebase + CI) of the implementation lane.

    Returns:
        ``(reason, rebase_outcome, ci_detail)`` of ``after_steps._after_steps``.
    """
    config = review_config(run)
    return after_steps._after_steps(
        config,
        run.project_dir,
        run.provider,
        run.mcp_config,
        run.settings_file,
        is_dismiss=is_dismiss,
        round_label=config.round_label(state.run_number, round_number),
    )


def check_ci_proven(run: RunContext) -> tuple[str | None, str | None]:
    """Gate 2: only proven-green CI (PASSED) earns success.

    Returns:
        ``(reason, details)`` of :func:`check_ci_proven_gate`.
    """
    return check_ci_proven_gate(run.project_dir)


def log_round(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
    *,
    changes: str,
    escalate_reason: str | None = None,
) -> Path:
    """Write this round's entry to the review log (working tree only).

    Args:
        run: The run context.
        state: The loop state (run number).
        round_number: Current round.
        report: The reviewer's report (the findings).
        verdict: The verdict the round acted on (the decisions).
        changes: The round's changes line.
        escalate_reason: Why the round stopped, if it did.

    Returns:
        The path of the review log.
    """
    return write_round_log(
        run.project_dir,
        review_config(run),
        state.run_number,
        round_number,
        findings=report,
        decisions=format_verdict(verdict),
        changes=changes,
        escalate_reason=escalate_reason,
    )


def abort_round(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
    *,
    reason: str,
    log_reason: str | None = None,
    changes: str | None = None,
    details: str | None = None,
    exc: BaseException | None = None,
) -> NoReturn:
    """Land the executed round in the committed log, then abort the run.

    The flush commits the whole tree and pushes. It is best-effort by design:
    when committing or pushing is what broke, it still lands the round log if
    only the LLM commit step failed.

    Args:
        run: The run context.
        state: The loop state (run number, last verdict).
        round_number: Current round.
        report: The reviewer's report.
        verdict: The verdict the round acted on.
        reason: Failure reason of the abort.
        log_reason: Reason written to the round log; defaults to ``reason``.
        changes: Changes line of the round log; defaults to the logged reason.
        details: Error field of the failure comment.
        exc: The exception that stopped the round, if any.

    Raises:
        WorkflowAbort: Always, with ``reason``.
    """  # noqa: DOC501, DOC502 - review_abort builds the WorkflowAbort
    config = review_config(run)
    logged = log_reason or reason
    log_round(
        run,
        state,
        round_number,
        report,
        verdict,
        changes=changes or logged,
        escalate_reason=logged,
    )
    _flush_round_log(
        run.project_dir, round_log_message(config, state.run_number, round_number)
    )
    raise review_abort(
        config,
        reason,
        round_number=round_number,
        verdict=state.last_verdict,
        details=details,
        exc=exc,
    ) from exc


def require_reviewer_session(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
    reviewer_sid: str | None,
) -> str:
    """Return the reviewer session the fixes are applied in.

    A provider reports no session id when the turn was not recorded (langchain
    drops an id nothing was stored under); resuming with ``None`` would apply
    the fixes in a blank conversation that never saw the diff or the report,
    so the round fails naming that cause instead.

    Args:
        run: The run context.
        state: The loop state.
        round_number: Current round.
        report: The reviewer's report.
        verdict: The ``tasks`` verdict.
        reviewer_sid: The reviewer's session id, or ``None``.

    Returns:
        The session id.

    Raises:
        WorkflowAbort: ``general`` when the reviewer left no session.
    """  # noqa: DOC502 - raised by abort_round
    if reviewer_sid is not None:
        return reviewer_sid
    logger.error(
        "Round %d: the reviewer turn was not recorded by provider "
        "'%s' and left no resumable session, so the %d fix task(s) "
        "cannot be applied to that conversation",
        round_number,
        run.provider,
        len(verdict.tasks),
    )
    abort_round(
        run,
        state,
        round_number,
        report,
        verdict,
        reason="general",
        log_reason="no-reviewer-session",
        details="Reviewer returned no session id",
    )


def apply_fixes(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
    reviewer_sid: str,
) -> list[str]:
    """Resume the reviewer to apply the verdict's tasks.

    Args:
        run: The run context.
        state: The loop state.
        round_number: Current round.
        report: The reviewer's report.
        verdict: The ``tasks`` verdict.
        reviewer_sid: The reviewer session to resume.

    Returns:
        The reviewer's per-task outcome lines.

    Raises:
        WorkflowAbort: The LLM failure reason (else ``general``) when the
            reviewer raises; the round is logged first.
    """  # noqa: DOC502 - raised by abort_round
    config = review_config(run)
    logger.log(
        OUTPUT,
        "%s: applying fixes",
        config.round_label(state.run_number, round_number),
    )
    try:
        response = reviewer._run_reviewer(
            config,
            run.project_dir,
            run.provider,
            run.mcp_config,
            run.settings_file,
            run.issue_number,
            state.base_branch,
            round_number=round_number,
            max_rounds=REVIEW_MAX_ROUNDS,
            session_id=reviewer_sid,
            tasks=verdict.tasks,
            ci_note=None,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        # A real report + `tasks` verdict already exist; the reviewer crashed
        # only while applying the fixes. Land the executed round in the
        # committed log before failing.
        abort_round(
            run,
            state,
            round_number,
            report,
            verdict,
            reason=llm_failure_reason(exc) or "general",
            exc=exc,
        )
    return reviewer.parse_task_outcomes(reviewer.report_text(response))


def commit_and_push_fixes(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
) -> None:
    """Format, commit and push the round's fixes.

    Looping over an uncommitted round would hide the state from CI and
    reviewers, so a failed commit or push fails the run.

    Args:
        run: The run context.
        state: The loop state.
        round_number: Current round.
        report: The reviewer's report.
        verdict: The ``tasks`` verdict.

    Raises:
        WorkflowAbort: ``commit-failed`` or ``push-failed``; the round is
            logged first.
    """  # noqa: DOC502 - raised by abort_round
    config = review_config(run)
    run_formatters(run.project_dir)
    if not commit_changes(
        run.project_dir,
        run.provider,
        mcp_config=run.mcp_config,
        settings_file=run.settings_file,
        label=config.round_label(state.run_number, round_number),
    ):
        abort_round(run, state, round_number, report, verdict, reason="commit-failed")
    if not push_changes(run.project_dir):
        abort_round(run, state, round_number, report, verdict, reason="push-failed")


def round_applied(run: RunContext, sha_before: str | None) -> bool:
    """Return whether the round changed files other than the review logs.

    Looked up through the ``after_steps`` module: the names clash, and a patch
    of ``after_steps.round_applied`` must reach this call.

    Returns:
        ``after_steps.round_applied`` for the project.
    """
    return after_steps.round_applied(run.project_dir, sha_before)


def noop_note(run: RunContext, verdict: Verdict, outcomes: list[str]) -> str:
    """Return the note telling the next supervisor this round changed nothing.

    Args:
        run: The run context.
        verdict: The ``tasks`` verdict whose tasks were not applied.
        outcomes: The reviewer's per-task outcome lines.

    Returns:
        The note text for the supervisor's ``## Review state`` section.
    """
    del run  # uniform step signature; the note needs no run data
    return reviewer.noop_note(verdict.tasks, outcomes)


def finish_dismissed(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
) -> int:
    """Terminal outcome of a dismiss: log, flush, success label, end line.

    Returns:
        ``0``, or ``1`` when the success label could not be applied.
    """
    config = review_config(run)
    log_round(run, state, round_number, report, verdict, changes="dismiss")
    _flush_round_log(
        run.project_dir, round_log_message(config, state.run_number, round_number)
    )
    rc = _set_label(
        config, run.project_dir, config.success_label_id, run.update_issue_labels
    )
    if rc == 0:
        logger.log(
            OUTPUT,
            "%s: dismissed after %d round(s) in %s",
            config.stage_label,
            round_number,
            format_elapsed_time(time.time() - run.start_time),
        )
    return rc


def hand_off(
    run: RunContext,
    state: RoundState,
    round_number: int,
    log_path: Path | None,
    *,
    category: str | None = None,
    reason: str | None = None,
    rebase: RebaseOutcome | None = None,
) -> int:
    """Terminal outcome: hand the run off to a human (escalate label).

    Args:
        run: The run context.
        state: The loop state (run number).
        round_number: Round the run handed off in.
        log_path: The round log to land, or ``None``.
        category: Category field for non-rebase hand-offs.
        reason: Reason field for non-rebase hand-offs.
        rebase: Outcome of the failed rebase gate.

    Returns:
        ``0``, or ``1`` if the escalate label could not be applied.
    """
    return _route_to_human(
        review_config(run),
        run.project_dir,
        issue_number=run.issue_number,
        update_issue_labels=run.update_issue_labels,
        post_issue_comments=run.post_issue_comments,
        log_path=log_path,
        run_number=state.run_number,
        round_number=round_number,
        start_time=run.start_time,
        category=category,
        reason=reason,
        rebase=rebase,
    )


def fail_open_ci_finding(run: RunContext, state: RoundState) -> NoReturn:
    """Fail the run at the rounds cap while a CI finding is still open.

    The last round already wrote its log; it is flushed (best-effort, with
    push) so the round still lands in the committed log.

    Args:
        run: The run context.
        state: The loop state.

    Raises:
        WorkflowAbort: ``ci``, at round :data:`REVIEW_MAX_ROUNDS`.
    """  # noqa: DOC501, DOC502 - review_abort builds the WorkflowAbort
    land_round_log(run, state, push=True)
    raise review_abort(
        review_config(run),
        "ci",
        round_number=REVIEW_MAX_ROUNDS,
        verdict=state.last_verdict,
    )
