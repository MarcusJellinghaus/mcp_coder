"""Setup command for the MCP Coder CLI."""

import argparse
import logging
import os
import shlex
import sys
from pathlib import Path

from ...install.project_setup import SetupError, run_setup
from ...install.setup_state import (
    IGNORE_RULE,
    RECORD_NOT_IGNORED,
    SetupCheckError,
    check_setup,
)
from ...llm.claude_settings import scan_claude_settings_env
from ...utils.mcp_verification import get_bin_dir
from ...utils.setup_config import load_setup_config
from ..shared_args import add_project_dir_arg

logger = logging.getLogger(__name__)

# `setup --check` exit codes; the launchers compare them exactly.
CHECK_OK = 0
CHECK_WARNINGS = 10
CHECK_ENV_OVERRIDDEN = 11


def execute_setup(args: argparse.Namespace) -> int:
    """Run the project's [tool.mcp-coder.setup] steps, or check them.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Without ``--check``: 0 on success; 1 when the project directory is
        missing, the setup configuration is invalid, a step fails or setup
        changed files. With ``--check``: 0 OK, 10 warnings only (outdated,
        no setup record, an error), 11 a Claude settings file overrides a
        guarded launcher variable (outranks 10); see ``_execute_check``.
    """
    project_dir = Path(args.project_dir or ".").resolve()
    if args.check:
        return _execute_check(project_dir, args.skip_overrides)

    if not project_dir.is_dir():
        _log_missing_project_dir(project_dir)
        return 1

    try:
        run_setup(project_dir, refresh=args.refresh, skip_overrides=args.skip_overrides)
    except (ValueError, SetupError) as exc:
        logger.error(str(exc))
        return 1

    return 0


def _log_missing_project_dir(project_dir: Path) -> None:
    """Log that ``project_dir`` does not exist or is not a directory."""
    logger.error(
        "Project directory does not exist or is not a directory: %s", project_dir
    )


def _execute_check(project_dir: Path, skip_overrides: bool) -> int:
    """Check the project's setup and the Claude settings env, report both.

    The Claude settings check runs even when the project directory is missing
    or the setup configuration cannot be loaded, and prints last so its
    findings sit right above the launcher's prompt.

    Args:
        project_dir: Resolved project root.
        skip_overrides: The ``--skip-overrides`` flag, compared to the record.

    Returns:
        ``CHECK_OK`` (0) when setup is current and no settings file is in
        the way; ``CHECK_WARNINGS`` (10) for warnings only (outdated, no
        setup record, missing project directory, invalid configuration, a
        check command that cannot start or times out, an unreadable Claude
        settings file); ``CHECK_ENV_OVERRIDDEN`` (11) when a Claude settings
        file overrides a guarded launcher variable, which outranks 10.
    """
    if project_dir.is_dir():
        setup_rc = _check_setup_state(project_dir, skip_overrides)
    else:
        _log_missing_project_dir(project_dir)
        setup_rc = CHECK_WARNINGS
    return max(setup_rc, _check_claude_env(project_dir))


def _check_setup_state(project_dir: Path, skip_overrides: bool) -> int:
    """Check the project's setup against its record and report the result.

    Args:
        project_dir: Resolved project root.
        skip_overrides: The ``--skip-overrides`` flag, compared to the record.

    Returns:
        ``CHECK_OK`` when current, else ``CHECK_WARNINGS``.
    """
    try:
        config = load_setup_config(project_dir)
    except ValueError as exc:
        logger.error(str(exc))
        return CHECK_WARNINGS
    try:
        result = check_setup(project_dir, config, skip_overrides=skip_overrides)
    except SetupCheckError as exc:
        logger.error(str(exc))
        return CHECK_WARNINGS

    if result.status == "current":
        return CHECK_OK
    if result.status == "no_record":
        cause = f" ({result.reason})" if result.reason else ""
        print(f"No setup record in {project_dir}{cause}.")
    else:
        print(f"Project setup is outdated in {project_dir} ({result.reason}).")
    if result.output:
        print(result.output)
    if result.reason == RECORD_NOT_IGNORED:
        # Setup writes no record until the rule exists, so name it first.
        print(f"Add this line to {project_dir / '.gitignore'}:")
        print(f"  {IGNORE_RULE}")
        print("Then update it with:")
    else:
        print("Update it with:")
    print("  " + _update_command(project_dir, skip_overrides))
    return CHECK_WARNINGS


def _check_claude_env(project_dir: Path) -> int:
    """Report Claude settings files whose ``env`` overrides a launcher variable.

    No ``--settings`` file is scanned: the launchers pass none.

    Args:
        project_dir: Directory Claude will run in.

    Returns:
        ``CHECK_ENV_OVERRIDDEN`` on an override, else ``CHECK_WARNINGS`` on
        an unreadable settings file, else ``CHECK_OK``.
    """
    errors, warnings = scan_claude_settings_env(
        project_dir, settings_file=None, env=os.environ
    )
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error.message}")
    if errors:
        return CHECK_ENV_OVERRIDDEN
    return CHECK_WARNINGS if warnings else CHECK_OK


def _update_command(project_dir: Path, skip_overrides: bool) -> str:
    """Build the copy-paste command that brings the setup up to date.

    Args:
        project_dir: Resolved project root.
        skip_overrides: Repeat ``--skip-overrides`` in the command.

    Returns:
        The command line, naming the ``mcp-coder`` of the running environment.
    """
    exe_name = "mcp-coder.exe" if sys.platform == "win32" else "mcp-coder"
    exe = get_bin_dir(Path(sys.prefix)) / exe_name
    command = f"{_quote(str(exe))} setup --project-dir {_quote(str(project_dir))}"
    if skip_overrides:
        command += " --skip-overrides"
    return command


def _quote(arg: str) -> str:
    """Quote one argument for the platform's shell.

    Args:
        arg: The argument.

    Returns:
        The argument in double quotes on Windows, else ``shlex.quote``'d.
    """
    # One expression: code after a platform-guarded early return is reported
    # as unreachable under mypy's warn_unreachable.
    windows = sys.platform == "win32"
    return f'"{arg}"' if windows else shlex.quote(arg)


def configure_setup(parser: argparse.ArgumentParser) -> None:
    """Add the setup command's arguments."""
    add_project_dir_arg(
        parser, help="Project directory to set up (default: current directory)"
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--refresh",
        action="store_true",
        help="Pass --refresh to uv in the python built-in step.",
    )
    mode_group.add_argument(
        "--check",
        action="store_true",
        help="Report whether setup is current; run no step. Exit 0 OK, "
        "10 warnings (outdated, no setup record, errors), 11 a Claude settings "
        "file overrides a launcher variable.",
    )
    parser.add_argument(
        "--skip-overrides",
        action="store_true",
        help="Skip the [tool.mcp-coder.install-from-github] step in the python "
        "built-in step.",
    )
