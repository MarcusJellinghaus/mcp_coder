"""Core workflow orchestration for implement workflow.

This module contains the main workflow orchestration functions that coordinate
prerequisites checking, task tracker preparation, and task processing loops.
"""

import logging
import time
from functools import partial
from pathlib import Path

from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.mcp_workspace_git import (
    get_current_branch_name,
    get_full_status,
    get_latest_commit_sha,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.repo_config import get_repo_flag
from mcp_coder.workflow_steps.ci import check_and_fix_ci
from mcp_coder.workflow_steps.commit import (
    BRANCH_MOVED_NEXT_STEP,
    PushRejectedError,
    check_formatter_config,
    commit_changes,
    push_changes,
    run_formatters,
)
from mcp_coder.workflow_steps.rebase import (
    WARN_REASONS,
    _attempt_rebase_and_push,
    rebase_outcome_line,
)
from mcp_coder.workflow_utils.failure_handling import (
    CommentField,
    GuardOutcome,
    exception_summary,
    format_elapsed_time,
    llm_failure_reason,
    run_guarded,
)
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.task_tracker import get_step_progress, get_step_states

from .blocked import append_detail, read_and_clear_blocked
from .check_loop import CheckOutcome, check_and_fix, rescue_commit
from .constants import (
    MAX_NO_CHANGE_RETRIES,
    PR_INFO_DIR,
    implement_label,
)
from .definition import comment_parts
from .failure_reporting import Progress, _fail
from .finalisation import run_finalisation
from .prerequisites import check_git_clean, check_main_branch, check_prerequisites
from .task_processing import process_task_with_retry
from .task_tracker_prep import (
    TrackerPrepError,
    log_progress_summary,
    prepare_task_tracker,
)

# Setup logger
logger = logging.getLogger(__name__)


def _log_tracker_overview(project_dir: Path) -> None:
    """Log the Tracker: counts and one line per step done before this run.

    Best-effort: an unreadable tracker logs at DEBUG and never fails the run.

    Args:
        project_dir: Path to the project directory
    """
    try:
        states = get_step_states(str(project_dir / PR_INFO_DIR))
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.debug("Could not read the tracker step states: %s", exc)
        return
    if not states:
        return
    done = [number for number, _, is_done in states if is_done]
    total = len(states)
    logger.log(
        OUTPUT,
        "Tracker: %d steps, %d done, %d open",
        total,
        len(done),
        total - len(done),
    )
    for number in done:
        logger.log(
            OUTPUT, "%s: done in an earlier run", implement_label((number, total))
        )


def _final_check_failure(checks: CheckOutcome) -> tuple[str, str]:
    """Map a non-clean final-check outcome to a failure reason and message.

    Args:
        checks: The final check's outcome; its status is not ``clean``.

    Returns:
        (failure reason, message) for the "Final checks" stage.
    """
    if checks.status == "cap":
        # The detail carries the real turn count: the loop can cap early
        return "checks_exhausted", checks.detail
    if checks.status == "error":
        return "check_error", checks.detail
    if checks.status == "blocked":
        logger.error("Implementation blocked: %s", checks.detail)
        return "blocked", checks.detail
    if checks.status == "auth":
        # The detail already carries the error text and any blocked marker
        return "auth", checks.detail
    return checks.status, append_detail(
        "LLM failure during final checks", checks.detail
    )


def run_implement_workflow(  # noqa: C901  # complexity baseline, #1887
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
) -> int:
    """Main workflow orchestration function - processes all implementation tasks in sequence.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        update_issue_labels: If True, update GitHub issue labels on success/failure
        post_issue_comments: If True, post comments on the issue on failure

    Returns:
        int: Exit code (0 for success, 1 for error)

    Note:
        Coordinates the full workflow from prerequisites through task completion.
        The prerequisite checks and rebase run *before* the safety net (unlabeled,
        as before); everything after is wrapped in :func:`run_guarded`, which nets
        SIGTERM / unexpected exits into the general ``implementing_failed`` label.
    """
    logger.info(f"Starting implement workflow for project: {project_dir}")

    start_time = time.time()

    # Step 1: Check git status and prerequisites (early returns, no safety net needed)
    with log_phase("prerequisites") as phase:
        # Short-circuit: the checks run in order and stop at the first failure
        ok = (
            check_git_clean(project_dir)
            and check_main_branch(project_dir)
            and check_prerequisites(project_dir)
        )
        if not ok:
            phase.fail()
    if not ok:
        return 1

    # Step 1.5: Attempt rebase onto parent branch (never blocks workflow)
    rebase_outcome = _attempt_rebase_and_push(project_dir)
    if not rebase_outcome.ok:
        level = logging.WARNING if rebase_outcome.reason in WARN_REASONS else OUTPUT
        # No reset after a failed push: the local branch stays rebased, unpushed.
        tail = (
            "continuing"
            if rebase_outcome.reason == "push_failed"
            else "continuing without rebase"
        )
        logger.log(
            level,
            "%s; %s",
            rebase_outcome_line(rebase_outcome, None, "Before implementing: "),
            tail,
        )

    # Mutable per-run task counter, plus a `fail` binding that carries the
    # shared per-run failure context so each deliberate failure site only
    # supplies its reason/stage/message.
    progress = Progress()
    fail = partial(
        _fail,
        project_dir,
        start_time=start_time,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )

    def abort_checks(reason: str, *, stage: str, message: str) -> int:
        # Every check-stage abort first commits and pushes the work in the
        # tree, so it survives a discarded checkout. The original reason wins.
        rescue = rescue_commit(project_dir, reason)
        return fail(reason, stage=stage, message=message, work_saved=rescue)

    def body() -> int:  # noqa: C901  # complexity baseline, #1887
        formatter_err = check_formatter_config(project_dir, warn_legacy_key=True)
        if formatter_err:
            return fail(
                "general", stage="Formatter configuration", message=formatter_err
            )

        # Step 2: Prepare task tracker if needed
        with log_phase("task_tracker_prep") as phase:
            try:
                prepare_task_tracker(project_dir, provider, mcp_config, settings_file)
            except TrackerPrepError as exc:
                phase.fail()
                return fail(exc.reason, stage=exc.stage, message=str(exc))

        # Step 3: Show initial progress summary
        log_progress_summary(project_dir)
        _log_tracker_overview(project_dir)

        try:
            pr_info_path = str(project_dir / PR_INFO_DIR)
            step_progress = get_step_progress(pr_info_path)
            for step in step_progress.values():
                step_total = step["total"]
                # Type narrowing for mypy: step totals are always ints.
                assert isinstance(step_total, int)  # noqa: S101
                progress.total += step_total
        except (  # noqa: S110 -- progress total is cosmetic; the loop cap has a floor
            Exception
        ):  # pylint: disable=broad-exception-caught
            pass

        # Step 4: Process all incomplete tasks in a bounded loop. The cap is a
        # backstop, not a bound: one round can complete a whole step, so rounds
        # are far fewer than `progress.total` (which counts every checkbox,
        # completed ones included). `for ... else` keeps the cap structural -
        # the `else` fires exactly when the `no_tasks` break never did.
        round_cap = max(progress.total + 10, 20)
        for _ in range(round_cap):
            outcome = process_task_with_retry(
                project_dir, provider, mcp_config, settings_file
            )

            if not outcome.success:
                if outcome.reason == "no_tasks":
                    # Legitimate completion - no more tasks
                    break
                # A check-stage abort rescues the work in the tree first
                task_fail = abort_checks if outcome.checks_failed else fail
                if outcome.reason == "blocked":
                    # The agent reported it could not proceed - terminal, no retry.
                    # Logged unconditionally: comment posting can be off, and the
                    # reason text is the whole point of this exit.
                    logger.error("Implementation blocked: %s", outcome.detail)
                    return task_fail(
                        "blocked",
                        stage="Task implementation",
                        message=outcome.detail,
                    )
                if outcome.reason == "timeout":
                    # LLM timeout during task processing
                    return task_fail(
                        "timeout",
                        stage="Task implementation",
                        message=append_detail(
                            "LLM timed out during task processing", outcome.detail
                        ),
                    )
                if outcome.reason == "mcp_unavailable":
                    # A required MCP server was unavailable during task processing
                    return task_fail(
                        "mcp_unavailable",
                        stage="Task implementation",
                        message=append_detail(
                            "MCP servers unavailable during task processing",
                            outcome.detail,
                        ),
                    )
                if outcome.reason == "auth":
                    # The LLM rejected the credentials; the detail is the error text
                    return task_fail(
                        "auth",
                        stage="Task implementation",
                        message=outcome.detail,
                    )
                if outcome.reason == "no_changes_after_retries":
                    # Task produced no changes after all retry attempts
                    return fail(
                        "no_changes_after_retries",
                        stage="Task implementation",
                        message=(
                            f"Task produced no file changes after"
                            f" {MAX_NO_CHANGE_RETRIES} retry attempts"
                        ),
                    )
                if outcome.reason == "no_progress_after_retries":
                    # At least one attempt changed files, but no checkbox was ticked
                    msg = (
                        f"No task was completed after {MAX_NO_CHANGE_RETRIES}"
                        f" attempts (at least one attempt changed files, but no"
                        f" checkbox in pr_info/TASK_TRACKER.md was ticked)"
                    )
                    if outcome.detail:
                        msg += f" — last task: {outcome.detail}"
                    return fail(
                        "no_progress_after_retries",
                        stage="Task implementation",
                        message=msg,
                    )
                if outcome.reason == "error":
                    # Error occurred during task processing. A plain fallback,
                    # not append_detail: "(agent reported: ...)" is the wrong
                    # framing for e.g. an unreadable tracker. An error from the
                    # check stage (tool timeout, missing tool) is check_error.
                    return task_fail(
                        "check_error" if outcome.checks_failed else "general",
                        stage="Task implementation",
                        message=outcome.detail or "Task processing failed",
                    )

            progress.completed += 1
            logger.info(f"Completed {progress.completed} task(s). Checking for more...")

            # Show updated progress after each task
            log_progress_summary(project_dir, logging.DEBUG)
        else:
            return fail(
                "general",
                stage="Task implementation",
                message=f"Stopped after {round_cap} rounds without completing all tasks",
            )

        # Step 5: Run the final check over the implement_final binding - a gate
        logger.log(OUTPUT, "%s: final checks", implement_label())
        env_vars = prepare_llm_environment(project_dir)

        # Use step number 0 for final checks conversation
        try:
            checks = check_and_fix(
                project_dir,
                0,
                provider,
                env_vars,
                mcp_config,
                settings_file,
                entry="implement_final",
            )
        finally:
            # The fix turns run their own LLM sessions, so drop any marker
            # left behind: it must never reach the commit below nor poison
            # the next run at check_git_clean / prepare_task_tracker.
            marker = read_and_clear_blocked(project_dir)
        if checks.status == "clean" and marker:
            checks = CheckOutcome("blocked", marker)
        if checks.status != "clean":
            reason, message = _final_check_failure(checks)
            return abort_checks(reason, stage="Final checks", message=message)

        # Format code after check fixes
        if not run_formatters(project_dir):
            logger.error("Formatting failed after final checks")
            return fail(
                "general",
                stage="Post-implementation formatting",
                message="Formatting failed after final checks",
            )

        # Commit check fixes if any changes were made.
        status = get_full_status(project_dir)
        all_changes = status["staged"] + status["modified"] + status["untracked"]

        if all_changes:
            logger.info("Committing final check fixes...")
            if not commit_changes(
                project_dir,
                provider,
                mcp_config=mcp_config,
                settings_file=settings_file,
            ):
                logger.error("Failed to commit final check fixes")
                return fail(
                    "general",
                    stage="Post-implementation commit",
                    message="Failed to commit final check fixes",
                )

            if not push_changes(project_dir):
                logger.error("Failed to push final check fixes")
                return fail(
                    "general",
                    stage="Post-implementation commit",
                    message="Failed to push final check fixes",
                )
        else:
            logger.info("No changes from final checks - skipping commit")

        # Step 5.5: Run finalisation to complete any remaining tasks
        try:
            finalisation_success = run_finalisation(
                project_dir,
                provider,
                mcp_config,
                settings_file,
            )
        except LLMAuthError as exc:
            return fail("auth", stage="Finalisation", message=exception_summary(exc))
        if not finalisation_success:
            logger.warning("Finalisation encountered issues - continuing anyway")

        # Step 5.6: Check CI pipeline and auto-fix if needed
        current_branch = get_current_branch_name(project_dir)
        if current_branch:
            logger.log(OUTPUT, "%s: CI check", implement_label())
            # The shared CI step re-raises the typed LLM failures from the
            # analysis phase, and auth from the fix phase too; categorize them here.
            try:
                ci_success = check_and_fix_ci(
                    project_dir=project_dir,
                    branch=current_branch,
                    provider=provider,
                    mcp_config=mcp_config,
                    settings_file=settings_file,
                    # Wait for the run of the commit just pushed, not the newest run.
                    expected_sha=get_latest_commit_sha(project_dir),
                )
            except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError) as exc:
                # Fallback keeps mypy happy; the reason is non-None for these types.
                reason = llm_failure_reason(exc) or "general"
                message = (
                    exception_summary(exc)
                    if reason == "auth"
                    else "LLM failure during CI failure analysis"
                )
                return fail(reason, stage="CI pipeline analysis", message=message)
            except PushRejectedError as exc:
                return fail(
                    "branch_moved",
                    stage="CI pipeline fix",
                    message=str(exc),
                    next_step=(
                        f"{BRANCH_MOVED_NEXT_STEP} Then set `status-05:plan-ready`."
                    ),
                )
            if not ci_success:
                logger.error("CI check failed after maximum fix attempts")
                return fail(
                    "ci_fix_exhausted",
                    stage="CI pipeline fix",
                    message="CI check failed after maximum fix attempts",
                )
        else:
            logger.error("Could not determine current branch - skipping CI check")

        # Step 6: Success label transition
        rc = 0
        if update_issue_labels:
            to_label_id = (
                "code_review_bot"
                if get_repo_flag(project_dir, "auto_review_implementation")
                else "code_review"
            )
            rc = apply_final_label(project_dir, "implementing", to_label_id)
        if rc != 0:
            # The end line claims success; a failed final label is no success
            return rc

        # Step 7: End line with the total duration
        elapsed = format_elapsed_time(time.time() - start_time)
        if progress.completed > 0:
            logger.log(
                OUTPUT,
                "Implement workflow completed successfully! "
                "Processed %d task(s) in %s.",
                progress.completed,
                elapsed,
            )
            log_progress_summary(project_dir, logging.DEBUG)
        else:
            logger.log(
                OUTPUT,
                "No incomplete implementation tasks found - workflow complete in %s.",
                elapsed,
            )

        return 0

    def build_comment(
        _outcome: GuardOutcome,
    ) -> tuple[list[CommentField], str | None]:
        # Net (SIGTERM / unexpected exit) comment: same Category / tracker
        # Progress / Uncommitted Changes parts as the deliberate path.
        return comment_parts("general", project_dir)

    return run_guarded(
        body,
        project_dir=project_dir,
        from_label_id="implementing",
        general_category="implementing_failed",
        workflow_title="Implementation",
        build_comment=build_comment,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )
