"""The implement workflow script and its entry point.

The script holds step order and business decisions only; its steps
(:mod:`.steps`) do the work and the workflow runtime reports the outcome.
"""

import logging
import time
from pathlib import Path

from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext, run_workflow

from .definition import IMPLEMENT, ImplementResult
from .steps import (
    abort_after_checks,
    check_ci,
    commit_check_fixes,
    final_checks_abort,
    finalise,
    format_after_checks,
    implement_next_task,
    implement_result,
    log_start_progress,
    prepare_tracker,
    prerequisites_ok,
    rebase_onto_parent,
    report_task_done,
    require_formatter_config,
    run_final_checks,
    task_abort,
)

logger = logging.getLogger(__name__)


def implement(run: RunContext) -> ImplementResult:
    """Implement every open task of the tracker, then check, finalise and CI.

    The round cap is a backstop, not a bound: one round can complete a whole
    step, so rounds are far fewer than the checkbox total (which counts
    completed ones too). ``for ... else`` keeps the cap structural - the
    ``else`` fires exactly when the ``no_tasks`` break never did.

    Args:
        run: The run context.

    Returns:
        The number of tasks completed in this run.

    Raises:
        WorkflowAbort: From the step that failed, or ``general`` when the
            round cap is reached.
    """
    require_formatter_config(run)
    prepare_tracker(run)
    round_cap = max(log_start_progress(run) + 10, 20)
    completed = 0
    for _ in range(round_cap):
        outcome = implement_next_task(run)
        if outcome.reason == "no_tasks":
            break
        if not outcome.success:
            abort = task_abort(outcome)
            if outcome.checks_failed:
                abort_after_checks(run, abort)
            raise abort
        completed += 1
        report_task_done(run, completed)
    else:
        raise WorkflowAbort(
            "general",
            "Task implementation",
            f"Stopped after {round_cap} rounds without completing all tasks",
        )
    checks = run_final_checks(run)
    if checks.status != "clean":
        abort_after_checks(run, final_checks_abort(checks))
    format_after_checks(run)
    commit_check_fixes(run)
    finalise(run)
    check_ci(run)
    return implement_result(run, completed)


def run_implement_workflow(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
) -> int:
    """Process all implementation tasks in sequence.

    The prerequisite checks and the rebase run before the workflow runtime:
    a failure there has no label and no comment.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        update_issue_labels: If True, update GitHub issue labels on success/failure
        post_issue_comments: If True, post comments on the issue on failure

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    logger.info(f"Starting implement workflow for project: {project_dir}")
    run = RunContext(
        project_dir=project_dir,
        issue_number=None,
        provider=provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        start_time=time.time(),
        definition=IMPLEMENT,
    )
    if not prerequisites_ok(run):
        return 1
    rebase_onto_parent(run)
    return run_workflow(run, implement)
