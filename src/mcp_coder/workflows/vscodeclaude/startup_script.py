"""Session spec and thin launcher script for vscodeclaude sessions."""

import logging
import platform
import sys
from pathlib import Path

from .config import get_vscodeclaude_config
from .templates import LAUNCHER_POSIX, LAUNCHER_WINDOWS
from .types import DEFAULT_PROMPT_TIMEOUT, SessionSpec, write_session_spec
from .workspace import _MCP_CONFIG_FILES

logger = logging.getLogger(__name__)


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

        # This file is at: /path/to/project/src/mcp_coder/workflows/vscodeclaude/startup_script.py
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
