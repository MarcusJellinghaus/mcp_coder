"""Configuration loading for vscodeclaude feature."""

import json
import logging
import re
from pathlib import Path
from typing import Any, cast

from ...config.label_config import get_labels_config_path, load_labels_config
from ...mcp_workspace_github import RepoIdentifier, get_authenticated_username
from ...utils.user_config import get_config_file_path, get_config_values, load_config
from .types import (
    DEFAULT_MAX_SESSIONS,
    RepoVSCodeClaudeConfig,
    VSCodeClaudeConfig,
)

logger = logging.getLogger(__name__)


def _load_labels_config() -> dict[str, Any]:
    """Load labels configuration from bundled package config.

    Returns:
        Labels config dict with workflow_labels and ignore_labels
    """
    result: dict[str, Any] = load_labels_config(get_labels_config_path())
    return result


def get_vscodeclaude_config(status: str) -> dict[str, Any] | None:
    """Get vscodeclaude config for a status label.

    Shared helper used by workspace.py, helpers.py, and issues.py.

    Args:
        status: Status label like "status-07:code-review"

    Returns:
        vscodeclaude config dict or None if not found
    """
    labels_config = _load_labels_config()
    for label in labels_config["workflow_labels"]:
        if label["name"] == status and "vscodeclaude" in label:
            return cast(dict[str, Any], label["vscodeclaude"])
    return None


def get_status_internal_id(status: str) -> str | None:
    """Return the ``internal_id`` of the workflow label named ``status``.

    Args:
        status: Status label like "status-11q:issue-your-turn"

    Returns:
        The label's internal_id, or None if no workflow label has that name
    """
    labels_config = _load_labels_config()
    for label in labels_config["workflow_labels"]:
        if label["name"] == status:
            return cast(str, label["internal_id"])
    return None


def load_vscodeclaude_config() -> VSCodeClaudeConfig:
    """Load vscodeclaude configuration from config.toml.

    Returns:
        VSCodeClaudeConfig with workspace_base and max_sessions

    Raises:
        ValueError: If workspace_base not configured or doesn't exist
    """
    # Batch fetch config values
    config = get_config_values(
        [
            ("vscodeclaude", "workspace_base", None),
            ("vscodeclaude", "max_sessions", None),
        ]
    )

    raw_workspace_base = config[("vscodeclaude", "workspace_base")]
    raw_max_sessions = config[("vscodeclaude", "max_sessions")]

    # Validate workspace_base is configured
    if not isinstance(raw_workspace_base, str):
        config_path = get_config_file_path()
        raise ValueError(
            f"workspace_base not configured in [vscodeclaude] section. "
            f"Config file: {config_path}"
        )

    # Validate workspace_base path exists
    workspace_path = Path(raw_workspace_base)
    if not workspace_path.exists():
        raise ValueError(f"workspace_base path does not exist: {raw_workspace_base}")

    # Parse max_sessions with default fallback
    max_sessions = DEFAULT_MAX_SESSIONS
    if isinstance(raw_max_sessions, int):
        max_sessions = raw_max_sessions
    elif isinstance(raw_max_sessions, str):
        try:
            max_sessions = int(raw_max_sessions)
        except ValueError:
            logger.warning(
                f"Invalid max_sessions value '{raw_max_sessions}', "
                f"using default {DEFAULT_MAX_SESSIONS}"
            )

    return VSCodeClaudeConfig(
        workspace_base=raw_workspace_base,
        max_sessions=max_sessions,
    )


