"""Repo sessions: a VS Code + Claude session on a repo without an issue.

A repo session lives in ``<workspace_base>/<sanitized repo>_repo``. It is never
written to the sessions file, so cleanup, ``max_sessions`` and the issue-keyed
readers never see it. A ``local_path`` clone is only opened, never prepared.
"""

import json
import logging
import shutil
from pathlib import Path

from mcp_coder.mcp_workspace_git import get_repository_identifier, is_git_repository
from mcp_coder.mcp_workspace_github import RepoIdentifier

from .config import get_repo_short_name, sanitize_folder_name
from .session_launch import _prepare_checkout, launch_vscode
from .startup_script import create_startup_script
from .types import RepoVSCodeClaudeConfig
from .workspace import (
    create_vscode_task,
    get_workspace_file_path,
)
from .workspace_git import _remove_readonly, create_working_folder

logger = logging.getLogger(__name__)

REPO_FOLDER_SUFFIX = "_repo"

__all__ = [
    "REPO_FOLDER_SUFFIX",
    "get_repo_folder_path",
    "open_local_clone",
    "prepare_and_launch_repo_session",
]


def get_repo_folder_path(workspace_base: str, section: str) -> Path:
    """Return the standard repo-session folder for a ``[coordinator.repos.*]`` section.

    The ``_repo`` suffix keeps the name apart from issue folders
    (``<repo>_<number>``), so orphan detection and cleanup never match it.

    Args:
        workspace_base: Base directory from the vscodeclaude config.
        section: Name of the ``[coordinator.repos.<section>]`` config section.

    Returns:
        ``<workspace_base>/<sanitize_folder_name(section)>_repo``.
    """
    return Path(workspace_base) / f"{sanitize_folder_name(section)}{REPO_FOLDER_SUFFIX}"


def _check_remote(folder: Path, repo_url: str) -> None:
    """Check that the origin remote of ``folder`` is the configured repo.

    Args:
        folder: Existing git checkout.
        repo_url: Configured repository URL.

    Raises:
        ValueError: If origin is missing, unparseable or names another repo.
    """
    remote = get_repository_identifier(folder)
    expected = RepoIdentifier.from_repo_url(repo_url).full_name
    if remote is None or remote.full_name.casefold() != expected.casefold():
        found = remote.full_name if remote is not None else "no usable origin"
        raise ValueError(
            f"{folder} is a checkout of {found}, not {expected}; "
            "move or delete the folder to start a repo session"
        )


def _write_session_files(folder: Path, repo_url: str) -> Path:
    """Write the session spec, launcher, VS Code task and workspace file.

    Args:
        folder: Repo-session folder holding the checkout.
        repo_url: Configured repository URL.

    Returns:
        Path to the ``.code-workspace`` file next to ``folder``.
    """
    ident = RepoIdentifier.from_repo_url(repo_url)
    short_name = get_repo_short_name({"repo_url": repo_url})
    script_path = create_startup_script(
        folder_path=folder,
        issue_number=None,
        issue_title="",
        status="",
        repo_name=short_name,
        issue_url=ident.https_url,
        is_intervention=False,
    )
    create_vscode_task(folder, script_path)

    # No "[#" in the title: window detection matches issue sessions by it.
    workspace = {
        "folders": [{"path": str(folder.resolve())}],
        "settings": {
            "window.title": f"{short_name} - repo session",
            "task.allowAutomaticTasks": "on",
        },
    }
    workspace_file = get_workspace_file_path(str(folder.parent), folder.name)
    workspace_file.write_text(
        json.dumps(workspace, indent=4, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return workspace_file


def prepare_and_launch_repo_session(
    folder: Path,
    repo_url: str,
    repo_vscodeclaude_config: RepoVSCodeClaudeConfig,
) -> int:
    """Prepare the standard repo folder and open VS Code with a bare ``claude`` session.

    A missing or empty folder gets a fresh checkout of the default branch and
    the repo's setup commands. An existing checkout is only checked against
    the configured remote; its branch and working tree are left as they are.
    Never writes the sessions file.

    Args:
        folder: Repo-session folder (see :func:`get_repo_folder_path`).
        repo_url: Configured repository URL.
        repo_vscodeclaude_config: Per-repo setup commands.

    Returns:
        The VS Code process PID.

    Raises:
        ValueError: If the folder has content but is not a git repository, or
            its origin is another repo.
    """
    created = False
    fresh = True
    if folder.exists() and any(folder.iterdir()):
        if not is_git_repository(folder):
            raise ValueError(
                f"{folder} exists with content but is not a git repository"
            )
        _check_remote(folder, repo_url)
        fresh = False
    else:
        created = create_working_folder(folder)

    try:
        if fresh:
            _prepare_checkout(folder, repo_url, None, repo_vscodeclaude_config)
        workspace_file = _write_session_files(folder, repo_url)
        pid = launch_vscode(workspace_file, None)
    except Exception:
        # Only a folder this launch created is removed; a user's folder stays.
        if created:
            try:
                shutil.rmtree(folder, onerror=_remove_readonly)  # pylint: disable=deprecated-argument  # onexc requires Python 3.12+
            except Exception as cleanup_error:  # pylint: disable=broad-exception-caught
                logger.warning("Failed to cleanup folder %s: %s", folder, cleanup_error)
        raise

    logger.info("Started repo session in %s", folder)
    return pid


def open_local_clone(local_path: Path) -> int:
    """Open VS Code on the user's own clone; writes nothing, runs no git command.

    Args:
        local_path: The ``local_path`` of a ``[coordinator.repos.*]`` section.

    Returns:
        The VS Code process PID.

    Raises:
        ValueError: If ``local_path`` is not an existing folder.
    """
    if not local_path.is_dir():
        raise ValueError(f"local_path {local_path} is not a folder")
    return launch_vscode(local_path)
