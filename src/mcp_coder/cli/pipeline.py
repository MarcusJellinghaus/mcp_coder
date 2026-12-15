"""Run pipeline of the MCP Coder CLI: everything between parsing and the handler.

``main()`` imports this module lazily, so ``--version`` and ``<cmd> --help``
(which exit inside ``parse_args``) never load it. Heavy modules (PyGithub via
``mcp_workspace_github``, ``llm``, truststore) are imported inside
``run_command``, so a run without a command never loads the first two.
"""

import argparse
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from ..utils.log_utils import OUTPUT, setup_logging
from .registry import ENTRIES, CommandEntry, command_name, load

logger = logging.getLogger(__name__)


def _resolve_log_level(entry: CommandEntry, args: argparse.Namespace) -> str:
    """Resolve the effective log level from the explicit flag and the entry.

    Coordinator defaults to INFO (it sets --log-level INFO for sub-commands).
    All other commands default to OUTPUT for clean CLI output.
    An explicit --log-level always wins.

    Returns:
        The log level string to pass to setup_logging.
    """
    if args.log_level is not None:
        return str(args.log_level)
    return entry.log_level


def _detailed_log_file(workflow: str | None) -> str | None:
    """Path of the detailed INFO log file of a Jenkins executor run, or None.

    Only executor builds set both ``BUILD_URL`` and ``MCP_CODER_PROJECT_DIR``;
    local runs and the coordinator job get no file. The environment is the
    source because logging starts before ``--project-dir`` is resolved. A
    project dir that does not exist is stale: nothing is created there.

    Args:
        workflow: Hyphenated command name, or None when no command was given.

    Returns:
        ``<project_dir>/logs/mcp_coder_<workflow>_<UTC stamp>_<pid>.jsonl``,
        or None.
    """
    project_dir = os.environ.get("MCP_CODER_PROJECT_DIR")
    if not workflow or not os.environ.get("BUILD_URL") or not project_dir:
        return None
    if not Path(project_dir).is_dir():
        return None
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = f"mcp_coder_{workflow}_{stamp}_{os.getpid()}.jsonl"
    return str(Path(project_dir) / "logs" / name)


def _setup(entry: CommandEntry, args: argparse.Namespace) -> None:
    """Register the command, set up logging and activate truststore.

    Args:
        entry: Registry entry of the parsed command.
        args: Parsed arguments; ``args.log_level`` is set to the resolved
            level, which dispatched sub-commands read.
    """
    name = command_name(args)
    workflow: str | None = None
    if name:
        from ..llm.run_context import (  # noqa: PLC0415  # startup
            set_workflow,
        )
        from ..mcp_workspace_github import (  # noqa: PLC0415  # startup
            set_traffic_log_context,
        )

        set_traffic_log_context(name)
        workflow = name.replace(" ", "-")
        set_workflow(workflow)

    log_level = _resolve_log_level(entry, args)
    args.log_level = log_level
    # Jenkins executor builds also log INFO to a file; the console keeps log_level.
    log_file = _detailed_log_file(workflow)
    if log_file:
        setup_logging("INFO", log_file, console_level=log_level)
    else:
        setup_logging(log_level)

    from ..utils.ssl_setup import ensure_truststore  # noqa: PLC0415  # startup

    ensure_truststore()


def _run_workflow(entry: CommandEntry, args: argparse.Namespace) -> int:
    """Resolve the command's context and run its handler in the workflow boundary.

    Runs inside the CLI boundary of ``run_command``, so these ``except``
    clauses win. ``BaseException`` subclasses such as ``SystemExit`` pass
    through.

    Args:
        entry: Registry entry of a command with a ``context``.
        args: Parsed command-line arguments.

    Returns:
        The handler's exit code, or 1 when resolution or the handler failed.
    """
    from . import context  # noqa: PLC0415  # startup

    assert entry.handler is not None  # noqa: S101  # nosec B101  # only leaves have a context
    try:
        if entry.context == "fix-conflict":
            ctx = context.resolve_fix_conflict_context(args)
        else:
            ctx = context.resolve_workflow_context(
                entry.name, args, auto_merge=entry.auto_merge
            )
        exit_code: int = load(entry.handler)(args, ctx)
        return exit_code

    except ValueError as e:
        logger.error(f"Invalid project directory: {e}")
        return 1

    except KeyboardInterrupt:
        logger.log(OUTPUT, "Operation cancelled by user.")
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # workflow command error boundary
        logger.error(f"Unexpected error in {entry.name} command: {e}", exc_info=True)
        return 1


def run_command(entry: CommandEntry, args: argparse.Namespace) -> int:
    """Set up the run and dispatch the parsed command to its handler.

    Args:
        entry: Registry entry of the parsed command (the ``help`` entry when
            no command was given).
        args: Parsed command-line arguments.

    Returns:
        Exit code (0 for success, 1 for user error, 2 for unexpected error).
    """
    _setup(entry, args)

    try:
        logger.debug(
            f"Starting mcp-coder CLI: command={args.command}, log_level={args.log_level}"
        )

        # Unified help: no command, "help" command, or --help flag
        if args.help or entry.hidden:
            entry = ENTRIES["help"]

        # Only groups have no handler: the subcommand is missing
        if entry.handler is None:
            if entry.required_debug:
                logger.debug(entry.required_debug)
            logger.error(entry.required_error)
            logger.log(
                OUTPUT, f"Try 'mcp-coder {entry.name} --help' for more information."
            )
            return 1

        if entry.context:
            return _run_workflow(entry, args)

        exit_code: int = load(entry.handler)(args)
        return exit_code

    except KeyboardInterrupt:
        logger.info("CLI interrupted by user")
        logger.log(OUTPUT, "Operation cancelled by user.")
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error(f"Unexpected error in CLI: {e}", exc_info=True)
        return 2
