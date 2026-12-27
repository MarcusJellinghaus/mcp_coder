"""Commit / push / format workflow steps.

Workflow-agnostic composed steps for running formatters, committing changes
(honoring a prepared commit-message file), and pushing to the remote. Moved
here from ``implement/task_processing.py`` so multiple workflows can share them.
"""

import logging
import re
from pathlib import Path

from mcp_coder.mcp_workspace_git import (
    commit_all_changes,
    get_working_tree_status,
    git_push,
)
from mcp_coder.utils.pyproject_config import (
    get_format_code,
    has_legacy_format_code_key,
)
from mcp_coder.utils.toolkit_runner import load_toolkit, run_binding, verify_toolkit
from mcp_coder.workflow_utils.commit_operations import (
    generate_commit_message_with_llm,
    parse_llm_commit_response,
    strip_claude_footers,
)
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.runtime import RunContext

from .constants import COMMIT_MESSAGE_FILE, WORKFLOW_PUSH_ATTEMPTS

# Setup logger
logger = logging.getLogger(__name__)

# Static fallback when LLM commit-message generation fails. Deliberately free
# of error detail: it lands in public git history; logs carry the diagnostics.
FALLBACK_COMMIT_MESSAGE = "chore: automated commit (message generation failed)"

PUSH_REJECTED_ERROR = "Push rejected because the branch moved on the remote"

# Do not cite an issue number in the text itself, because these comments also
# post to other repositories.
BRANCH_MOVED_NEXT_STEP = (
    "The CI fix commit was not pushed. A Jenkins run's checkout is discarded, "
    "so the fix is lost and a re-run starts from the new branch tip. If this run "
    "came from a local checkout, discard all unpushed commits before re-running, "
    "because a re-run from that checkout stops without pushing. "
    "Check the new commit on the branch."
)

# Git's own status line only: anchored so `[remote rejected]`, a hook echo
# starting `remote:`, `hint:` lines and the `cmdline:` line cannot match.
_REJECTED_STATUS_LINE = re.compile(
    r"^[ \t]*! \[rejected\] .*\((?:fetch first|non-fast-forward)\)", re.MULTILINE
)

# A stage label the LLM copied from earlier commit headers, stripped before the
# real label is added so it is never doubled. The review lane names mirror
# ``ReviewConfig.stage_label``; they are hardcoded because ``workflow_steps``
# cannot import ``workflows``.
_COPIED_STAGE_LABEL = re.compile(
    r"^(?:implement(?: step \d+(?:/\d+)?)?|(?:plan|code) review(?: \d+)? round \d+): ",
    re.IGNORECASE,
)


class FormatterConfigError(ValueError):
    """Formatter configuration is invalid; formatting cannot run."""


class PushRejectedError(Exception):
    """The remote rejected a push because the branch has moved."""


@log_phase("formatter_config")
def check_formatter_config(
    project_dir: Path, warn_legacy_key: bool = False
) -> str | None:
    """Check that the toolkit config loads and formatting is off or verifies.

    Args:
        project_dir: Path to the project directory
        warn_legacy_key: Log a warning if the ignored
            [tool.mcp-coder.implement] format_code key is present

    Returns:
        None when the config loads and formatting is off, has an empty commit
        binding, or verifies cleanly; else the error message.
    """
    if warn_legacy_key and has_legacy_format_code_key(project_dir):
        logger.warning(
            "[tool.mcp-coder.implement] format_code is ignored; "
            "use [tool.mcp-coder] format_code"
        )
    try:
        # Loaded before the gate: a broken toolkit config stops the run anyway
        loaded = load_toolkit(project_dir)
        if (
            not get_format_code(project_dir).enabled
            or not loaded.config.bindings["commit"]
        ):
            return None
        items = verify_toolkit(loaded, project_dir, "format")
    except ValueError as e:
        return str(e)
    errors = [
        f"{item.name}: {item.message}" if item.message else item.name
        for item in items
        if item.status == "error"
    ]
    return "\n".join(errors) or None


