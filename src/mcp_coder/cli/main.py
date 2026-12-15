"""Main CLI entry point for MCP Coder."""

# ruff: noqa: E402 — faulthandler.enable() must run before the heavy
# imports below it; see the comment at its call site.

import argparse
import faulthandler
import sys

# Enable faulthandler early to capture tracebacks on crashes (e.g. segfaults)
# before heavy imports. Zero cost, writes to stderr.
faulthandler.enable(file=sys.stderr, all_threads=True)

from .. import __version__
from .gh_parsers import add_gh_tool_parsers, add_git_tool_parsers
from .help import HelpHintArgumentParser, WideHelpFormatter
from .interactive_parsers import (
    add_hub_parser,
    add_icoder_parser,
    add_vscodeclaude_parsers,
)
from .parsers import (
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
from .registry import entry_for, load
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


def main() -> int:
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

    parser = create_parser()
    args = parser.parse_args()
    entry = entry_for(args)
    # Argument checks argparse cannot express; parser.error exits before logging.
    if entry.validate:
        load(entry.validate)(args, parser)

    from . import (  # noqa: PLC0415  # startup: --version and <cmd> --help skip it
        pipeline,
    )

    return pipeline.run_command(entry, args)


if __name__ == "__main__":
    sys.exit(main())
