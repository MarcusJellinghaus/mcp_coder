"""Main CLI entry point for MCP Coder."""

# ruff: noqa: E402 — faulthandler.enable() must run before the heavy
# imports below it; see the comment at its call site.

import argparse
import faulthandler
import sys
from typing import Any

# Enable faulthandler early to capture tracebacks on crashes (e.g. segfaults)
# before heavy imports. Zero cost, writes to stderr.
faulthandler.enable(file=sys.stderr, all_threads=True)

from .. import __version__
from .help import HelpHintArgumentParser, WideHelpFormatter
from .registry import COMMANDS, command_name, entry_for, load


def build_parser(selected: frozenset[str] | None = None) -> argparse.ArgumentParser:
    """Build the argument parser from the command registry.

    Every group and leaf gets its subparser with the registry's help text, so
    the command names are always known. Only the selected leaves get ``-h``
    and their arguments, which loads only those leaves' configure modules.

    Args:
        selected: Registry names of the leaves to configure; None configures
            every leaf (the full parser).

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
    owners: dict[str, Any] = {"": subparsers}

    for entry in COMMANDS:
        group, _, leaf = entry.name.rpartition(" ")
        if entry.kind == "group":
            group_parser = owners[group].add_parser(leaf, help=entry.summary)
            owners[entry.name] = group_parser.add_subparsers(
                dest=f"{entry.name.replace('-', '_')}_subcommand",
                help=entry.subcommands_help,
                metavar=entry.metavar,
            )
            continue
        chosen = selected is None or entry.name in selected
        kwargs: dict[str, Any] = {
            "help": argparse.SUPPRESS if entry.hidden else entry.summary,
            "add_help": chosen,
        }
        if entry.wide_help:
            kwargs["formatter_class"] = WideHelpFormatter
        leaf_parser = owners[group].add_parser(leaf, **kwargs)
        if chosen and entry.configure:
            load(entry.configure)(leaf_parser)

    return parser


def create_parser() -> argparse.ArgumentParser:
    """Create the full argument parser with every command configured.

    Returns:
        Configured ArgumentParser for the mcp-coder CLI.
    """
    return build_parser(None)


def _parse_args(
    argv: list[str] | None = None,
) -> tuple[argparse.ArgumentParser, argparse.Namespace]:
    """Parse the command line in two passes.

    Pass 1 builds the parser without any leaf's arguments and only finds the
    command name. Pass 2 configures that command alone and parses for real,
    so ``-h``, missing arguments and unknown options behave as with the full
    parser.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.

    Returns:
        The pass-2 parser and the parsed arguments.
    """
    args, _ = build_parser(frozenset()).parse_known_args(argv)
    name = command_name(args)
    parser = build_parser(frozenset({name}) if name else frozenset())
    return parser, parser.parse_args(argv)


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

    parser, args = _parse_args()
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
