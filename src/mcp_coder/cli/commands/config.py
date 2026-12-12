"""CLI command `mcp-coder config get`: read allowlisted config.toml values.

Skills cannot import Python or read ~/.mcp_coder/config.toml, so this command
prints the effective value of the readable keys. Values and JSON go to
stdout; warnings and errors go to stderr.
"""

import argparse
import json
import logging
import sys

from ...utils.log_utils import OUTPUT
from ...utils.user_config import get_readable_values

logger = logging.getLogger(__name__)


def _format(value: object) -> str:
    """Render a value for the plain-text output.

    Returns:
        An empty string for None (unset), else ``str(value)``.
    """
    return "" if value is None else str(value)


def execute_config(args: argparse.Namespace) -> int:
    """Route the config subcommands.

    Returns:
        Exit code of the subcommand, or 1 when no subcommand was given.
    """
    if not getattr(args, "config_subcommand", None):
        logger.error("Please specify a config subcommand (e.g., 'get')")
        logger.log(OUTPUT, "Try 'mcp-coder config --help' for more information.")
        return 1
    return execute_config_get(args)


def execute_config_get(args: argparse.Namespace) -> int:
    """Print the readable config values selected by ``args.key``.

    Returns:
        0 on success (also when a value fell back to its default with a
        warning), 1 for an unparseable config.toml or a wrong TOML type in the
        single-key form, 2 when no readable key matches.
    """
    try:
        values = get_readable_values(args.key)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if not values:
        print(f"{args.key}: not readable via config get", file=sys.stderr)
        return 2

    for entry in values.values():
        if "warning" in entry:
            print(f"Warning: {entry['warning']}", file=sys.stderr)

    if args.json:
        print(json.dumps(values))
    elif args.key in values:
        print(_format(values[args.key]["value"]))
    else:
        for key, entry in values.items():
            print(f"{key} = {_format(entry['value'])}")
    return 0
