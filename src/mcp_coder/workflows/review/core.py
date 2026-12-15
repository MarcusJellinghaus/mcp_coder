"""Review script and entry point, shared by both review lanes.

One script drives both review workflows; the differences (``review-plan`` vs
``review-implementation``) are carried by the :class:`ReviewConfig` attached
to the run's definition (label ids, prompt headers, log naming, and the lane
flags the script checks as visible ``if``s). The script holds the round rules
only; every call into git, GitHub or the LLM goes through a step in
:mod:`.steps`.

Sessions emulate the interactive supervisor→subagent pattern in pure Python:

* **Reviewer** — a *fresh* session per round. It self-fetches the diff / plan
  + issue + knowledge base via MCP tools and returns a structured report.
* **Supervisor** — a *persistent* session captured on round 1 and re-captured
  from each response, threaded via ``session_id=`` on every later turn.
"""

import logging
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from mcp_coder.workflow_utils.phase_log import Phase, log_phase
from mcp_coder.workflow_utils.runtime import RunContext, run_workflow

from .after_steps import _resolve_context
from .config import ReviewConfig
from .definition import review_config, review_definition
from .review_log import next_run_number
from .reviewer import noop_note
from .steps import (
    CI_NOTE,
    REVIEW_MAX_ROUNDS,
    abort_round,
    apply_fixes,
    capture_head,
    check_ci_proven,
    commit_and_push_fixes,
    fail_open_ci_finding,
    fetch_pr_feedback,
    finish_dismissed,
    floor_verdict,
    format_before_ci_gate,
    get_verdict,
    hand_off,
    land_round_log,
    log_round,
    require_formatter_config,
    require_no_open_tasks,
    require_reviewer_session,
    round_applied,
    run_after_steps,
    run_reviewer,
)
from .verdict import Verdict

logger = logging.getLogger(__name__)


@dataclass(kw_only=True)
class RoundState:
    """Loop state of one review run; only the script assigns its fields.

    Attributes:
        run_number: 1-based review run, part of every round label.
        base_branch: Base branch the reviewer diffs against (impl lane).
        supervisor_sid: The persistent supervisor session.
        pending_ci_note: Carries a red mid-loop CI result into the next
            reviewer prompt; still set at the rounds cap, the terminal reason
            is ``ci``, not a hand-off.
        pending_noop_note: Tells the next supervisor that the last ``tasks``
            round changed nothing.
        last_verdict: Most recent verdict as parsed, before the severity
            floor; carried into the failure comment.
        pending_log: ``(log path, round that wrote it)`` of the round log a
            ``tasks`` round left uncommitted.
    """

    run_number: int
    base_branch: str | None
    supervisor_sid: str | None = None
    pending_ci_note: str | None = None
    pending_noop_note: str | None = None
    last_verdict: Verdict | None = None
    pending_log: tuple[Path, int] | None = None


def review(run: RunContext, *, state: RoundState) -> int:
    """Run the review rounds until a terminal outcome.

    Args:
        run: The run context, built with ``review_definition``.
        state: The loop state.

    Returns:
        ``0`` on dismiss or a hand-off, ``1`` when a final label failed.

    Raises:
        WorkflowAbort: Any terminal review error; the runtime reports it.
    """  # noqa: DOC502 - raised by the steps
    config = review_config(run)
    require_formatter_config(run)
    if config.enforce_implementation_gates:
        require_no_open_tasks(run)
    for round_number in range(1, REVIEW_MAX_ROUNDS + 1):
        with log_phase("review_round", step=round_number) as phase:
            rc = _review_round(run, state, round_number, phase)
        if rc is not None:
            return rc
    # Rounds cap. The last `tasks` round already wrote its log at the end of
    # its round, so do NOT write again here — only commit+push it.
    if state.pending_ci_note:
        # A still-open CI finding keeps the cap terminal (17f-ci).
        fail_open_ci_finding(run, state)
    # A plain rounds cap hands off to a human (escalate label, RC=0) rather
    # than failing: the loop is converging toward the same recovery label the
    # escalate verdict routes to. The hand-off flushes the last round's log.
    return hand_off(
        run,
        state,
        REVIEW_MAX_ROUNDS,
        state.pending_log[0] if state.pending_log else None,
        category="Round limit reached",
        reason=f"{REVIEW_MAX_ROUNDS} rounds without converging",
    )


def _review_round(
    run: RunContext, state: RoundState, round_number: int, phase: Phase
) -> int | None:
    """Run one round.

    Returns:
        The exit code of a terminal outcome, or ``None`` for the next round.
    """
    config = review_config(run)
    # Land the previous round's log write before anything in this round can
    # trip over it — a rebase attempt refuses on unstaged changes. Push-free
    # because this round's own push carries it. Must stay ABOVE `sha_before`:
    # a flush that commits something would otherwise advance HEAD past the
    # captured SHA and the round's applied/no-op label would always read
    # "applied".
    land_round_log(run, state, push=False)
    state.pending_log = None
    sha_before = capture_head(run)

    # PR review feedback (implementation lane only). The plan lane skips
    # this — no GitHub call.
    status = pr_note = None
    if config.thread_pr_feedback:
        status, pr_note = fetch_pr_feedback(run, round_number)

    report, reviewer_sid = run_reviewer(run, state, round_number, pr_note)
    verdict, state.supervisor_sid = get_verdict(
        run, state, round_number, report, status
    )
    state.last_verdict = verdict
    verdict = floor_verdict(run, state, round_number, verdict, report)

    if verdict.decision == "dismiss":
        return _on_dismiss(run, state, round_number, report, verdict, phase)
    if verdict.decision == "escalate":
        log_path = log_round(
            run,
            state,
            round_number,
            report,
            verdict,
            changes="escalate",
            escalate_reason=verdict.escalate_reason,
        )
        return hand_off(
            run,
            state,
            round_number,
            log_path,
            category="Escalated by supervisor",
            reason=verdict.escalate_reason,
        )
    return _on_tasks(
        run, state, round_number, report, verdict, reviewer_sid, sha_before
    )


