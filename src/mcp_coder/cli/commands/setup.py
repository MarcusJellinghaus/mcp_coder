"""Setup command for the MCP Coder CLI."""

import argparse
import logging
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
from ...utils.mcp_verification import get_bin_dir
from ...utils.setup_config import load_setup_config

logger = logging.getLogger(__name__)


def execute_setup(args: argparse.Namespace) -> int:
    """Run the project's [tool.mcp-coder.setup] steps, or check them.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Without ``--check``: 0 on success; 1 when the project directory is
        missing, the setup configuration is invalid, a step fails or setup
        changed files. With ``--check``: 0 when setup is current, 1 when it
        is outdated or there is no setup record, 2 on an error (missing
        project directory, invalid configuration, a check command that
        cannot start or times out).
    """
    project_dir = Path(args.project_dir or ".").resolve()
    if not project_dir.is_dir():
        logger.error(
            "Project directory does not exist or is not a directory: %s", project_dir
        )
        return 2 if args.check else 1

    if args.check:
        return _execute_check(project_dir, args.skip_overrides)

    try:
        run_setup(project_dir, refresh=args.refresh, skip_overrides=args.skip_overrides)
    except (ValueError, SetupError) as exc:
        logger.error(str(exc))
        return 1

    return 0


def _execute_check(project_dir: Path, skip_overrides: bool) -> int:
    """Check the project's setup against its record and report the result.

    Args:
        project_dir: Resolved project root.
        skip_overrides: The ``--skip-overrides`` flag, compared to the record.

    Returns:
        0 when current, 1 when outdated or no record, 2 on an error.
    """
    try:
        config = load_setup_config(project_dir)
    except ValueError as exc:
        logger.error(str(exc))
        return 2
    try:
        result = check_setup(project_dir, config, skip_overrides=skip_overrides)
    except SetupCheckError as exc:
        logger.error(str(exc))
        return 2

    if result.status == "current":
        return 0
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
    return 1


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
