"""Categorized help overview of the MCP Coder CLI."""

import argparse
import sys
from typing import NoReturn

from .. import __version__
from .registry import ENTRIES, HELP_CATEGORIES


class HelpHintArgumentParser(argparse.ArgumentParser):
    """ArgumentParser subclass that appends a help hint on errors.

    On parse errors, prints a GNU-style hint:
        Try '<prog> --help' for more information.

    Subparsers automatically inherit this class via argparse internals.
    """

    def error(self, message: str) -> NoReturn:
        """Print usage, error message, and help hint, then exit with code 2."""
        self.print_usage(sys.stderr)
        self._print_message(f"{self.prog}: error: {message}\n", sys.stderr)
        self._print_message(
            f"Try '{self.prog} --help' for more information.\n", sys.stderr
        )
        self.exit(2)


class WideHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Custom formatter with wider help position for longer command names."""

    def __init__(
        self,
        prog: str,
        indent_increment: int = 2,
        max_help_position: int = 32,
        width: int | None = None,
    ) -> None:
        super().__init__(prog, indent_increment, max_help_position, width)


def get_help_text() -> str:
    """Render unified help text with version, options, and categorized commands.

    Returns:
        Formatted help text with version header, OPTIONS section and one section
        per help category.
    """
    max_width = max(len(name) for _, names in HELP_CATEGORIES for name in names)
    option_width = max_width  # align OPTIONS section with commands
    lines = [
        "mcp-coder - AI-powered software development automation toolkit",
        f"mcp-coder {__version__}",
        "",
        "Usage: mcp-coder <command> [options]",
        "",
        "OPTIONS",
        f"  {'--version':<{option_width}}  Show version number",
        f"  {'--log-level LEVEL':<{option_width}}  Set logging level"
        " (DEBUG, INFO, OUTPUT, WARNING, ERROR, CRITICAL)",
    ]
    for title, names in HELP_CATEGORIES:
        lines.append("")
        lines.append(title)
        for name in names:
            lines.append(f"  {name:<{max_width}}  {ENTRIES[name].summary}")
    lines.append("")
    lines.append("Run 'mcp-coder <command> --help' for command-specific options.")
    return "\n".join(lines)


def execute_help(args: argparse.Namespace) -> int:  # pylint: disable=unused-argument
    """Print the categorized help overview.

    Runs for ``mcp-coder``, ``mcp-coder help`` and ``--help`` / ``-h`` with or
    without a command.

    Args:
        args: Parsed command-line arguments (unused; handlers take ``args``).

    Returns:
        0.
    """
    print(get_help_text())
    return 0