def _on_dismiss(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
    phase: Phase,
) -> int:
    """Run the dismiss gates, then finish or hand off.

    Returns:
        The exit code of the terminal outcome.
    """
    config = review_config(run)
    if config.run_after_steps:
        format_before_ci_gate(run)
    reason, rebase, ci_detail = run_after_steps(
        run, state, round_number, is_dismiss=True
    )
    details = None
    if reason is None and config.enforce_implementation_gates:
        reason, details = check_ci_proven(run)
    if reason == "rebase":
        log_path = log_round(
            run,
            state,
            round_number,
            report,
            verdict,
            changes="rebase-needed",
            escalate_reason="rebase",
        )
        return hand_off(run, state, round_number, log_path, rebase=rebase)
    if reason:
        # Terminal dismiss-gate failure (after-steps or Gate 2).
        abort_round(
            run,
            state,
            round_number,
            report,
            verdict,
            reason=reason,
            changes=details or reason,
            details=details or ci_detail,
        )
    rc = finish_dismissed(run, state, round_number, report, verdict)
    if rc:
        phase.fail()
    return rc


def _on_tasks(
    run: RunContext,
    state: RoundState,
    round_number: int,
    report: str,
    verdict: Verdict,
    reviewer_sid: str | None,
    sha_before: str | None,
) -> int | None:
    """Apply the verdict's tasks, then run the mid-loop after-steps.

    Returns:
        The exit code of a rebase hand-off, or ``None`` for the next round.
    """
    sid = require_reviewer_session(
        run, state, round_number, report, verdict, reviewer_sid
    )
    outcomes = apply_fixes(run, state, round_number, report, verdict, sid)
    commit_and_push_fixes(run, state, round_number, report, verdict)
    # Measured before the after-steps, so base-branch changes the rebase brings
    # in are not counted as this round's fix.
    applied = round_applied(run, sha_before)
    reason, rebase, ci_detail = run_after_steps(
        run, state, round_number, is_dismiss=False
    )
    if reason == "rebase":
        log_path = log_round(
            run,
            state,
            round_number,
            report,
            verdict,
            changes="rebase-needed",
            escalate_reason="rebase",
        )
        return hand_off(run, state, round_number, log_path, rebase=rebase)
    if reason == "ci":
        # Mid-loop red CI is a finding, not a terminal failure: carry it into
        # the next fresh reviewer prompt and keep looping (the supervisor
        # triages it within the rounds cap).
        state.pending_ci_note = CI_NOTE
    elif reason:
        # Terminal after-steps failure (`branch_moved` / `timeout` / `auth` /
        # `general` / `mcp_unavailable`) after a committed fix.
        abort_round(
            run, state, round_number, report, verdict, reason=reason, details=ci_detail
        )
    else:
        # After-steps clean (CI green / nothing to do): clear the stale note.
        state.pending_ci_note = None

    # Backstop: a `tasks` round that changed nothing besides the review logs
    # is a no-op — log it, let the round count toward the cap and keep going.
    # The no-op note carries the unapplied tasks to the next supervisor, which
    # must re-issue, escalate or drop each one.
    state.pending_noop_note = None if applied else noop_note(verdict.tasks, outcomes)
    # Left uncommitted on purpose: the top of the next round lands it, and
    # every terminal path flushes its own write.
    log_path = log_round(
        run,
        state,
        round_number,
        report,
        verdict,
        changes="\n".join(["applied" if applied else "no-op", *outcomes]),
    )
    state.pending_log = (log_path, round_number)
    return None


def run_review_workflow(
    config: ReviewConfig,
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
) -> int:
    """Run the shared review loop and return a process exit code.

    Args:
        config: Static description of the review workflow to run.
        project_dir: Repository root; git ops and file writes target this.
        provider: LLM provider (e.g. ``"claude"``).
        mcp_config: Optional path to an MCP configuration file (threaded into
            both the reviewer and supervisor sessions).
        settings_file: Optional path to a Claude settings file.
        update_issue_labels: When True, apply GitHub label transitions.
        post_issue_comments: When True, post a failure comment on the error path.

    Returns:
        ``0`` on success or a needs-human handoff (escalate / rebase / rounds
        cap — all route to the escalate recovery label); ``1`` on any error
        (unparseable verdict, timeout, MCP down, auth, an open CI finding at
        the cap, commit-failed, push-failed).
    """
    issue_number, base_branch = _resolve_context(config, project_dir)
    start_time = time.time()
    run_number = next_run_number(project_dir, config)
    run = RunContext(
        project_dir=project_dir,
        issue_number=issue_number,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        start_time=start_time,
        definition=review_definition(config),
    )
    state = RoundState(run_number=run_number, base_branch=base_branch)
    return run_workflow(run, partial(review, state=state))
