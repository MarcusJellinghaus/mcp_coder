"""Working folder and git clone/checkout/pull for vscodeclaude sessions."""

import logging
import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mcp_coder.mcp_workspace_git import (
    checkout_branch,
    clone_repo,
    fetch_remote,
    is_git_repository,
    pull,
)

from ...utils.subprocess_runner import CalledProcessError
from .config import sanitize_folder_name
from .helpers import load_to_be_deleted

logger = logging.getLogger(__name__)


def _remove_readonly(
    func: Callable[[str], None],
    path: str,
    excinfo: tuple[type[BaseException], BaseException, Any],
) -> None:
    """Error handler for shutil.rmtree on Windows.

    Handles read-only files by clearing the read-only flag and retrying.
    This is needed because git pack files are often marked read-only on Windows.

    Args:
        func: The function that raised the error (e.g., os.unlink)
        path: The path being processed
        excinfo: Exception info tuple (type, value, traceback)

    Raises:
        PermissionError: If file cannot be deleted even after clearing read-only flag,
            with a helpful message about closing applications that may have the file open.
    """
    exc_type, exc_value, _ = excinfo
    logger.debug(
        "rmtree error on '%s': %s(%s)",
        path,
        exc_type.__name__,
        exc_value,
    )

    # Check if it's a permission/access error (use issubclass for robustness)
    # OSError covers PermissionError and other OS-level errors on Windows
    if issubclass(exc_type, OSError):
        try:
            # Clear the read-only flag and retry
            logger.debug("Clearing read-only flag on '%s'", path)
            os.chmod(path, stat.S_IWRITE)
            func(path)
            logger.debug(
                "Successfully deleted '%s' after clearing read-only flag", path
            )
        except OSError as e:
            # File is likely locked by another process
            logger.debug(
                "Still cannot delete '%s' after clearing read-only: %s", path, e
            )
            raise PermissionError(
                f"Cannot delete '{path}': file may be locked by another process. "
                "Please close VS Code, any git GUIs, or other applications that may "
                "have this repository open, then try again."
            ) from e
    else:
        raise exc_value


def get_working_folder_path(
    workspace_base: str,
    repo_name: str,
    issue_number: int,
) -> Path:
    """Get full path for working folder.

    If the base name exists on disk or is in .to_be_deleted, tries
    suffixes -folder2 through -folder9. Raises ValueError if all
    slots are exhausted.

    Args:
        workspace_base: Base directory from config
        repo_name: Repository short name (sanitized)
        issue_number: GitHub issue number

    Returns:
        Path like: workspace_base/mcp-coder_123

    Raises:
        ValueError: If all folder slots (base + folder2-9) are exhausted.
    """
    sanitized_repo = sanitize_folder_name(repo_name)
    base_name = f"{sanitized_repo}_{issue_number}"
    to_be_deleted = load_to_be_deleted(workspace_base)
    base_path = Path(workspace_base)

    # Try base name first
    if not (base_path / base_name).exists() and base_name not in to_be_deleted:
        return base_path / base_name

    # Try suffixes -folder2 through -folder9
    for i in range(2, 10):
        candidate = f"{base_name}-folder{i}"
        if not (base_path / candidate).exists() and candidate not in to_be_deleted:
            return base_path / candidate

    raise ValueError(f"All folder slots exhausted for {base_name} (max: -folder9)")


def create_working_folder(folder_path: Path) -> bool:
    """Create working folder if it doesn't exist.

    Args:
        folder_path: Full path to create

    Returns:
        True if folder was newly created, False if it already existed.
    """
    if folder_path.exists():
        return False
    folder_path.mkdir(parents=True, exist_ok=True)
    return True


def setup_git_repo(
    folder_path: Path,
    repo_url: str,
    branch_name: str | None,
) -> None:
    """Clone repo or checkout branch and pull.

    Args:
        folder_path: Working folder path
        repo_url: Git clone URL
        branch_name: Branch to checkout (None = use main)

    Steps:
    1. If folder empty: git clone
    2. If folder has .git: checkout branch, pull
    3. Uses system git credentials
    4. Logs progress using logger.info()

    Raises:
        CalledProcessError: If git command fails
        ValueError: If folder exists with content but is not a git repository.
    """
    # Check if folder is empty or doesn't have .git
    is_empty = not any(folder_path.iterdir()) if folder_path.exists() else True
    has_git = (folder_path / ".git").exists()

    if has_git and not is_git_repository(folder_path):
        # Corrupted git repo - delete and re-clone
        logger.warning(
            "Corrupted git repository at %s, deleting and re-cloning",
            folder_path,
        )
        shutil.rmtree(folder_path, onerror=_remove_readonly)  # pylint: disable=deprecated-argument  # onexc requires Python 3.12+
        folder_path.mkdir(parents=True, exist_ok=True)
        is_empty = True
        has_git = False

    if is_empty:
        # Clone into folder
        logger.info("Cloning %s into %s", repo_url, folder_path)
        try:
            clone_repo(repo_url, folder_path)
        except ValueError as e:
            # Message is already credential-scrubbed; `from None` keeps the
            # original exception out of __context__
            raise CalledProcessError(1, "clone_repo", output=str(e)) from None
    elif not has_git:
        # Folder has content but no .git - error
        raise ValueError(
            f"Folder {folder_path} exists with content but is not a git repository"
        )

    # Checkout and pull
    branch = branch_name or "main"
    logger.info("Checking out branch %s", branch)

    # Use git operations utility to checkout branch (handles remote tracking)
    if not checkout_branch(branch, folder_path):
        raise CalledProcessError(
            returncode=1,
            cmd="checkout_branch",
            output=f"Failed to checkout branch '{branch}'",
        )

    # Fetch and pull latest changes
    logger.info("Pulling latest changes")
    if not fetch_remote(folder_path):
        raise CalledProcessError(
            returncode=1,
            cmd="fetch_remote",
            output="Failed to fetch from origin",
        )

    pulled = pull(folder_path)
    if not pulled["success"]:
        raise CalledProcessError(
            returncode=1,
            cmd="pull",
            output=pulled["error"],
            stderr=pulled["stderr"],
        )