def load_repo_vscodeclaude_config(repo_name: str) -> RepoVSCodeClaudeConfig:
    """Load repo-specific vscodeclaude config (setup commands).

    Args:
        repo_name: Repository name from config (e.g., "mcp_coder")

    Returns:
        RepoVSCodeClaudeConfig with optional setup_commands_windows/linux/macos
    """
    section = f"coordinator.repos.{repo_name}"

    # Batch fetch config values
    config = get_config_values(
        [
            (section, "setup_commands_windows", None),
            (section, "setup_commands_linux", None),
            (section, "setup_commands_macos", None),
        ]
    )

    result: RepoVSCodeClaudeConfig = {}

    # Parse setup_commands_windows if present
    windows_commands = config[(section, "setup_commands_windows")]
    if isinstance(windows_commands, list):
        result["setup_commands_windows"] = [str(c) for c in windows_commands]
    elif isinstance(windows_commands, str):
        try:
            parsed = json.loads(windows_commands)
            if isinstance(parsed, list):
                result["setup_commands_windows"] = parsed
        except json.JSONDecodeError:
            result["setup_commands_windows"] = [windows_commands]

    # Parse setup_commands_linux if present
    linux_commands = config[(section, "setup_commands_linux")]
    if isinstance(linux_commands, list):
        result["setup_commands_linux"] = [str(c) for c in linux_commands]
    elif isinstance(linux_commands, str):
        try:
            parsed = json.loads(linux_commands)
            if isinstance(parsed, list):
                result["setup_commands_linux"] = parsed
        except json.JSONDecodeError:
            result["setup_commands_linux"] = [linux_commands]

    # Parse setup_commands_macos if present
    macos_commands = config[(section, "setup_commands_macos")]
    if isinstance(macos_commands, list):
        result["setup_commands_macos"] = [str(c) for c in macos_commands]
    elif isinstance(macos_commands, str):
        try:
            parsed = json.loads(macos_commands)
            if isinstance(parsed, list):
                result["setup_commands_macos"] = parsed
        except json.JSONDecodeError:
            result["setup_commands_macos"] = [macos_commands]

    return result


# Re-export for backwards compatibility
get_github_username = get_authenticated_username


def get_repo_short_name(repo_config: dict[str, str]) -> str:
    """Extract short repo name from repo_url.

    Args:
        repo_config: Repository config dict with repo_url

    Returns:
        Short repo name (e.g., "mcp-coder" from the URL)
    """
    repo_url = repo_config.get("repo_url", "")
    if "/" in repo_url:
        url_clean = repo_url.rstrip("/")
        if url_clean.endswith(".git"):
            url_clean = url_clean[:-4]
        return url_clean.split("/")[-1]
    return "repo"


def get_repo_full_name(repo_config: dict[str, str]) -> str:
    """Extract full repo name (owner/repo) from repo_url.

    Args:
        repo_config: Repository config dict with repo_url

    Returns:
        Full repo name (e.g., "owner/repo")

    Raises:
        ValueError: If repo URL cannot be parsed
    """
    repo_url = repo_config.get("repo_url", "")
    if "/" in repo_url:
        url_clean = repo_url.rstrip("/")
        if url_clean.endswith(".git"):
            url_clean = url_clean[:-4]
        parts = url_clean.split("/")
        if len(parts) >= 2:
            return f"{parts[-2]}/{parts[-1]}"
    raise ValueError(f"Cannot parse repo URL: {repo_url}")


def repo_full_name_from_url(repo_url: str) -> str:
    """Extract full repo name (owner/repo) from repo URL.

    Args:
        repo_url: Repository URL like https://github.com/owner/repo.git

    Returns:
        Full repo name like "owner/repo"
    """
    try:
        repo_identifier = RepoIdentifier.from_repo_url(repo_url)
        return repo_identifier.full_name
    except ValueError:
        # Fallback: extract from URL directly
        url_clean = repo_url.rstrip("/")
        if url_clean.endswith(".git"):
            url_clean = url_clean[:-4]
        parts = url_clean.split("/")
        if len(parts) >= 2:
            return f"{parts[-2]}/{parts[-1]}"
        return ""


def sanitize_folder_name(name: str) -> str:
    """Sanitize string for use in folder names.

    Args:
        name: Input string (e.g., repo name)

    Returns:
        String with only alphanumeric, dash, underscore chars
    """
    # Replace any non-alphanumeric character (except dash and underscore) with dash
    sanitized = re.sub(r"[^a-zA-Z0-9_-]+", "-", name)
    # Collapse multiple dashes
    sanitized = re.sub(r"-{2,}", "-", sanitized)
    # Strip leading/trailing dashes
    sanitized = sanitized.strip("-")
    return sanitized


def _get_configured_repos() -> set[str]:
    """Get set of repo full names from config.

    Reads config file and extracts repo_url values from
    [coordinator.repos.*] sections, converting them to "owner/repo" format.

    Returns:
        Set of repo full names in "owner/repo" format. Invalid URLs are skipped.
    """
    config_data = load_config()
    repos_section = config_data.get("coordinator", {}).get("repos", {})

    configured_repos: set[str] = set()
    for _repo_name, repo_config in repos_section.items():
        repo_url = repo_config.get("repo_url", "")
        if repo_url:
            try:
                repo_full_name = get_repo_full_name({"repo_url": repo_url})
                configured_repos.add(repo_full_name)
            except ValueError:
                # Skip invalid repo URLs
                pass

    return configured_repos
