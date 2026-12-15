"""Task processing functions for implement workflow.

This module contains functions for processing individual implementation tasks,
including LLM integration, check fixes, formatting, and git operations.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError, prompt_llm
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.llm.storage.session_storage import store_session
from mcp_coder.mcp_workspace_git import get_full_status
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
from mcp_coder.utils.toolkit_runner import bash_grants_of, llm_permissions
from mcp_coder.workflow_steps.commit import (
    commit_changes,
    push_changes,
    run_formatters,
)
from mcp_coder.workflow_utils.failure_handling import (
    exception_summary,
    llm_failure_reason,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.task_tracker import (
    TaskTrackerError,
    get_incomplete_tasks,
    get_incomplete_tasks_and_step,
)

from .blocked import read_and_clear_blocked
from .check_loop import CheckOutcome, check_and_fix
from .constants import (
    COMMIT_MESSAGE_FILE,
    LLM_INACTIVITY_TIMEOUT_SECONDS,
    MAX_NO_CHANGE_RETRIES,
    PR_INFO_DIR,
    implement_label,
)
from .failure_reporting import append_detail

# Setup logger
logger = logging.getLogger(__name__)

RETRY_REMINDER = (
    "\n\n⚠️ Previous attempt produced NO file changes. "
    "If the task is already complete AND you saw its checks pass, tick the "
    "checkbox [ ] → [x] in pr_info/TASK_TRACKER.md — that file edit IS the "
    "deliverable. If the task genuinely needs code, do the work now. "
    "If something blocks you from either, write one line to "
    "pr_info/.blocked.txt saying what, and stop."
)

NO_PROGRESS_REMINDER = (
    "\n\n⚠️ The previous attempt changed files but did not complete any task in "
    "pr_info/TASK_TRACKER.md — no checkbox went from [ ] to [x]. Writing notes, "
    "logs or prose into a step or plan file is NOT progress and is NOT a way to "
    "report a problem. Either do the work and tick the box, or — if something "
    "blocks you — write one line to pr_info/.blocked.txt saying what blocks you, "
    "and stop."
)

RETRY_REMINDERS: dict[str, str] = {
    "no_changes": RETRY_REMINDER,
    "no_progress": NO_PROGRESS_REMINDER,
}


@dataclass(frozen=True)
class TaskOutcome:
    """Result of one implementation task attempt.

    Attributes:
        success: True if the task completed successfully.
        reason: Category key the orchestrator maps to a failure label.
        detail: Free-text explanation accompanying the category, if any.
        checks_failed: True if the attempt aborted in the per-task check stage.
    """

    success: bool
    reason: str
    detail: str = ""
    checks_failed: bool = False


def _count_incomplete_tasks(project_dir: Path) -> int:
    """Count incomplete non-meta tasks.

    TaskTrackerError propagates if the tracker is unreadable.

    Args:
        project_dir: Path to the project directory

    Returns:
        Number of incomplete non-meta tasks.
    """
    return len(
        get_incomplete_tasks(str(project_dir / PR_INFO_DIR), exclude_meta_tasks=True)
    )


def _cleanup_commit_message_file(project_dir: Path) -> None:
    """Remove stale commit message file from previous failed runs."""
    commit_msg_path = project_dir / COMMIT_MESSAGE_FILE
    if commit_msg_path.exists():
        commit_msg_path.unlink()
        logger.debug("Cleaned up stale commit message file")


def process_single_task(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    attempt: int = 1,
    previous_reason: str | None = None,
) -> TaskOutcome:
    """Process a single implementation task.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        attempt: 1-based attempt number; appends retry reminder when > 1
        previous_reason: Reason the previous attempt returned; selects which
            retry reminder is appended when attempt > 1

    Returns:
        TaskOutcome where:
        - success: True if task completed successfully
        - reason: 'completed' | 'no_tasks' | 'no_changes' | 'no_progress'
          | 'blocked' | 'error' | 'timeout' | 'mcp_unavailable' | 'auth'. The
          typed LLM failures (inactivity timeout, MCP servers unavailable,
          rejected credentials) are categorized here into their reason strings
          so the orchestrator can map them to a failure label; they, 'blocked'
          and 'error' can also come from the check stage. Checks still
          reporting findings at the fix-turn cap do not fail the task.
          'no_progress' means files changed (and were committed) but the
          incomplete-task count did not decrease.
        - detail: free-text explanation; carries the blocked marker text for
          the 'blocked', 'timeout' and 'mcp_unavailable' reasons, the error
          text (plus any blocked marker) for 'auth', the task name for
          'no_progress', the exception text for an LLM call that raised
          ('error'), the tracker fault for an unreadable tracker ('error')
          and the check error ('error'), else empty.
    """
    # Cleanup stale files from previous failed runs
    _cleanup_commit_message_file(project_dir)
    # Drop a stale blocked marker from a previous failed run
    read_and_clear_blocked(project_dir)

    # Prepare environment variables for LLM subprocess
    env_vars = prepare_llm_environment(project_dir)

    # One tracker read both selects the task and snapshots the progress-gate count
    logger.info("Checking for incomplete tasks...")
    try:
        incomplete_tasks, step = get_incomplete_tasks_and_step(
            str(project_dir / PR_INFO_DIR), exclude_meta_tasks=True
        )
    except TaskTrackerError as e:
        logger.error(f"Cannot read task tracker: {e}")
        return TaskOutcome(False, "error", f"Cannot read pr_info/TASK_TRACKER.md: {e}")
    except Exception as e:  # pylint: disable=broad-exception-caught
        # OSError / UnicodeDecodeError from the file read are not TaskTrackerError
        logger.error(f"Cannot read task tracker: {e}")
        return TaskOutcome(
            False,
            "error",
            f"Cannot read pr_info/TASK_TRACKER.md: unexpected {type(e).__name__}: {e}",
        )
    if not incomplete_tasks:
        logger.info("No incomplete implementation tasks found (meta-tasks excluded)")
        return TaskOutcome(False, "no_tasks")
    next_task = incomplete_tasks[0]
    tasks_before = len(incomplete_tasks)
    # The tracker's step feeds the commit label, store_session and check_and_fix;
    # with no step found the number falls back to 1, never 0
    step_num = step[0] if step else 1
    commit_label = implement_label((step[0], step[1]) if step else None)
    if attempt == 1:
        # Start line: one per task, retries do not repeat it
        logger.log(OUTPUT, "%s: %s", commit_label, step[2] if step else next_task)
    if step or attempt > 1:
        # Without a step the start line already names the task
        logger.info(f"Found next task: {next_task}")

    with log_phase("task", step=step_num) as phase:
        outcome = _run_task(
            project_dir,
            provider,
            mcp_config=mcp_config,
            settings_file=settings_file,
            attempt=attempt,
            previous_reason=previous_reason,
            env_vars=env_vars,
            next_task=next_task,
            tasks_before=tasks_before,
            step_num=step_num,
            commit_label=commit_label,
        )
        # A retried attempt is not a failure: the next attempt decides
        retried = (
            outcome.reason in ("no_changes", "no_progress")
            and attempt < MAX_NO_CHANGE_RETRIES
        )
        if not outcome.success and not retried:
            phase.fail()
    return outcome


def _run_task(  # pylint: disable=too-many-arguments
    project_dir: Path,
    provider: str,
    *,
    mcp_config: str | None,
    settings_file: str | None,
    attempt: int,
    previous_reason: str | None,
    env_vars: dict[str, str],
    next_task: str,
    tasks_before: int,
    step_num: int,
    commit_label: str,
) -> TaskOutcome:
    """Run one task attempt: LLM turn, checks, format, commit, push, progress gate.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json
        attempt: 1-based attempt number; appends retry reminder when > 1
        previous_reason: Reason the previous attempt returned
        env_vars: Environment variables for the LLM subprocess
        next_task: The task line taken from the tracker
        tasks_before: Incomplete-task count before this attempt
        step_num: Tracker step number (1 when no step was found)
        commit_label: Stage label for the commit message

    Returns:
        TaskOutcome as documented on ``process_single_task``.
    """
    loaded = _load_prompt(project_dir, provider)
    if loaded is None:
        return TaskOutcome(False, "error")
    prompt_template, bash_grants = loaded

    llm_error, llm_detail, blocked = _call_llm(
        project_dir,
        provider,
        prompt=_build_prompt(prompt_template, next_task, attempt, previous_reason),
        env_vars=env_vars,
        mcp_config=mcp_config,
        settings_file=settings_file,
        bash_grants=bash_grants,
        step_num=step_num,
        next_task=next_task,
    )
    # Branch once, BEFORE the files-changed check below. The marker is itself an
    # untracked change, so checking it later would read as "files changed ->
    # success" and commit the marker - the inverted path this exists to prevent.
    outcome = _llm_outcome(llm_error, llm_detail, blocked)
    if outcome is not None:
        return outcome

    outcome = _changes_outcome(project_dir, next_task)
    if outcome is not None:
        return outcome

    outcome = _check_outcome(
        project_dir,
        provider,
        step_num=step_num,
        env_vars=env_vars,
        mcp_config=mcp_config,
        settings_file=settings_file,
    )
    if outcome is not None:
        return outcome

    return _commit_and_gate(
        project_dir,
        provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        commit_label=commit_label,
        next_task=next_task,
        tasks_before=tasks_before,
    )


def _load_prompt(project_dir: Path, provider: str) -> tuple[str, list[str]] | None:
    """Load the filled implementation prompt template and its bash grants.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')

    Returns:
        ``(prompt_template, bash_grants)``, or None (logged) on any error.
    """
    # Step 3: Get implementation prompt template
    logger.debug("Loading implementation prompt template...")
    try:
        # Least privilege: grants only for the depths the task's work is
        # checked against, i.e. both implement bindings
        permissions = llm_permissions(
            project_dir, provider, "implement_task"
        ) + llm_permissions(project_dir, provider, "implement_final")
        bash_grants = bash_grants_of(list(dict.fromkeys(permissions)))
        template = get_prompt(
            str(PROMPTS_FILE_PATH), "Implementation Prompt Template using task tracker"
        )
        # Fill before the task line is appended: task names are never filled
        prompt_template = fill_prompt(
            template,
            {},
            resolve_prompt_slots(template, project_dir, provider, bash_grants),
        )
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error loading prompt template: {e}")
        return None
    return prompt_template, bash_grants


def _build_prompt(
    prompt_template: str, next_task: str, attempt: int, previous_reason: str | None
) -> str:
    """Combine the template with the task line and, on a retry, a reminder.

    Args:
        prompt_template: The filled implementation prompt template
        next_task: The task line taken from the tracker
        attempt: 1-based attempt number; appends retry reminder when > 1
        previous_reason: Reason the previous attempt returned

    Returns:
        The full prompt sent to the LLM.
    """
    full_prompt = f"""{prompt_template}

