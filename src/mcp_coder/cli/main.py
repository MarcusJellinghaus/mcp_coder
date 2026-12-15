"""Main CLI entry point for MCP Coder."""

# ruff: noqa: E402 — faulthandler.enable() must run before the heavy
# imports below it; see the comment at its call site.

import argparse
import faulthandler
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

# Enable faulthandler early to capture tracebacks on crashes (e.g. segfaults)
# before heavy imports. Zero cost, writes to stderr.
faulthandler.enable(file=sys.stderr, all_threads=True)

from .. import __version__
from ..llm.run_context import set_workflow
from ..mcp_workspace_github import set_traffic_log_context
from ..utils.log_utils import OUTPUT, setup_logging
from ..utils.ssl_setup import ensure_truststore
from .commands.check_file_sizes import execute_check_file_sizes
from .commands.commit import execute_commit_auto
from .commands.config import execute_config
from .commands.coordinator.commands import (
    execute_coordinator_run,
    execute_coordinator_test,
)
from .commands.coordinator.commands_vscodeclaude import (
    execute_coordinator_vscodeclaude,
    execute_coordinator_vscodeclaude_status,
)
from .commands.coordinator.issue_stats import execute_coordinator_issue_stats
from .commands.create_plan import execute_create_plan
from .commands.create_pr import execute_create_pr
from .commands.define_labels import execute_define_labels
from .commands.fix_ci import execute_fix_ci
from .commands.fix_conflict import execute_fix_conflict
from .commands.gh_tool import execute_checkout_issue_branch, execute_get_base_branch
from .commands.git_tool import execute_compact_diff
from .commands.help import get_help_text
from .commands.hub import execute_hub
from .commands.icoder import execute_icoder
from .commands.implement import execute_implement
from .commands.init import execute_init
from .commands.install import execute_install
from .commands.prompt import execute_prompt
from .commands.rebase import execute_rebase
from .commands.review import execute_review_implementation, execute_review_plan
from .commands.setup import execute_setup
from .commands.verify import execute_verify
from .gh_parsers import add_gh_tool_parsers, add_git_tool_parsers
from .interactive_parsers import (
    add_hub_parser,
    add_icoder_parser,
    add_vscodeclaude_parsers,
)
from .parsers import (
    HelpHintArgumentParser,
    WideHelpFormatter,
    add_check_parsers,
    add_commit_parsers,
    add_config_parsers,
    add_init_parser,
    add_install_parser,
    add_issue_timeline_parser,
    add_prompt_parser,
    add_setup_parser,
    add_verify_parser,
)
from .workflow_parsers import (
    add_coordinator_parsers,
    add_create_plan_parser,
    add_create_pr_parser,
    add_fix_ci_parser,
    add_fix_conflict_parser,
    add_implement_parser,
    add_rebase_parser,
    add_review_implementation_parser,
    add_review_plan_parser,
)

# Logger will be initialized in main()
logger = logging.getLogger(__name__)

_INFO_COMMANDS = frozenset({"coordinator"})


def _resolve_log_level(args: argparse.Namespace) -> str:
    """Resolve the effective log level based on command and explicit flag.

    Coordinator defaults to INFO (it sets --log-level INFO for sub-commands).
    All other commands default to OUTPUT for clean CLI output.
    An explicit --log-level always wins.

    Returns:
        The log level string to pass to setup_logging.
    """
    if args.log_level is not None:
        return str(args.log_level)
    if args.command in _INFO_COMMANDS:
        return "INFO"
    return "OUTPUT"


def _command_name(args: argparse.Namespace) -> str:
    """Return the catalog name of the parsed command, e.g. "vscodeclaude launch".

    Returns:
        The command name, followed by its subcommand if any.
    """
    cmd = str(args.command)
    sub = getattr(args, f"{cmd.replace('-', '_')}_subcommand", None)
    return f"{cmd} {sub}" if sub else cmd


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


