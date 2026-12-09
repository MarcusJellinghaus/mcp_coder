"""Workspace setup for vscodeclaude feature.

Handles file generation.
"""

import json
import logging
import platform
import shutil
import sys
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
    LAUNCHER_POSIX,
    LAUNCHER_WINDOWS,
    STATUS_FILE_NAME,
    STATUS_FILE_TEMPLATE,
    STATUS_NOTE_TEMPLATE,
    TASKS_JSON_TEMPLATE,
    UNTRUSTED_STATUS_FILE_TEMPLATE,
)
from .types import DEFAULT_PROMPT_TIMEOUT, SessionSpec, write_session_spec

logger = logging.getLogger(__name__)

_MCP_CONFIG_FILES: dict[str, str] = {
    "Windows": ".mcp.json",
    "Darwin": ".mcp.macos.json",
    "Linux": ".mcp.linux.json",
}


def get_mcp_coder_install_path() -> Path | None:
    """Get the mcp-coder installation directory path.

    This determines where mcp-coder is installed so the startup script
    can find the executable, separate from MCP config variables.

    Returns:
        Path to mcp-coder installation directory, or None if not found
    """
    try:
        # Get the path where this module is located
        current_file = Path(__file__).resolve()
        logger.debug(f"Starting mcp-coder install path search from: {current_file}")

        # This file is at: /path/to/project/src/mcp_coder/workflows/vscodeclaude/workspace.py
        # Go up to find the project root (where .venv would be)
        # Start from src/mcp_coder level
        current_path = current_file.parent.parent.parent.parent
        logger.debug(f"Initial search path: {current_path}")

        # Look for indicators of the project root
        for i in range(5):  # Limit search depth
            logger.debug(f"Checking path {i + 1}/5: {current_path}")
            if (current_path / ".venv").exists() or (
                current_path / "pyproject.toml"
            ).exists():
                logger.info(f"Found mcp-coder installation directory: {current_path}")
                return current_path
            current_path = current_path.parent

        # Fallback: try to find venv in sys.executable path
        logger.debug(
            f"Primary search failed, trying sys.executable fallback: {sys.executable}"
        )
        if sys.executable:
            venv_path = Path(
                sys.executable
            ).parent.parent  # executable is in venv/Scripts or venv/bin
            logger.debug(f"Checking venv path: {venv_path}")
            if venv_path.name == ".venv":
                install_path = venv_path.parent
                logger.info(
                    f"Found mcp-coder installation directory via sys.executable: {install_path}"
                )
                return install_path

        logger.warning("Could not determine mcp-coder installation directory")
        return None
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error determining mcp-coder installation path: {e}")
        return None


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


def create_startup_script(
    folder_path: Path,
    issue_number: int | None,
    issue_title: str,
    status: str,
    repo_name: str,
    issue_url: str,
    is_intervention: bool,
    timeout: int = DEFAULT_PROMPT_TIMEOUT,
    mcp_coder_install_path: Path | None = None,
    session_folder_path: Path | None = None,  # pylint: disable=unused-argument
    skip_github_install: bool = False,
    untrusted_body: bool = False,
) -> Path:
    """Serialize a session spec and write the thin launcher.

    The startup script no longer bakes shell orchestration. It resolves the
    session config, writes a typed ``SessionSpec`` to
    ``<folder>/.vscodeclaude_session.json``, and emits a one-line launcher
    (``.bat``/``.sh``) that bootstraps into ``session_setup`` at run time.
    All flow branching (intervention, 0/1/multi command) now lives in the
    spec and is consumed by ``session_setup``, so the launcher is
    byte-identical for every session apart from the coordinator's Python path.

    Args:
        folder_path: Working folder path (spec + launcher are written here)
        issue_number: GitHub issue number, or None for a repo session
        issue_title: Display title for the banner (the caller passes ``""``
            for a session on an untrusted issue body)
        status: Status label
        repo_name: Repo short name
        issue_url: GitHub issue URL
        is_intervention: If True, mark the spec for intervention mode
        timeout: Timeout for mcp-coder prompt calls (default: 300 seconds)
        mcp_coder_install_path: Path to mcp-coder installation directory
            (holds the coordinator venv with the ``mcp-coder`` executable)
        session_folder_path: Unused. Retained for signature stability; the
            CWD is the runtime source of truth for the session directory.
        skip_github_install: If True, thread ``--skip-overrides`` into the
            ``mcp-coder install`` argv at run time. Default False
            (auto-detect).
        untrusted_body: If True, mark the spec for a review-only session on
            an untrusted issue body. Default False.

    Returns:
        Path to created launcher script (.bat or .sh)

    Raises:
        FileNotFoundError: If the platform-specific MCP config file is absent
            (POSIX only).
        RuntimeError: If ``mcp_coder_install_path`` is not provided and cannot
            be auto-discovered from the running mcp-coder install.
        ValueError: If commands config is not a list of strings.
    """
    is_windows = platform.system() == "Windows"
    mcp_config_filename = _MCP_CONFIG_FILES.get(platform.system(), ".mcp.json")

    # Get config for this status
    config = get_vscodeclaude_config(status)
    commands = config.get("commands", []) if config else []
    emoji = config["emoji"] if config else "📋"

    # Validate commands config (fail-fast; runs for every mode now).
    if commands and (
        not isinstance(commands, list) or not all(isinstance(c, str) for c in commands)
    ):
        raise ValueError(
            f"Invalid commands config for status '{status}': "
            f"expected list of strings, got {commands!r}"
        )

    # POSIX requires the platform-specific MCP config file to exist in the repo.
    if not is_windows and not (folder_path / mcp_config_filename).exists():
        raise FileNotFoundError(
            f"{mcp_config_filename} not found in {folder_path}. "
            f"This file is required for Claude Code integration on "
            f"{platform.system()}."
        )

    if mcp_coder_install_path is None:
        mcp_coder_install_path = get_mcp_coder_install_path()
    if mcp_coder_install_path is None:
        raise RuntimeError(
            "mcp-coder install path could not be determined. "
            "Pass mcp_coder_install_path explicitly."
        )

    # Serialize the typed spec that session_setup consumes at run time.
    spec = SessionSpec(
        issue_number=issue_number,
        title=issue_title,
        repo=repo_name,
        status=status,
        issue_url=issue_url,
        emoji=emoji,
        commands=list(commands),
        timeout=timeout,
        mcp_config=mcp_config_filename,
        mcp_coder_install_path=str(mcp_coder_install_path),
        skip_github_install=skip_github_install,
        is_intervention=is_intervention,
        untrusted_body=untrusted_body,
    )
    write_session_spec(folder_path, spec)

    # Write the thin launcher (byte-identical apart from the venv Python path).
    if is_windows:
        script_name, template = ".vscodeclaude_start.bat", LAUNCHER_WINDOWS
    else:
        script_name, template = ".vscodeclaude_start.sh", LAUNCHER_POSIX

    script_path = folder_path / script_name
    script_path.write_text(
        template.format(mcp_coder_install_path=str(mcp_coder_install_path)),
        encoding="utf-8",
    )
    if not is_windows:
        script_path.chmod(0o755)

    return script_path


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
