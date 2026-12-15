"""Categorized help overview of the MCP Coder CLI."""

import argparse

from .. import __version__
from .registry import ENTRIES, HELP_CATEGORIES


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
