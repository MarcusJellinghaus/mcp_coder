"""Workspace setup for vscodeclaude feature.

Handles file generation.
"""

import json
import logging
import platform
import shutil
from datetime import datetime
from pathlib import Path

from mcp_coder.mcp_workspace_github import (
    CommentData,
    IssueManager,
    get_trusted_commenters,
    is_trusted_author,
)

from ...utils.subprocess_runner import (
    CommandOptions,
    execute_subprocess,
)
from ...utils.text_io import write_repo_text
from ...workflow_utils.issue_helpers import is_marked
from .config import get_vscodeclaude_config
from .templates import (
    GITIGNORE_ENTRY,
    INTERVENTION_LINE,
    STATUS_FILE_NAME,
    STATUS_FILE_TEMPLATE,
    STATUS_NOTE_TEMPLATE,
    TASKS_JSON_TEMPLATE,
    UNTRUSTED_STATUS_FILE_TEMPLATE,
)

logger = logging.getLogger(__name__)

_MCP_CONFIG_FILES: dict[str, str] = {
    "Windows": ".mcp.json",
    "Darwin": ".mcp.macos.json",
    "Linux": ".mcp.linux.json",
}


def get_workspace_file_path(workspace_base: str, folder_name: str) -> Path:
    """Return the `.code-workspace` file path for a session folder.

    Single source of truth for the `{workspace_base}/{folder_name}.code-workspace`
    pattern. Callers should use this helper instead of constructing the path
    inline so the convention lives in one place.
    """
    return Path(workspace_base) / f"{folder_name}.code-workspace"


def get_status_file_path(session_folder: Path) -> Path:
    """Return the status-file path inside a session folder.

    Single source of truth for the `<session folder>/.vscodeclaude_status.txt`
    convention, shared by the writer (`create_status_file`) and the launcher
    (`session_launch.launch_vscode`).
    """
    return session_folder / STATUS_FILE_NAME


def validate_mcp_json(folder_path: Path) -> None:
    """Validate the platform-appropriate MCP config file exists in repo.

    Args:
        folder_path: Working folder path

    Raises:
        FileNotFoundError: If the required config file is missing.
    """
    system = platform.system()
    required_filename = _MCP_CONFIG_FILES.get(system, ".mcp.json")
    mcp_path = folder_path / required_filename
    if not mcp_path.exists():
        raise FileNotFoundError(
            f"{required_filename} not found in {folder_path}. "
            f"This file is required for Claude Code integration on {system}."
        )


def validate_setup_commands(commands: list[str]) -> None:
    """Validate that setup commands exist in PATH.

    Args:
        commands: List of shell commands to validate

    Raises:
        FileNotFoundError: If any command not found in PATH
    """
    for command in commands:
        # Extract the executable (first word) from the command
        executable = command.split()[0] if command.strip() else ""
        if not executable:
            continue

        # Check if executable exists in PATH
        if shutil.which(executable) is None:
            raise FileNotFoundError(
                f"Command '{executable}' not found in PATH. Full command: '{command}'"
            )


def run_setup_commands(
    folder_path: Path,
    commands: list[str],
) -> None:
    """Run platform-specific setup commands.

    Args:
        folder_path: Working directory for commands
        commands: List of shell commands to run

    Logs progress for each command using logger.info().
    """
    for command in commands:
        logger.info("Running: %s", command)
        # Setup commands come from the user's own vscodeclaude config; shell
        # syntax (pipes, &&, call) is the feature.
        options = CommandOptions(  # noqa: S604
            cwd=str(folder_path), check=True, shell=True
        )
        execute_subprocess(
            [command],  # Shell commands passed as single-element list with shell=True
            options,
        )


def update_gitignore(folder_path: Path) -> list[str]:
    """Append missing vscodeclaude entries to .gitignore.

    Args:
        folder_path: Working folder path

    Returns:
        The pattern lines that were appended, in ``GITIGNORE_ENTRY`` order.
        Empty when the file was already up to date. Comment lines are never
        part of the result.

    Idempotent: appends only the pattern lines from ``GITIGNORE_ENTRY`` that
    are not already present, so upgrading an older gitignore block picks up
    newly added entries without duplicating existing ones.

    Append-only by design: existing content is never rewritten.
    """
    gitignore_path = folder_path / ".gitignore"

    # Read existing content
    existing_content = ""
    if gitignore_path.exists():
        existing_content = gitignore_path.read_text(encoding="utf-8")

    existing_lines = {line.strip() for line in existing_content.splitlines()}

    # Pattern lines missing from the current gitignore (skip blanks/comments).
    missing = [
        line
        for line in GITIGNORE_ENTRY.splitlines()
        if line.strip()
        and not line.lstrip().startswith("#")
        and line.strip() not in existing_lines
    ]
    if not missing:
        return []

    # Fresh repo (no marker yet): write the full block for a clean comment
    # header. Otherwise append just the missing pattern lines.
    if STATUS_FILE_NAME in existing_lines:
        addition = "\n".join(missing) + "\n"
    else:
        addition = GITIGNORE_ENTRY.lstrip("\n")
        if existing_content:
            addition = "\n" + addition  # blank line before the new block

    # Never glue onto a last line that lacks its newline.
    if existing_content and not existing_content.endswith("\n"):
        addition = "\n" + addition

    write_repo_text(gitignore_path, addition, append=True)

    return missing