def create_parser() -> argparse.ArgumentParser:
    """Create and configure argument parser.

    Returns:
        Configured ArgumentParser for the mcp-coder CLI.
    """
    parser = HelpHintArgumentParser(
        prog="mcp-coder",
        description="AI-powered software development automation toolkit",
        formatter_class=WideHelpFormatter,
        add_help=False,
    )

    parser.add_argument(
        "--help",
        "-h",
        action="store_true",
        default=False,
        dest="help",
        help=argparse.SUPPRESS,
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    parser.add_argument(
        "--log-level",
        type=str.upper,
        choices=["DEBUG", "INFO", "OUTPUT", "WARNING", "ERROR", "CRITICAL"],
        default=None,
        help="Set the logging level (default: OUTPUT, or INFO for coordinator)",
        metavar="LEVEL",
    )

    # Add subparsers for commands
    subparsers = parser.add_subparsers(
        dest="command",
        help="Available commands",
        metavar="COMMAND",
    )

    # Simple commands without subparsers
    subparsers.add_parser("help", help=argparse.SUPPRESS)
    add_init_parser(subparsers)
    add_install_parser(subparsers)
    add_setup_parser(subparsers)
    add_verify_parser(subparsers)

    # Add command parsers from parsers module
    add_prompt_parser(subparsers)
    add_commit_parsers(subparsers)
    add_implement_parser(subparsers)
    add_icoder_parser(subparsers)
    add_hub_parser(subparsers)
    add_rebase_parser(subparsers)
    add_create_plan_parser(subparsers)
    add_review_plan_parser(subparsers)
    add_review_implementation_parser(subparsers)
    add_create_pr_parser(subparsers)
    add_fix_conflict_parser(subparsers)
    add_fix_ci_parser(subparsers)
    add_coordinator_parsers(subparsers)
    add_check_parsers(subparsers)
    add_gh_tool_parsers(subparsers)
    add_git_tool_parsers(subparsers)
    add_config_parsers(subparsers)
    add_issue_timeline_parser(subparsers)
    add_vscodeclaude_parsers(subparsers)

    return parser


def _handle_coordinator_command(args: argparse.Namespace) -> int:
    """Handle coordinator command (flat, no subcommands).

    Returns:
        Exit code from the executed coordinator action.
    """
    if args.dry_run:
        # Validate dry-run args
        if not args.repo:
            logger.error("--dry-run requires --repo NAME")
            logger.log(
                OUTPUT,
                "Try 'mcp-coder coordinator --help' for more information.",
            )
            return 1
        if not args.branch_name:
            logger.error("--dry-run requires --branch-name BRANCH")
            logger.log(
                OUTPUT,
                "Try 'mcp-coder coordinator --help' for more information.",
            )
            return 1
        # Map args to what execute_coordinator_test expects
        args.repo_name = args.repo
        args.log_level = args.coordinator_log_level
        return execute_coordinator_test(args)
    else:
        # Validate run args
        if not args.all and not args.repo:
            logger.error("Either --all or --repo must be specified")
            logger.log(
                OUTPUT,
                "Try 'mcp-coder coordinator --help' for more information.",
            )
            return 1
        return execute_coordinator_run(args)


def _handle_check_command(args: argparse.Namespace) -> int:
    """Handle check subcommands.

    Returns:
        Exit code from the executed check subcommand.
    """
    if hasattr(args, "check_subcommand") and args.check_subcommand:
        if args.check_subcommand == "branch-status":
            from .commands.check_branch_status import (  # noqa: PLC0415  # startup
                execute_check_branch_status,
            )

            return execute_check_branch_status(args)
        elif args.check_subcommand == "file-size":
            return execute_check_file_sizes(args)
        return 1  # unreachable: argparse validates subcommand choices
    else:
        logger.debug("Check subcommand required")
        logger.error(
            "Please specify a check subcommand (e.g., 'branch-status', 'file-size')"
        )
        logger.log(OUTPUT, "Try 'mcp-coder check --help' for more information.")
        return 1


def _handle_gh_tool_command(args: argparse.Namespace) -> int:
    """Handle gh-tool subcommands.

    Returns:
        Exit code from the executed gh-tool subcommand.
    """
    if hasattr(args, "gh_tool_subcommand") and args.gh_tool_subcommand:
        if args.gh_tool_subcommand == "get-base-branch":
            return execute_get_base_branch(args)
        elif args.gh_tool_subcommand == "define-labels":
            return execute_define_labels(args)
        elif args.gh_tool_subcommand == "issue-stats":
            return execute_coordinator_issue_stats(args)
        elif args.gh_tool_subcommand == "set-status":
            from .commands.set_status import (  # noqa: PLC0415  # startup
                execute_set_status,
            )

            return execute_set_status(args)
        elif args.gh_tool_subcommand == "merge-pr":
            from .commands.merge_pr import (  # noqa: PLC0415  # startup
                execute_merge_pr,
            )

            return execute_merge_pr(args)
        elif args.gh_tool_subcommand == "checkout-issue-branch":
            return execute_checkout_issue_branch(args)
        return 1  # unreachable: argparse validates subcommand choices
    else:
        logger.debug("gh-tool subcommand required")
        logger.error(
            "Please specify a gh-tool subcommand"
            " (e.g., 'get-base-branch', 'define-labels', 'issue-stats',"
            " 'set-status', 'merge-pr', 'checkout-issue-branch')"
        )
        logger.log(OUTPUT, "Try 'mcp-coder gh-tool --help' for more information.")
        return 1


def _handle_vscodeclaude_command(args: argparse.Namespace) -> int:
    """Handle vscodeclaude subcommands.

    Returns:
        Exit code from the executed vscodeclaude subcommand.
    """
    if hasattr(args, "vscodeclaude_subcommand") and args.vscodeclaude_subcommand:
        if args.vscodeclaude_subcommand == "launch":
            return execute_coordinator_vscodeclaude(args)
        elif args.vscodeclaude_subcommand == "status":
            return execute_coordinator_vscodeclaude_status(args)
        return 1  # unreachable: argparse validates subcommand choices
    else:
        logger.debug("vscodeclaude subcommand required")
        logger.error("Please specify a subcommand (e.g., 'launch', 'status')")
        logger.log(
            OUTPUT,
            "Try 'mcp-coder vscodeclaude --help' for more information.",
        )
        return 1


def _handle_git_tool_command(args: argparse.Namespace) -> int:
    """Handle git-tool subcommands.

    Returns:
        Exit code from the executed git-tool subcommand.
    """
    if hasattr(args, "git_tool_subcommand") and args.git_tool_subcommand:
        if args.git_tool_subcommand == "compact-diff":
            return execute_compact_diff(args)
        return 1  # unreachable: argparse validates subcommand choices
    else:
        logger.debug("git-tool subcommand required")
        logger.error("Please specify a git-tool subcommand (e.g., 'compact-diff')")
        logger.log(OUTPUT, "Try 'mcp-coder git-tool --help' for more information.")
        return 1


def main() -> int:  # noqa: C901  # complexity baseline, #1766
    """Main CLI entry point.

    Returns:
        Exit code (0 for success, 1 for user error, 2 for unexpected error).
    """
    # Ensure stdout/stderr use UTF-8 on all platforms (e.g. Windows cp1252 default).
    # Required by git-tool compact-diff, which outputs raw diff text that may contain
    # Unicode characters (e.g. emoji in commit messages or source files).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    # Parse arguments first to get log level
    parser = create_parser()
    args = parser.parse_args()
    if args.command == "init" and args.dry_run and not args.update:
        parser.error("--dry-run requires --update")
    workflow: str | None = None
    if args.command:
        command = _command_name(args)
        set_traffic_log_context(command)
        workflow = command.replace(" ", "-")
        set_workflow(workflow)

    # Initialize logging with resolved level
    log_level = _resolve_log_level(args)
    # Dispatched sub-commands read args.log_level: they need the resolved level.
    args.log_level = log_level
    # Jenkins executor builds also log INFO to a file; the console keeps log_level.
    log_file = _detailed_log_file(workflow)
    if log_file:
        setup_logging("INFO", log_file, console_level=log_level)
    else:
        setup_logging(log_level)
    ensure_truststore()

    try:
        logger.debug(
            f"Starting mcp-coder CLI: command={args.command}, log_level={args.log_level}"
        )

        # Unified help: no command, "help" command, or --help flag
        if not args.command or args.command == "help" or args.help:
            help_text = get_help_text()
            print(help_text)
            return 0

        # Route to appropriate command handler
        if args.command == "init":
            return execute_init(args)
        elif args.command == "install":
            return execute_install(args)
        elif args.command == "setup":
            return execute_setup(args)
        elif args.command == "verify":
            return execute_verify(args)
        elif args.command == "prompt":
            return execute_prompt(args)
        elif args.command == "commit":
            return execute_commit_auto(args)
        elif args.command == "implement":
            return execute_implement(args)
        elif args.command == "rebase":
            return execute_rebase(args)
        elif args.command == "icoder":
            return execute_icoder(args)
        elif args.command == "hub":
            return execute_hub(args)
        elif args.command == "create-plan":
            return execute_create_plan(args)
        elif args.command == "review-plan":
            return execute_review_plan(args)
        elif args.command == "review-implementation":
            return execute_review_implementation(args)
        elif args.command == "create-pr":
            return execute_create_pr(args)
        elif args.command == "fix-conflict":
            return execute_fix_conflict(args)
        elif args.command == "fix-ci":
            return execute_fix_ci(args)
        elif args.command == "coordinator":
            return _handle_coordinator_command(args)
        elif args.command == "check":
            return _handle_check_command(args)
        elif args.command == "gh-tool":
            return _handle_gh_tool_command(args)
        elif args.command == "git-tool":
            return _handle_git_tool_command(args)
        elif args.command == "config":
            return execute_config(args)
        elif args.command == "issue-timeline":
            from .commands.issue_timeline import (  # noqa: PLC0415  # startup
                execute_issue_timeline,
            )

            return execute_issue_timeline(args)
        elif args.command == "vscodeclaude":
            return _handle_vscodeclaude_command(args)

        return 1  # unreachable: argparse validates command choices

    except KeyboardInterrupt:
        logger.info("CLI interrupted by user")
        logger.log(OUTPUT, "Operation cancelled by user.")
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error(f"Unexpected error in CLI: {e}", exc_info=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