Current task from TASK_TRACKER.md: {next_task}

Please implement this task step by step."""

    if attempt > 1:
        full_prompt += RETRY_REMINDERS.get(
            previous_reason or "no_changes", RETRY_REMINDER
        )
    return full_prompt


def _call_llm(  # pylint: disable=too-many-arguments
    project_dir: Path,
    provider: str,
    *,
    prompt: str,
    env_vars: dict[str, str],
    mcp_config: str | None,
    settings_file: str | None,
    bash_grants: list[str],
    step_num: int,
    next_task: str,
) -> tuple[str | None, str, str | None]:
    """Run the task's LLM turn and store its session.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        prompt: The full prompt sent to the LLM
        env_vars: Environment variables for the LLM subprocess
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json
        bash_grants: Bash permissions granted to the LLM
        step_num: Tracker step number (1 when no step was found)
        next_task: The task line taken from the tracker

    Returns:
        ``(llm_error, llm_detail, blocked)``: the failure reason or None, its
        detail text, and the blocked marker text read after the turn, if any.
    """
    # Step 5: Call LLM with prompt
    logger.info("Calling LLM for implementation...")
    llm_error: str | None = None
    llm_detail = ""
    try:
        branch_name = get_branch_name_for_logging(str(project_dir))
        llm_response = prompt_llm(
            prompt,
            provider=provider,
            # Tool-using site (implement task): inactivity budget, not wall-clock.
            timeout=LLM_INACTIVITY_TIMEOUT_SECONDS,
            env_vars=env_vars,
            project_dir=str(project_dir),
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            bash_grants=bash_grants,
            step_name=f"step_{step_num}",
        )
        response = llm_response["text"]

        if not response or not response.strip():
            logger.error("LLM returned empty response")
            logger.debug(f"Response was: {repr(response)}")
            llm_error = "error"
        else:
            logger.info("LLM response received successfully")

            try:
                store_session(
                    response_data=llm_response,
                    prompt=prompt,
                    store_path=str(project_dir / ".mcp-coder" / "implement_sessions"),
                    step_name=f"step_{step_num}",
                    branch_name=branch_name,
                )
            except Exception as store_err:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
                logger.warning("Failed to store implement session: %s", store_err)

    except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError) as e:
        # Categorize the typed LLM failures (see `llm_failure_reason`) into
        # stable workflow reasons so the orchestrator can map them to a
        # failure label. Fallback keeps mypy happy; llm_failure_reason is
        # non-None for these exception types.
        llm_error = llm_failure_reason(e) or "error"
        if llm_error == "auth":
            llm_detail = exception_summary(e)
        logger.error("LLM call failed (%s) for task: %s", llm_error, next_task)
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error calling LLM: {e}")
        llm_error = "error"
        llm_detail = str(e)
    finally:
        # Read in `finally` so no exit path can leave the marker on disk: a
        # stale marker breaks the next run at check_git_clean and
        # prepare_task_tracker.
        blocked = read_and_clear_blocked(project_dir)
    return llm_error, llm_detail, blocked


def _llm_outcome(
    llm_error: str | None, llm_detail: str, blocked: str | None
) -> TaskOutcome | None:
    """Map the LLM turn's failure and blocked marker to an outcome.

    Args:
        llm_error: Failure reason of the LLM turn, or None
        llm_detail: Detail text accompanying the failure
        blocked: Blocked marker text read after the turn, if any

    Returns:
        The 'auth' / 'timeout' / 'mcp_unavailable' / 'blocked' / error
        outcome, or None when the turn succeeded and left no marker.
    """
    if llm_error == "auth":
        return TaskOutcome(False, "auth", append_detail(llm_detail, blocked or ""))
    if llm_error in ("timeout", "mcp_unavailable"):
        return TaskOutcome(False, llm_error, blocked or "")
    if blocked:
        # No log here: read_and_clear_blocked already logged the reason at
        # WARNING, and core.py logs it at ERROR when it routes the outcome.
        return TaskOutcome(False, "blocked", blocked)
    if llm_error:
        return TaskOutcome(False, llm_error, llm_detail)
    return None


def _changes_outcome(project_dir: Path, next_task: str) -> TaskOutcome | None:
    """Stop the attempt when the LLM turn changed no files.

    Args:
        project_dir: Path to the project directory
        next_task: The task line taken from the tracker

    Returns:
        A 'no_changes' outcome, an 'error' outcome when the status read
        fails, or None when files changed.
    """
    # Step 6: Check if any files were actually changed
    try:
        status = get_full_status(project_dir)
        all_changes = status["staged"] + status["modified"] + status["untracked"]

        if not all_changes:
            logger.info(f"No files were changed for task: {next_task}")
            logger.info(
                "This might indicate the task is already complete or the LLM didn't make changes"
            )
            logger.info("Skipping commit/push for this task")
            return TaskOutcome(False, "no_changes")
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error checking file changes: {e}")
        return TaskOutcome(False, "error")
    return None


def _check_outcome(  # pylint: disable=too-many-arguments
    project_dir: Path,
    provider: str,
    *,
    step_num: int,
    env_vars: dict[str, str],
    mcp_config: str | None,
    settings_file: str | None,
) -> TaskOutcome | None:
    """Run the implement_task checks and their fix loop.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        step_num: Tracker step number (1 when no step was found)
        env_vars: Environment variables for the LLM subprocess
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json

    Returns:
        A failure outcome with ``checks_failed=True``, or None when the
        checks are clean or still report findings at the fix-turn cap.
    """
    # Step 7: Run the implement_task checks and their fix loop
    try:
        checks = check_and_fix(
            project_dir,
            step_num,
            provider,
            env_vars,
            mcp_config,
            settings_file,
            entry="implement_task",
        )
    finally:
        # Safety net: the fix turns clear their own marker, but none may
        # survive into the commit below
        marker = read_and_clear_blocked(project_dir)
    if checks.status in ("clean", "cap") and marker:
        checks = CheckOutcome("blocked", marker)
    if checks.status == "cap":
        logger.warning(
            "Per-task checks still report findings - committing and continuing"
        )
    elif checks.status != "clean":
        return TaskOutcome(False, checks.status, checks.detail, checks_failed=True)
    return None


def _commit_and_gate(  # pylint: disable=too-many-arguments
    project_dir: Path,
    provider: str,
    *,
    mcp_config: str | None,
    settings_file: str | None,
    commit_label: str,
    next_task: str,
    tasks_before: int,
) -> TaskOutcome:
    """Format, commit and push the changes, then apply the progress gate.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json
        commit_label: Stage label for the commit message
        next_task: The task line taken from the tracker
        tasks_before: Incomplete-task count before this attempt

    Returns:
        'completed', 'no_progress' (task name as detail) or 'error'.
    """
    # Step 8: Run formatters
    if not run_formatters(project_dir):
        return TaskOutcome(False, "error")

    # Step 9: Commit changes (same session params as the step's main LLM call)
    if not commit_changes(
        project_dir,
        provider,
        mcp_config=mcp_config,
        settings_file=settings_file,
        label=commit_label,
    ):
        return TaskOutcome(False, "error")

    # Step 10: Push changes to remote
    if not push_changes(project_dir):
        return TaskOutcome(False, "error")

    # Progress gate: files changing is not enough, a task must have been ticked
    tasks_after: int | None
    try:
        tasks_after = _count_incomplete_tasks(project_dir)
    except Exception:  # pylint: disable=broad-exception-caught
        # An unreadable tracker after the round is no progress, not a crash
        tasks_after = None
    if tasks_after is None or tasks_after >= tasks_before:
        logger.warning(
            f"No progress on task: {next_task} "
            f"(incomplete tasks before={tasks_before}, after={tasks_after})"
        )
        return TaskOutcome(False, "no_progress", next_task)

    logger.info(f"Task completed successfully: {next_task}")
    return TaskOutcome(True, "completed")


def process_task_with_retry(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
) -> TaskOutcome:
    """Process a single task with bounded retry on zero-change results.

    Calls process_single_task up to MAX_NO_CHANGE_RETRIES times.
    Retries on "no_changes" and "no_progress". Timeouts and errors propagate
    immediately.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.

    Returns:
        TaskOutcome whose reason may be:
        - 'completed' | 'no_tasks' | 'blocked' | 'error' | 'timeout' |
          'mcp_unavailable' | 'auth' (from process_single_task, returned
          unchanged)
        - 'no_changes_after_retries' (every attempt produced zero changes)
        - 'no_progress_after_retries' (at least one attempt changed files
          without completing a task)
    """
    terminal = "no_changes_after_retries"
    last_detail = ""
    previous_reason: str | None = None
    for attempt in range(1, MAX_NO_CHANGE_RETRIES + 1):
        outcome = process_single_task(
            project_dir,
            provider,
            mcp_config=mcp_config,
            settings_file=settings_file,
            attempt=attempt,
            previous_reason=previous_reason,
        )
        if outcome.reason not in ("no_changes", "no_progress"):
            return outcome
        if outcome.reason == "no_progress":
            # Sticky: the more informative reason wins over a later no_changes
            terminal = "no_progress_after_retries"
        if outcome.detail:
            # Sticky too: a zero-change attempt carries no detail and must not
            # erase the task name a no_progress attempt supplied
            last_detail = outcome.detail
        previous_reason = outcome.reason
        logger.warning(
            f"No progress on attempt {attempt}/{MAX_NO_CHANGE_RETRIES}"
            f" ({outcome.reason})"
        )
    return TaskOutcome(False, terminal, last_detail)
