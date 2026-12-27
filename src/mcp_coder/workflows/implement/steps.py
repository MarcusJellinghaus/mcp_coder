"""Steps of the implement workflow.

Each script step takes the run context, calls a technical helper and returns
its result or raises :class:`WorkflowAbort`. Steps never return exit codes and
never touch labels or comments; the workflow runtime reports an abort.

The entry-point steps :func:`prerequisites_ok` and :func:`rebase_onto_parent`
run before the runtime and never raise :class:`WorkflowAbort`.
"""

import logging
from collections.abc import Callable
from typing import NoReturn

from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.mcp_workspace_git import (
    get_current_branch_name,
    get_full_status,
    get_latest_commit_sha,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps import commit
from mcp_coder.workflow_steps.ci import check_and_fix_ci
from mcp_coder.workflow_steps.commit import (
    BRANCH_MOVED_NEXT_STEP,
    PushRejectedError,
    commit_changes,
    push_changes,
    run_formatters,
)
from mcp_coder.workflow_steps.rebase import (
    WARN_REASONS,
    attempt_rebase_and_push,
    rebase_outcome_line,
)
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowAbort,
    exception_summary,
    llm_failure_reason,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.runtime import RunContext, log_step

from .blocked import append_detail, read_and_clear_blocked
from .check_loop import CheckOutcome, check_and_fix, rescue_commit
from .constants import MAX_NO_CHANGE_RETRIES
from .definition import ImplementResult
from .finalisation import run_finalisation
from .prerequisites import check_git_clean, check_main_branch, check_prerequisites
from .task_processing import TaskOutcome, process_task_with_retry
from .task_tracker_prep import (
    TrackerPrepError,
    count_tracker_tasks,
    log_progress_summary,
    log_tracker_overview,
    prepare_task_tracker,
)

logger = logging.getLogger(__name__)

_TASK_STAGE = "Task implementation"
_FINAL_CHECKS_STAGE = "Final checks"
_COMMIT_STAGE = "Post-implementation commit"


def _no_progress_message(detail: str) -> str:
    """Return the message of a ``no_progress_after_retries`` task outcome."""
    message = (
        f"No task was completed after {MAX_NO_CHANGE_RETRIES}"
        f" attempts (at least one attempt changed files, but no"
        f" checkbox in pr_info/TASK_TRACKER.md was ticked)"
    )
    if detail:
        message += f" — last task: {detail}"
    return message


# Failed task outcome reason -> builder of the abort message from its detail.
# `error` uses a plain fallback, not append_detail: "(agent reported: ...)" is
# the wrong framing for e.g. an unreadable tracker.
_TASK_MESSAGES: dict[str, Callable[[str], str]] = {
    "blocked": lambda detail: detail,
    "auth": lambda detail: detail,
    "timeout": lambda detail: append_detail(
        "LLM timed out during task processing", detail
    ),
    "mcp_unavailable": lambda detail: append_detail(
        "MCP servers unavailable during task processing", detail
    ),
    "no_changes_after_retries": lambda _detail: (
        f"Task produced no file changes after {MAX_NO_CHANGE_RETRIES} retry attempts"
    ),
    "no_progress_after_retries": _no_progress_message,
    "error": lambda detail: detail or "Task processing failed",
}


def prerequisites_ok(run: RunContext) -> bool:
    """Check the git state and the implement prerequisites.

    Entry-point step: runs before the runtime, so a failure has no label and
    no comment. The checks run in order and stop at the first failure.

    Args:
        run: The run context.

    Returns:
        True when every check passed.
    """
    project_dir = run.project_dir
    with log_phase("prerequisites") as phase:
        ok = (
            check_git_clean(project_dir)
            and check_main_branch(project_dir)
            and check_prerequisites(project_dir)
        )
        if not ok:
            phase.fail()
    return ok


def rebase_onto_parent(run: RunContext) -> None:
    """Try to rebase onto the parent branch and push; never blocks the run.

    Args:
        run: The run context.
    """
    rebase_outcome = attempt_rebase_and_push(run.project_dir)
    if rebase_outcome.ok:
        return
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


def require_formatter_config(run: RunContext) -> None:
    """Stop the run when the formatter configuration cannot be used.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``general`` when the formatter config has an error.
    """  # noqa: DOC502 - raised by the shared step
    commit.require_formatter_config(
        run, reason="general", stage="Formatter configuration"
    )


def prepare_tracker(run: RunContext) -> None:
    """Populate or repair the task tracker when needed.

    The abort is raised inside the ``task_tracker_prep`` phase, which then
    ends with status ``error``.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: With the reason and stage of the tracker failure.
    """
    with log_phase("task_tracker_prep"):
        try:
            prepare_task_tracker(
                run.project_dir, run.provider, run.mcp_config, run.settings_file
            )
        except TrackerPrepError as exc:
            raise WorkflowAbort(exc.reason, exc.stage, str(exc)) from exc


def log_start_progress(run: RunContext) -> int:
    """Log the progress summary and the tracker overview at the start.

    Args:
        run: The run context.

    Returns:
        The number of checkboxes in the tracker, completed ones included.
    """
    log_progress_summary(run.project_dir)
    log_tracker_overview(run.project_dir)
    return count_tracker_tasks(run.project_dir)


def implement_next_task(run: RunContext) -> TaskOutcome:
    """Implement the next open task, with retries.

    Args:
        run: The run context.

    Returns:
        The task's outcome; reason ``no_tasks`` when none is left.
    """
    return process_task_with_retry(
        run.project_dir, run.provider, run.mcp_config, run.settings_file
    )


def report_task_done(run: RunContext, completed: int) -> None:
    """Log the completed-task count and the updated progress at DEBUG.

    Args:
        run: The run context.
        completed: Number of tasks completed in this run so far.
    """
    logger.info(f"Completed {completed} task(s). Checking for more...")
    log_progress_summary(run.project_dir, logging.DEBUG)


def task_abort(outcome: TaskOutcome) -> WorkflowAbort:
    """Map a failed task outcome to the abort the script raises.

    A ``blocked`` outcome is logged at ERROR unconditionally: comment posting
    can be off, and the reason text is the whole point of this exit. An
    ``error`` from the check stage becomes ``check_error``; an unknown reason
    becomes ``general``.

    Args:
        outcome: A failed task outcome other than ``no_tasks``.

    Returns:
        The abort for the ``Task implementation`` stage; not raised.
    """
    reason, detail = outcome.reason, outcome.detail
    if reason == "blocked":
        logger.error("Implementation blocked: %s", detail)
    build = _TASK_MESSAGES.get(reason, _TASK_MESSAGES["error"])
    if reason in _TASK_MESSAGES and reason != "error":
        mapped = reason
    elif reason == "error" and outcome.checks_failed:
        mapped = "check_error"
    else:
        mapped = "general"
    return WorkflowAbort(mapped, _TASK_STAGE, build(detail))


def abort_after_checks(run: RunContext, abort: WorkflowAbort) -> NoReturn:
    """Commit and push the work in the tree, then raise ``abort``.

    The work then survives a discarded checkout. The original reason wins:
    :func:`rescue_commit` never raises.

    Args:
        run: The run context.
        abort: The check-stage abort to raise.

    Raises:
        WorkflowAbort: ``abort`` with a ``Work saved`` field added.
    """
    rescue = rescue_commit(run.project_dir, abort.reason)
    raise WorkflowAbort(
        abort.reason,
        abort.stage,
        abort.message,
        abort.next_step,
        fields=(*abort.fields, ("Work saved", rescue)),
    )


def run_final_checks(run: RunContext) -> CheckOutcome:
    """Run the ``implement_final`` check binding with its fix loop.

    Args:
        run: The run context.

    Returns:
        The check outcome; ``blocked`` when the checks are clean but a fix
        turn left a blocked marker.
    """
    log_step(run.definition, "final_checks")
    env_vars = prepare_llm_environment(run.project_dir)
    # Use step number 0 for final checks conversation
    try:
        checks = check_and_fix(
            run.project_dir,
            0,
            run.provider,
            env_vars,
            run.mcp_config,
            run.settings_file,
            entry="implement_final",
        )
    finally:
        # The fix turns run their own LLM sessions, so drop any marker
        # left behind: it must never reach the commit below nor poison
        # the next run at check_git_clean / prepare_task_tracker.
        marker = read_and_clear_blocked(run.project_dir)
    if checks.status == "clean" and marker:
        return CheckOutcome("blocked", marker)
    return checks


def final_checks_abort(checks: CheckOutcome) -> WorkflowAbort:
    """Map a non-clean final-check outcome to the abort the script raises.

    Args:
        checks: The final check's outcome; its status is not ``clean``.

    Returns:
        The abort for the ``Final checks`` stage; not raised.
    """
    detail = checks.detail
    if checks.status == "cap":
        # The detail carries the real turn count: the loop can cap early
        return WorkflowAbort("checks_exhausted", _FINAL_CHECKS_STAGE, detail)
    if checks.status == "error":
        return WorkflowAbort("check_error", _FINAL_CHECKS_STAGE, detail)
    if checks.status == "blocked":
        logger.error("Implementation blocked: %s", detail)
        return WorkflowAbort("blocked", _FINAL_CHECKS_STAGE, detail)
    if checks.status == "auth":
        # The detail already carries the error text and any blocked marker
        return WorkflowAbort("auth", _FINAL_CHECKS_STAGE, detail)
    return WorkflowAbort(
        checks.status,
        _FINAL_CHECKS_STAGE,
        append_detail("LLM failure during final checks", detail),
    )


def format_after_checks(run: RunContext) -> None:
    """Format the code after the check fixes.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``general`` when formatting fails.
    """
    if not run_formatters(run.project_dir):
        logger.error("Formatting failed after final checks")
        raise WorkflowAbort(
            "general",
            "Post-implementation formatting",
            "Formatting failed after final checks",
        )


def commit_check_fixes(run: RunContext) -> None:
    """Commit and push the check fixes, if the tree has any changes.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``general`` when the commit or the push fails.
    """
    status = get_full_status(run.project_dir)
    if not status["staged"] + status["modified"] + status["untracked"]:
        logger.info("No changes from final checks - skipping commit")
        return
    logger.info("Committing final check fixes...")
    if not commit_changes(
        run.project_dir,
        run.provider,
        mcp_config=run.mcp_config,
        settings_file=run.settings_file,
    ):
        logger.error("Failed to commit final check fixes")
        raise WorkflowAbort(
            "general", _COMMIT_STAGE, "Failed to commit final check fixes"
        )
    if not push_changes(run.project_dir):
        logger.error("Failed to push final check fixes")
        raise WorkflowAbort(
            "general", _COMMIT_STAGE, "Failed to push final check fixes"
        )


def finalise(run: RunContext) -> None:
    """Run finalisation to complete any remaining tasks.

    The abort skips the rescue commit: after a failed push the tree is
    clean, so a rescue would only report "nothing uncommitted".

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``auth`` when the LLM rejects the credentials;
            ``general`` when finalisation fails (task tracker, LLM response,
            commit or push; the cause is logged before).
    """
    try:
        ok = run_finalisation(
            run.project_dir, run.provider, run.mcp_config, run.settings_file
        )
    except LLMAuthError as exc:
        raise WorkflowAbort("auth", "Finalisation", exception_summary(exc)) from exc
    if not ok:
        raise WorkflowAbort(
            "general",
            "Finalisation",
            "Finalisation failed (task tracker, LLM response, commit or push);"
            " see the log",
        )


def check_ci(run: RunContext) -> None:
    """Check the CI pipeline of the pushed commit and auto-fix failures.

    Skipped with an error line when the current branch is unknown.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: The LLM failure reason for the analysis stage,
            ``branch_moved`` when a fix push is rejected, or
            ``ci_fix_exhausted`` when CI still fails after the fix attempts.
    """
    branch = get_current_branch_name(run.project_dir)
    if not branch:
        logger.error("Could not determine current branch - skipping CI check")
        return
    log_step(run.definition, "ci_check")
    # The shared CI step re-raises the typed LLM failures from the
    # analysis phase, and auth from the fix phase too; categorize them here.
    try:
        ok = check_and_fix_ci(
            project_dir=run.project_dir,
            branch=branch,
            provider=run.provider,
            mcp_config=run.mcp_config,
            settings_file=run.settings_file,
            # Wait for the run of the commit just pushed, not the newest run.
            expected_sha=get_latest_commit_sha(run.project_dir),
        )
    except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError) as exc:
        # Fallback keeps mypy happy; the reason is non-None for these types.
        reason = llm_failure_reason(exc) or "general"
        message = (
            exception_summary(exc)
            if reason == "auth"
            else "LLM failure during CI failure analysis"
        )
        raise WorkflowAbort(reason, "CI pipeline analysis", message) from exc
    except PushRejectedError as exc:
        # Comment only: the banner shows no next step.
        raise WorkflowAbort(
            "branch_moved",
            "CI pipeline fix",
            str(exc),
            fields=(
                (
                    "Next step",
                    f"{BRANCH_MOVED_NEXT_STEP} Then set `status-05:plan-ready`.",
                ),
            ),
        ) from exc
    if not ok:
        logger.error("CI check failed after maximum fix attempts")
        raise WorkflowAbort(
            "ci_fix_exhausted",
            "CI pipeline fix",
            "CI check failed after maximum fix attempts",
        )


def implement_result(run: RunContext, completed: int) -> ImplementResult:
    """Return the script's result, after the final progress at DEBUG.

    Args:
        run: The run context.
        completed: Number of tasks completed in this run.

    Returns:
        The result the end line is built from.
    """
    if completed > 0:
        log_progress_summary(run.project_dir, logging.DEBUG)
    return ImplementResult(completed)
