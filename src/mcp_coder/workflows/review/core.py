"""Shared review engine core loop.

One loop drives both review workflows; the differences (``review-plan`` vs
``review-implementation``) are carried entirely by the :class:`ReviewConfig`
instance passed in (label ids, prompt headers, log naming, and two behaviour
booleans). This module realizes **`review-plan`** fully (``run_after_steps`` is
``False``, so ``_after_steps`` is a no-op here); Step 8 fills the after-steps
hook to realize ``review-implementation``.

Sessions emulate the interactive supervisor→subagent pattern in pure Python:

* **Reviewer** — a *fresh* session per round (``prompt_llm(session_id=None)``).
  It self-fetches the diff / plan + issue + knowledge base via MCP tools and
  returns a structured report.
* **Supervisor** — a *persistent* session captured on round 1 and re-captured
  from each response (the discipline proven in Step 1), threaded via
  ``session_id=`` on every later turn.

``mcp_config`` is threaded into *both* calls (the reviewer edits via
``mcp-workspace`` tools). The supervisor's machine-readable verdict is parsed
by :func:`parse_verdict`; a ``None`` result is repaired up to
:data:`VERDICT_REPAIR_RETRIES` times before falling to the ``general`` failure.
"""

import logging
import time
from pathlib import Path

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
from mcp_coder.workflow_utils.failure_handling import (
    format_elapsed_time,
    llm_failure_reason,
    run_guarded,
)
from mcp_coder.workflow_utils.phase_log import log_phase

from . import reviewer
from .after_steps import _after_steps, _resolve_context, round_applied
from .config import ReviewConfig
from .gates import check_ci_proven_gate, check_open_tasks_gate
from .handoff import (
    FORMAT_BEFORE_GATE_MESSAGE,
    _fail,
    _flush_round_log,
    _route_to_human,
    _set_label,
    round_log_message,
)
from .review_log import next_run_number, write_round_log
from .severity import _apply_severity_floor
from .verdict import Verdict, format_verdict

logger = logging.getLogger(__name__)

REVIEW_MAX_ROUNDS = 5
# Bounded inner retry on a whitespace-only reviewer report: re-invokes the
# fresh reviewer without consuming a round; on exhaustion the run fails general.
EMPTY_REPORT_RETRIES = 3

# CI-as-finding note (implementation lane only): when a mid-loop `tasks` round
# leaves CI red, this text is carried into the *next* fresh reviewer prompt so
# the reviewer re-surfaces the failure and the supervisor triages it within the
# rounds cap (rather than failing the run immediately).
_CI_NOTE = (
    "NOTE — open CI finding: the most recent CI run on this branch is red and "
    "could not be auto-fixed. Treat this as a finding: investigate the CI "
    "failure yourself and include it in your structured report. Treat this CI "
    "failure as `critical` severity in your structured report."
)


