"""Commit commands for the MCP Coder CLI."""

import argparse
import logging
from pathlib import Path

from mcp_coder.mcp_workspace_git import (
    commit_staged_files,
    get_current_branch_name,
    get_default_branch_name,
    get_git_diff_for_commit,
    git_push,
    has_remote_tracking_branch,
    is_git_repository,
    push_branch,
    stage_all_changes,
)

from ...utils.log_utils import OUTPUT
from ...workflow_utils.commit_operations import generate_commit_message_with_llm
from ..shared_args import add_llm_method_arg, add_project_dir_arg
from ..utils import (
    parse_llm_method_from_args,
    resolve_claude_cwd,
    resolve_llm_method,
)

logger = logging.getLogger(__name__)

_PROTECTED_BRANCHES = frozenset({"main", "master"})


def _check_branch(project_dir: Path) -> tuple[str | None, bool]:
    """Read the current branch and whether it is protected.

    Returns:
        (branch, is_protected). branch is None if the current branch cannot be
        determined; the default branch is then not looked up.
    """
    branch = get_current_branch_name(project_dir)
    if branch is None:
        return None, False

    default = get_default_branch_name(project_dir)
    protected = _PROTECTED_BRANCHES | ({default} if default else set())
    return branch, branch in protected


def _push_after_commit(project_dir: Path) -> int:
    """Push the current branch to origin after a successful commit.

    Returns:
        Exit code (0 for success, 2 for failure).
    """
    branch, is_protected = _check_branch(project_dir)
    if branch is None:
        logger.error("Cannot push: not on a branch")
        return 2
    if is_protected:
        logger.error("Refusing to push to protected branch '%s'", branch)
        return 2

    if not has_remote_tracking_branch(project_dir):
        success = push_branch(branch, project_dir, set_upstream=True)
        if success:
            logger.log(OUTPUT, "Pushed to origin/%s", branch)
            return 0
        logger.error("Failed to push to origin: push failed")
        return 2

    result = git_push(project_dir)
    if result["success"]:
        logger.log(OUTPUT, "Pushed to origin/%s", branch)
        return 0
    logger.error("Failed to push to origin: %s", result.get("error", "unknown error"))
    return 2


def execute_commit_auto(args: argparse.Namespace) -> int:
    """Execute commit command with optional preview.

    Returns:
        Exit code (0 for success or preview cancelled, 1 for validation error or
        refused branch, 2 for commit/LLM/push error).
    """
    logger.info("Starting commit with preview=%s", args.preview)

    project_dir = Path(args.project_dir) if args.project_dir else Path.cwd()

    project_dir = resolve_claude_cwd(project_dir)

    # 1. Validate git repository
    success, error = validate_git_repository(project_dir)
    if not success:
        logger.error("%s", error)
        return 1

    # Refuse protected branches / detached HEAD before the LLM call and preview
    branch, is_protected = _check_branch(project_dir)
    if branch is None:
        logger.error(
            "Refusing to commit: cannot determine current branch "
            "(detached HEAD or unreadable HEAD)"
        )
        return 1
    if is_protected:
        logger.error("Refusing to commit on protected branch '%s'", branch)
        return 1

    # 2. Parse LLM method and generate commit message
    llm_method, _ = resolve_llm_method(args.llm_method)
    provider = parse_llm_method_from_args(llm_method)
    success, commit_message, error = generate_commit_message_with_llm(
        project_dir, provider
    )
    # Interactive command: mcp_config deliberately stays None so the subprocess
    # uses normal MCP config discovery from project_dir. Workflow-internal
    # callers pass explicit session params instead (see workflow_steps/commit.py);
    # the guard's needs-auth tolerance (layer 1) covers this discovery mode.
    if not success:
        logger.error("%s", error)
        return 2

    # 3. Preview mode - simple inline confirmation
    if args.preview:
        print("\nGenerated commit message:")
        print("=" * 50)
        print(commit_message)
        print("=" * 50)

        response = input("\nProceed with commit? (Y/n): ").strip().lower()
        # Handle case-insensitive input, check first letter, only check for non-default (n/no)
        if response.startswith("n"):  # 'n', 'no', 'nope', etc.
            logger.log(OUTPUT, "Commit cancelled.")
            return 0
        # Everything else (empty, 'y', 'yes', 'yeah', etc.) proceeds as default

    # 4. Create commit
    commit_result = commit_staged_files(commit_message, project_dir)
    if not commit_result["success"]:
        logger.error("%s", commit_result["error"])
        return 2

    # Show commit message summary in output
    commit_lines = commit_message.strip().split("\n")
    first_line = commit_lines[0].strip()
    total_lines = len([line for line in commit_lines if line.strip()])

    logger.log(OUTPUT, "SUCCESS: Commit created: %s", commit_result["commit_hash"])
    if total_lines == 1:
        logger.log(OUTPUT, "Message: %s", first_line)
    else:
        logger.log(OUTPUT, "Message: %s (%s lines)", first_line, total_lines)

    if getattr(args, "push", False):
        push_result = _push_after_commit(project_dir)
        if push_result != 0:
            return push_result

    return 0


def validate_git_repository(project_dir: Path) -> tuple[bool, str | None]:
    """Validate current directory is git repo with changes.

    Returns:
        Tuple of (success, error_message):
        - (True, None) if directory is a valid git repo with changes to commit
        - (False, error_message) if validation failed
    """
    if not is_git_repository(project_dir):
        return False, "Not a git repository"

    # Check if there are any changes to stage or already staged
    try:
        git_diff = get_git_diff_for_commit(project_dir)
        if git_diff is None:
            return False, "Unable to determine git status"

        # If we get an empty diff but there might be unstaged changes,
        # try staging first to see if that produces a diff
        if not git_diff.strip():
            # Try staging all changes
            if stage_all_changes(project_dir):
                git_diff = get_git_diff_for_commit(project_dir)
                if git_diff and git_diff.strip():
                    return True, None

            return False, "No changes to commit"

        return True, None

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error("Error validating git repository: %s", e)
        return False, f"Git validation error: {str(e)}"


def configure_commit(parser: argparse.ArgumentParser) -> None:
    """Add the commit command's arguments."""
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Show generated message and ask for confirmation before committing",
    )
    add_llm_method_arg(parser)
    add_project_dir_arg(parser)
    parser.add_argument(
        "--push",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Push to origin after commit; --no-push to skip",
    )