def create_workspace_file(
    workspace_base: str,
    folder_name: str,
    issue_number: int,
    issue_title: str,
    status: str,
    repo_name: str,
) -> Path:
    """Create .code-workspace file in workspace_base.

    Args:
        workspace_base: Base directory for workspace files
        folder_name: Working folder name (e.g., "mcp-coder_123")
        issue_number: GitHub issue number
        issue_title: Issue title for window title
        status: Status label for window title
        repo_name: Repo short name for window title

    Returns:
        Path to created workspace file
    """
    # Truncate title if too long
    title_short = issue_title[:30] + "..." if len(issue_title) > 30 else issue_title
    config = get_vscodeclaude_config(status)
    stage_short = config["stage_short"] if config else status[:6]

    # Serialize a dict so quotes and backslashes in the title stay valid JSON
    workspace = {
        "folders": [{"path": f"./{folder_name}"}],
        "settings": {
            "window.title": f"[#{issue_number} {stage_short}] {title_short} - {repo_name}",
            "task.allowAutomaticTasks": "on",
        },
    }
    content = json.dumps(workspace, indent=4, ensure_ascii=False) + "\n"

    # Write to workspace_base
    workspace_file = get_workspace_file_path(workspace_base, folder_name)
    workspace_file.write_text(content, encoding="utf-8")

    return workspace_file


def create_vscode_task(folder_path: Path, script_path: Path) -> None:
    """Create .vscode/tasks.json with runOn: folderOpen.

    Args:
        folder_path: Working folder path
        script_path: Path to startup script
    """
    # Create .vscode directory
    vscode_dir = folder_path / ".vscode"
    vscode_dir.mkdir(parents=True, exist_ok=True)

    # POSIX shell tasks need ./ prefix to execute a script in the workspace folder.
    if platform.system() == "Windows":
        command_str = script_path.name
    else:
        command_str = f"./{script_path.name}"

    # Format tasks.json
    content = TASKS_JSON_TEMPLATE.format(script_path=command_str)

    # Write tasks.json
    tasks_file = vscode_dir / "tasks.json"
    write_repo_text(tasks_file, content)


def _find_marked_comment(
    comments: list[CommentData],
    trusted: frozenset[str],
    *,
    marker: str = "❌",
    window: int = 3,
) -> str | None:
    """Return the body of the most recent trusted ❌-marked comment, or None."""
    # Filter before the window so untrusted comments cannot push a note out.
    # Not named "trusted_*": CodeQL's name heuristic treats that as a secret.
    vetted = [
        c
        for c in comments
        if is_trusted_author(c["user"], c["author_association"], trusted)
    ]
    for comment in reversed(vetted[-window:]):
        if is_marked(comment["body"], marker):
            return comment["body"]
    return None


def _fetch_marked_comment(project_dir: Path, issue_number: int) -> str | None:
    """Best-effort fetch of the most recent ❌-marked issue comment.

    Never raises: any failure (network, auth, rate limit, or project_dir not
    being a usable git repo yet) is logged as a warning and treated the same
    as "no marked comment found".

    Returns:
        The marked comment's full body, or None on no-match or any failure.
    """
    try:
        comments = IssueManager(project_dir=project_dir).get_comments(issue_number)
        return _find_marked_comment(comments, get_trusted_commenters())
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to fetch issue comments for #%s: %s", issue_number, exc)
        return None


def create_status_file(
    folder_path: Path,
    issue_number: int,
    issue_title: str,
    status: str,
    repo_full_name: str,
    branch_name: str,
    issue_url: str,
    is_intervention: bool,
    untrusted_body: bool = False,
) -> None:
    """Create .vscodeclaude_status.txt in project root.

    Args:
        folder_path: Working folder path
        issue_number: GitHub issue number
        issue_title: Display title (the caller passes ``""`` for a session on
            an untrusted issue body)
        status: Status label
        repo_full_name: Full repo name (owner/repo)
        branch_name: Git branch name
        issue_url: GitHub issue URL
        is_intervention: If True, add intervention warning
        untrusted_body: If True, use the untrusted template (no title, no
            branch). Default False.
    """
    # Get emoji for status from config
    config = get_vscodeclaude_config(status)
    status_emoji = config["emoji"] if config else "📋"

    # Build intervention line if needed
    intervention_line = INTERVENTION_LINE if is_intervention else ""

    # Format status file (str.format ignores kwargs a template doesn't use)
    template = (
        UNTRUSTED_STATUS_FILE_TEMPLATE if untrusted_body else STATUS_FILE_TEMPLATE
    )
    content = template.format(
        issue_number=issue_number,
        title=issue_title,
        status_emoji=status_emoji,
        status_name=status,
        repo=repo_full_name,
        branch=branch_name,
        started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        intervention_line=intervention_line,
        issue_url=issue_url,
    )

    note = _fetch_marked_comment(folder_path, issue_number)
    if note is not None:
        content += STATUS_NOTE_TEMPLATE.format(comment_body=note)

    # Write status file
    status_file = get_status_file_path(folder_path)
    status_file.write_text(content, encoding="utf-8")