def run_review_workflow(  # noqa: C901  # complexity baseline, #1888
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
    supervisor_sid: str | None = None
    # Carries a red mid-loop CI result into the next reviewer prompt; when it is
    # still set at the rounds cap the terminal reason is "ci", not "rounds".
    pending_ci_note: str | None = None
    # Tells the next supervisor that the last `tasks` round changed nothing.
    pending_noop_note: str | None = None
    # Most recently parsed verdict; carried into the failure comment when set.
    last_verdict: Verdict | None = None

    def body() -> int:  # noqa: C901  # complexity baseline, #1888
        nonlocal supervisor_sid, pending_ci_note, pending_noop_note, last_verdict

        # Formatter pre-flight (both lanes): an unresolvable formatter would
        # only surface after an LLM round, at the formatting call below.
        formatter_err = check_formatter_config(project_dir, warn_legacy_key=True)
        if formatter_err:
            return _fail(
                config,
                project_dir,
                "general",
                update_issue_labels=update_issue_labels,
                post_issue_comments=post_issue_comments,
                details=formatter_err,
                elapsed=time.time() - start_time,
            )

        # Gate 1 (implementation lane only): refuse to start when the tracker's
        # ## Tasks section still has unchecked items — the human is pointed at
        # /implementation_finalise rather than starting a doomed review round.
        reason, details = check_open_tasks_gate(config, project_dir)
        if reason:
            return _fail(
                config,
                project_dir,
                reason,
                update_issue_labels=update_issue_labels,
                post_issue_comments=post_issue_comments,
                details=details,
                elapsed=time.time() - start_time,
            )

        # The successful-`tasks` path at the bottom of the loop leaves its
        # round-log write uncommitted; the next iteration lands it (see below).
        # The message is built in the round that wrote the log, so it keeps
        # that round's label when it lands at the top of the next one.
        pending_log: tuple[Path, str] | None = None

        for round_number in range(1, REVIEW_MAX_ROUNDS + 1):
            with log_phase("review_round", step=round_number) as phase:
                log_message = round_log_message(config, run_number, round_number)
                round_label = config.round_label(run_number, round_number)
                if pending_log is not None:
                    # Land the previous round's log write before anything in this
                    # round can trip over it — a rebase attempt refuses on unstaged
                    # changes. Scoped to that one file so unrelated dirt is never
                    # swept in, and push-free because this round's own push carries
                    # it. Must stay ABOVE `sha_before`: a flush that commits
                    # something would otherwise advance HEAD past the captured SHA
                    # and the round's applied/no-op label would always read
                    # "applied".
                    log, message = pending_log
                    _flush_round_log(project_dir, message, only=log, push=False)
                    pending_log = None

                sha_before = get_latest_commit_sha(project_dir)

                # PR review feedback (implementation lane only): fetch fresh
                # branch status each round so resolved comments drop out, and thread
                # the feedback into both the reviewer prompt and the supervisor
                # report. The plan lane skips this — no GitHub call.
                status: BranchStatusReport | None = None
                pr_note: str | None = None
                if config.thread_pr_feedback:
                    with log_phase("branch_status"):
                        status = collect_branch_status(project_dir)
                    if (
                        status.pr_feedback_undeterminable
                        or status.ci_status is CIStatus.UNKNOWN
                    ):
                        # Distinguish a failed fetch from "no open feedback" in the
                        # logs. A total collection failure upstream yields an empty
                        # report with ci_status=UNKNOWN and the undeterminable flag
                        # left at its default False, so both are checked.
                        # Informational only: the round proceeds unchanged.
                        logger.warning(
                            "Round %d: PR review feedback undeterminable "
                            "(feedback or status collection failed); reviewing "
                            "without it",
                            round_number,
                        )
                    pr_note = reviewer._pr_feedback_note(status.pr_feedback_text)

                # Reviewer: a fresh session per round.
                logger.log(OUTPUT, "%s: reviewer starting", round_label)
                # Fresh reviewer with a bounded empty-report retry (an inner loop
                # that consumes no round): re-invoke on a whitespace-only report and
                # fail general on exhaustion. Exceptions are never retried here — the
                # broadened `except` categorizes them and fails immediately.
                reviewer_sid: str | None = None
                report = ""
                for retry in range(EMPTY_REPORT_RETRIES):
                    try:
                        report_response = reviewer._run_reviewer(
                            config,
                            project_dir,
                            provider,
                            mcp_config,
                            settings_file,
                            issue_number,
                            base_branch,
                            round_number=round_number,
                            max_rounds=REVIEW_MAX_ROUNDS,
                            session_id=None,
                            tasks=None,
                            ci_note=pending_ci_note,
                            pr_note=pr_note,
                            retry=retry,
                        )
                    except Exception as exc:  # pylint: disable=broad-exception-caught
                        phase.fail()
                        return _fail(
                            config,
                            project_dir,
                            llm_failure_reason(exc) or "general",
                            update_issue_labels=update_issue_labels,
                            post_issue_comments=post_issue_comments,
                            round_number=round_number,
                            verdict=last_verdict,
                            elapsed=time.time() - start_time,
                            exc=exc,
                        )
                    reviewer_sid = report_response["session_id"]
                    report = reviewer.report_text(report_response)
                    if report.strip():
                        break
                else:
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        "general",
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        elapsed=time.time() - start_time,
                        details=(
                            f"Reviewer returned an empty report "
                            f"{EMPTY_REPORT_RETRIES} times"
                        ),
                    )

                # Supervisor: persistent session, verdict parsed with repair retries.
                # Impl lane: PR feedback and the PR-state line ride along with the
                # report so the supervisor triages them with the reviewer's findings.
                supervisor_report = reviewer.supervisor_input(
                    report, status, pending_noop_note
                )
                logger.log(OUTPUT, "%s: supervisor triage", round_label)
                try:
                    verdict, supervisor_sid = reviewer._get_verdict(
                        config,
                        project_dir,
                        provider,
                        mcp_config,
                        settings_file,
                        supervisor_sid,
                        supervisor_report,
                        round_number=round_number,
                        max_rounds=REVIEW_MAX_ROUNDS,
                    )
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        llm_failure_reason(exc) or "general",
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        elapsed=time.time() - start_time,
                        exc=exc,
                    )
                if verdict is None:
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        "general",
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        elapsed=time.time() - start_time,
                        details="Supervisor verdict could not be parsed after repair retries",
                    )
                last_verdict = verdict

                # Severity backstop (Step 5): at/after the lane's strict round a
                # `tasks` verdict with no critical/high finding is rewritten to
                # `dismiss` so the existing dismiss branch converges the loop
                # (deterministic guarantee for when the supervisor ignores the
                # advisory prompt rule). A pending CI or no-op note exempts the round.
                verdict = _apply_severity_floor(
                    verdict,
                    report,
                    round_number,
                    config,
                    pending_ci_note or pending_noop_note,
                    round_label,
                )

                logger.log(OUTPUT, "%s verdict: '%s'", round_label, verdict.decision)

                if verdict.decision == "dismiss":
                    if config.run_after_steps:
                        # The rebase push in _after_steps carries this commit, so
                        # the commit check_ci_proven_gate judges is formatted.
                        _flush_round_log(
                            project_dir, FORMAT_BEFORE_GATE_MESSAGE, push=False
                        )
                    reason, rebase_outcome, ci_detail = _after_steps(
                        config,
                        project_dir,
                        provider,
                        mcp_config,
                        settings_file,
                        is_dismiss=True,
                        round_label=round_label,
                    )
                    # Gate 2 (impl lane): only proven-green CI (PASSED) earns success.
                    details = None
                    if reason is None and config.enforce_implementation_gates:
                        reason, details = check_ci_proven_gate(project_dir)
                    if reason == "rebase":
                        log_path = write_round_log(
                            project_dir,
                            config,
                            run_number,
                            round_number,
                            findings=report,
                            decisions=format_verdict(verdict),
                            changes="rebase-needed",
                            escalate_reason="rebase",
                        )
                        return _route_to_human(
                            config,
                            project_dir,
                            issue_number=issue_number,
                            update_issue_labels=update_issue_labels,
                            post_issue_comments=post_issue_comments,
                            log_path=log_path,
                            run_number=run_number,
                            round_number=round_number,
                            start_time=start_time,
                            rebase=rebase_outcome,
                        )
                    if reason:
                        # Terminal dismiss-gate failure (after-steps or Gate 2):
                        # write + flush the round to the committed log before failing.
                        write_round_log(
                            project_dir,
                            config,
                            run_number,
                            round_number,
                            findings=report,
                            decisions=format_verdict(verdict),
                            changes=details or reason,
                            escalate_reason=reason,
                        )
                        _flush_round_log(project_dir, log_message)
                        phase.fail()
                        return _fail(
                            config,
                            project_dir,
                            reason,
                            update_issue_labels=update_issue_labels,
                            post_issue_comments=post_issue_comments,
                            round_number=round_number,
                            verdict=last_verdict,
                            details=details or ci_detail,
                            elapsed=time.time() - start_time,
                        )
                    write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes="dismiss",
                    )
                    _flush_round_log(project_dir, log_message)
                    rc = _set_label(
                        config,
                        project_dir,
                        config.success_label_id,
                        update_issue_labels,
                    )
                    if rc == 0:
                        logger.log(
                            OUTPUT,
                            "%s: dismissed after %d round(s) in %s",
                            config.stage_label,
                            round_number,
                            format_elapsed_time(time.time() - start_time),
                        )
                    if rc != 0:
                        phase.fail()
                    return rc

                if verdict.decision == "escalate":
                    log_path = write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes="escalate",
                        escalate_reason=verdict.escalate_reason,
                    )
                    return _route_to_human(
                        config,
                        project_dir,
                        issue_number=issue_number,
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        log_path=log_path,
                        run_number=run_number,
                        round_number=round_number,
                        start_time=start_time,
                        category="Escalated by supervisor",
                        reason=verdict.escalate_reason,
                    )

                # decision == "tasks": resume the reviewer to apply the fixes.
                # That resume needs the reviewer's own report session. A provider
                # reports no session id when the turn was not recorded (langchain
                # drops an id nothing was stored under); resuming with None would
                # apply the fixes in a blank conversation that never saw the diff
                # or the report, so fail the round naming that cause instead.
                if reviewer_sid is None:
                    logger.error(
                        "Round %d: the reviewer turn was not recorded by provider "
                        "'%s' and left no resumable session, so the %d fix task(s) "
                        "cannot be applied to that conversation",
                        round_number,
                        provider,
                        len(verdict.tasks),
                    )
                    write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes="no-reviewer-session",
                        escalate_reason="no-reviewer-session",
                    )
                    _flush_round_log(project_dir, log_message)
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        "general",
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        elapsed=time.time() - start_time,
                        details="Reviewer returned no session id",
                    )

                logger.log(OUTPUT, "%s: applying fixes", round_label)
                try:
                    apply_response = reviewer._run_reviewer(
                        config,
                        project_dir,
                        provider,
                        mcp_config,
                        settings_file,
                        issue_number,
                        base_branch,
                        round_number=round_number,
                        max_rounds=REVIEW_MAX_ROUNDS,
                        session_id=reviewer_sid,
                        tasks=verdict.tasks,
                        ci_note=None,
                    )
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    # A real report + `tasks` verdict already exist; the reviewer
                    # crashed only while applying the fixes. Land the executed round
                    # in the committed log before failing (mirrors the after-steps
                    # `_fail` sub-paths below).
                    reason = llm_failure_reason(exc) or "general"
                    write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes=reason,
                        escalate_reason=reason,
                    )
                    _flush_round_log(project_dir, log_message)
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        reason,
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        elapsed=time.time() - start_time,
                        exc=exc,
                    )
                outcomes = reviewer.parse_task_outcomes(
                    reviewer.report_text(apply_response)
                )
                run_formatters(project_dir)
                if not commit_changes(
                    project_dir,
                    provider,
                    mcp_config=mcp_config,
                    settings_file=settings_file,
                    label=round_label,
                ):
                    # Looping over an uncommitted round would hide the state from CI
                    # and reviewers — fail the run instead (falls back to the
                    # `general` failure label; the reason names the failed step).
                    write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes="commit-failed",
                        escalate_reason="commit-failed",
                    )
                    # Committing is what is broken, so the flush is best-effort by
                    # design; it still lands the round log when only the LLM commit
                    # step failed.
                    _flush_round_log(project_dir, log_message)
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        "commit-failed",
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        elapsed=time.time() - start_time,
                    )
                if not push_changes(project_dir):
                    write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes="push-failed",
                        escalate_reason="push-failed",
                    )
                    # Pushing is what is broken, so this flush is best-effort too.
                    _flush_round_log(project_dir, log_message)
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        "push-failed",
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        elapsed=time.time() - start_time,
                    )

                # Measured before _after_steps, so base-branch changes the rebase
                # brings in are not counted as this round's fix.
                applied = round_applied(project_dir, sha_before)
                reason, rebase_outcome, ci_detail = _after_steps(
                    config,
                    project_dir,
                    provider,
                    mcp_config,
                    settings_file,
                    is_dismiss=False,
                    round_label=round_label,
                )
                if reason == "rebase":
                    log_path = write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes="rebase-needed",
                        escalate_reason="rebase",
                    )
                    return _route_to_human(
                        config,
                        project_dir,
                        issue_number=issue_number,
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        log_path=log_path,
                        run_number=run_number,
                        round_number=round_number,
                        start_time=start_time,
                        rebase=rebase_outcome,
                    )
                if reason == "ci":
                    # Mid-loop red CI is a finding, not a terminal failure: carry it
                    # into the next fresh reviewer prompt and keep looping (the
                    # supervisor triages it within the rounds cap).
                    pending_ci_note = _CI_NOTE
                elif reason:
                    # Terminal after-steps failure (`branch_moved` / `timeout` / `auth`
                    # / `general` / `mcp_unavailable`) after a committed fix: write +
                    # flush the round so it lands in the committed log before failing.
                    write_round_log(
                        project_dir,
                        config,
                        run_number,
                        round_number,
                        findings=report,
                        decisions=format_verdict(verdict),
                        changes=reason,
                        escalate_reason=reason,
                    )
                    _flush_round_log(project_dir, log_message)
                    phase.fail()
                    return _fail(
                        config,
                        project_dir,
                        reason,
                        update_issue_labels=update_issue_labels,
                        post_issue_comments=post_issue_comments,
                        round_number=round_number,
                        verdict=last_verdict,
                        details=ci_detail,
                        elapsed=time.time() - start_time,
                    )
                else:
                    # After-steps clean (CI green / nothing to do): clear stale note.
                    pending_ci_note = None

                # Backstop (layer C): a `tasks` round that changed nothing besides
                # the review logs is a no-op — log it, let the round count toward
                # the cap and keep going. The no-op note carries the unapplied
                # tasks to the next supervisor, which must re-issue, escalate or
                # drop each one.
                pending_noop_note = (
                    None if applied else reviewer.noop_note(verdict.tasks, outcomes)
                )
                # Left uncommitted on purpose: the top of the next iteration lands
                # it, and every terminal path flushes its own write.
                log_path = write_round_log(
                    project_dir,
                    config,
                    run_number,
                    round_number,
                    findings=report,
                    decisions=format_verdict(verdict),
                    changes="\n".join(["applied" if applied else "no-op", *outcomes]),
                )
                pending_log = (log_path, log_message)

        # Rounds cap. The last `tasks` round already wrote its log at the end of
        # the loop body, so do NOT write again here — only commit+push it.
        if pending_ci_note:
            # A still-open CI finding keeps the cap terminal (17f-ci): flush the
            # last round's log (best-effort, mirroring the commit/push-failed
            # paths) then fail, so the round still lands in the committed log.
            if pending_log is not None:
                log, message = pending_log
                _flush_round_log(project_dir, message, only=log)
            return _fail(
                config,
                project_dir,
                "ci",
                update_issue_labels=update_issue_labels,
                post_issue_comments=post_issue_comments,
                round_number=REVIEW_MAX_ROUNDS,
                verdict=last_verdict,
                elapsed=time.time() - start_time,
            )
        # A plain rounds cap now hands off to a human (escalate label, RC=0)
        # rather than failing: the loop is converging toward the same recovery
        # label the escalate verdict routes to. `_route_to_human` flushes the
        # last round's log internally.
        return _route_to_human(
            config,
            project_dir,
            issue_number=issue_number,
            update_issue_labels=update_issue_labels,
            post_issue_comments=post_issue_comments,
            log_path=pending_log[0] if pending_log else None,
            run_number=run_number,
            round_number=REVIEW_MAX_ROUNDS,
            start_time=start_time,
            category="Round limit reached",
            reason=f"{REVIEW_MAX_ROUNDS} rounds without converging",
        )

    return run_guarded(
        body,
        project_dir=project_dir,
        from_label_id=config.busy_label_id,
        general_category=config.failure_labels["general"],
        workflow_title=config.display_name,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        issue_number=issue_number,
    )