def require_formatter_config(run: RunContext, *, reason: str, stage: str) -> None:
    """Stop the run when the formatter configuration cannot be used.

    A shared step for workflows run by
    :func:`~mcp_coder.workflow_utils.runtime.run_workflow`. ``reason`` and
    ``stage`` are parameters because each workflow reports the failure under
    its own taxonomy. The abort is raised after ``check_formatter_config`` has
    returned, so its ``formatter_config`` phase still ends with status ``ok``.

    Args:
        run: The run context; only its project directory is used.
        reason: Failure reason of the abort, mapped to a label by the workflow.
        stage: Stage text of the abort.

    Raises:
        WorkflowAbort: With ``reason``, ``stage`` and the configuration error as
            message, when ``check_formatter_config`` reports one.
    """
    error = check_formatter_config(run.project_dir, warn_legacy_key=True)
    if error:
        raise WorkflowAbort(reason, stage, error)


@log_phase("formatter")
def run_formatters(project_dir: Path) -> bool:
    """Run the commit binding's format requests and return success status.

    Args:
        project_dir: Path to the project directory

    Returns:
        True when formatting is disabled, the commit binding is empty, or all
        requests succeeded or were skipped; False if a request failed.

    Raises:
        FormatterConfigError: If the formatter or toolkit configuration is invalid.
    """
    try:
        loaded = load_toolkit(project_dir)
        enabled = get_format_code(project_dir).enabled
    except ValueError as e:
        raise FormatterConfigError(str(e)) from e
    if not enabled:
        logger.info("Code formatting disabled ([tool.mcp-coder] format_code = false)")
        return True
    if not loaded.config.bindings["commit"]:
        logger.info("No formatting configured (commit binding is empty)")
        return True

    logger.info("Running code formatters...")

    for request, result in run_binding(loaded, project_dir, "commit"):
        if result.status not in ("ok", "skipped"):
            logger.error(f"{request} formatting failed: {result.summary}")
            return False
        logger.info(f"{request} formatting completed successfully")

    logger.info("All formatters completed successfully")
    return True


def format_best_effort(project_dir: Path, context: str) -> None:
    """Run the commit binding's formatters; never raise.

    A raised exception or a False result logs a WARNING naming ``context``,
    so the caller's commit always proceeds.

    Args:
        project_dir: Path to the project directory
        context: What the formatting precedes, e.g. "the plan commit"; it
            appears in the warning
    """
    try:
        ok = run_formatters(project_dir)
    except Exception as e:  # pylint: disable=broad-exception-caught  # best-effort: the commit must still happen
        logger.warning("Formatting failed before %s: %s", context, e)
        return
    if not ok:
        logger.warning("Formatting failed before %s", context)


def _tree_is_clean(project_dir: Path) -> bool:
    """Return True only if git status succeeded and the tree is clean. Never raises.

    A failed or raising status read counts as dirty, so the caller commits as
    usual and a real change is never skipped.

    Args:
        project_dir: Path to the project directory

    Returns:
        True if the working tree is clean; False if it is dirty or the status
        could not be read.
    """
    try:
        status = get_working_tree_status(project_dir)
        if status["success"]:
            return status["clean"]
        detail = status["error"]
    except Exception as e:  # pylint: disable=broad-exception-caught  # must never raise
        detail = str(e)
    logger.warning(
        f"Could not read working tree status ({detail}); committing as usual"
    )
    return False


def _apply_label(message: str, label: str) -> str:
    """Prefix the message's first line with ``label``; the body is untouched.

    A copied stage label at the start of the first line is removed first.

    Args:
        message: Full commit message
        label: Stage label without separator, e.g. "Implement step 3/15"

    Returns:
        The message with ``"<label>: "`` in front of its first line.
    """
    first, sep, rest = message.partition("\n")
    first = _COPIED_STAGE_LABEL.sub("", first, count=1)
    return f"{label}: {first}{sep}{rest}"


@log_phase("commit")
def commit_changes(
    project_dir: Path,
    provider: str = "claude",
    *,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    label: str | None = None,
) -> bool:
    """Commit changes using existing git operations and return success status.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional MCP config path; forwarded to commit-message
            generation so the LLM call runs scoped like the workflow's main sessions
        settings_file: Optional Claude settings file; forwarded to message generation
        label: Optional stage label without separator (e.g. "Implement step 3/15").
            When given, the committed message's first line (prepared, generated
            or fallback) gets ``"<label>: "`` in front of it, after a copied
            stage label is stripped from it.

    Returns:
        True if changes were committed successfully or the tree was clean;
        False only on git-level failure. A clean tree skips message
        generation and the commit, and returns True. A failed status read
        counts as dirty. LLM message-generation failure is non-fatal: the
        commit proceeds with ``FALLBACK_COMMIT_MESSAGE``.
    """
    logger.info("Committing changes...")
    commit_message = ""

    try:
        # Check for prepared commit message file
        commit_msg_path = project_dir / COMMIT_MESSAGE_FILE
        if commit_msg_path.exists():
            file_content = commit_msg_path.read_text(encoding="utf-8").strip()
            # Delete file before git operations (even if empty)
            commit_msg_path.unlink()
            if file_content:
                # Parse the commit message
                commit_message = strip_claude_footers(
                    parse_llm_commit_response(file_content)[0]
                )
                if commit_message:
                    logger.info("Using prepared commit message from file")

        # Checked after the message file is deleted: it would read as dirty
        if _tree_is_clean(project_dir):
            logger.info("No changes to commit - skipping commit")
            return True

        # Fall back to LLM generation if no prepared message
        if not commit_message:
            success, commit_message, error = generate_commit_message_with_llm(
                project_dir,
                provider,
                mcp_config=mcp_config,
                settings_file=settings_file,
            )

            if not success:
                logger.error(f"Error generating commit message: {error}")
                logger.warning("Falling back to static commit message")
                commit_message = FALLBACK_COMMIT_MESSAGE

        if label:
            commit_message = _apply_label(commit_message, label)

        # Commit using the message
        commit_result = commit_all_changes(commit_message, project_dir)

        if not commit_result["success"]:
            logger.error(f"Error committing changes: {commit_result['error']}")
            # Log commit message so it's not lost
            logger.error(f"Commit message was: {commit_message}")
            return False

        if commit_result["commit_hash"] is None:
            # Nothing was staged, so no commit was created
            logger.info("No changes to commit")
        else:
            # Show commit message first line along with hash
            commit_lines = commit_message.strip().split("\n")
            first_line = (
                commit_lines[0].strip() if commit_lines else commit_message.strip()
            )
            logger.info(
                f"Changes committed successfully: {commit_result['commit_hash']} - {first_line}",
            )
        return True

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error committing changes: {e}")
        if commit_message:
            logger.error(f"Commit message was: {commit_message}")
        return False


def _rejected_status_line(error: str) -> str | None:
    """Return git's status line for a push rejected by a moved branch.

    Args:
        error: Error text from ``git_push``

    Returns:
        The stripped status line, or None if the error is any other failure.
    """
    match = _REJECTED_STATUS_LINE.search(error)
    return match.group(0).strip() if match else None


@log_phase("push")
def push_changes(
    project_dir: Path,
    force_with_lease: bool = False,
    *,
    raise_on_rejected: bool = False,
) -> bool:
    """Push changes to remote repository and return success status.

    Args:
        project_dir: Path to the project directory
        force_with_lease: If True, use --force-with-lease for safe force push
        raise_on_rejected: If True, raise when the push is rejected because the
            branch moved on the remote, instead of returning False

    Returns:
        True if push succeeded, False otherwise

    Raises:
        PushRejectedError: If raise_on_rejected is True and git reports the
            branch moved on the remote.
    """
    if force_with_lease:
        logger.info("Pushing changes to remote with --force-with-lease...")
    else:
        logger.info("Pushing changes to remote...")

    rejected_line = None
    try:
        push_result = git_push(
            project_dir,
            force_with_lease=force_with_lease,
            attempts=WORKFLOW_PUSH_ATTEMPTS,
        )

        if not push_result["success"]:
            logger.error(f"Error pushing changes: {push_result['error']}")
            if raise_on_rejected:
                rejected_line = _rejected_status_line(push_result["error"] or "")
            if rejected_line is None:
                return False
        else:
            if force_with_lease:
                logger.info("Changes force-pushed successfully to remote (with lease)")
            else:
                logger.info("Changes pushed successfully to remote")
            return True

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error pushing changes: {e}")
        return False

    # Outside the try, so its broad except cannot swallow this.
    raise PushRejectedError(f"{PUSH_REJECTED_ERROR}: {rejected_line}")
