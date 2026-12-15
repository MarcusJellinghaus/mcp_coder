"""Argument definitions for interactive-development CLI commands."""

from __future__ import annotations

import argparse

from .shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)


def configure_vscodeclaude_launch(parser: argparse.ArgumentParser) -> None:
    """Add the vscodeclaude launch command's arguments."""
    parser.add_argument(
        "--repo",
        type=str,
        metavar="NAME",
        help="Filter to specific repository only",
    )
    parser.add_argument(
        "--max-sessions",
        type=int,
        metavar="N",
        help="Override max concurrent sessions (default: from config or 3)",
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete stale clean folders (without this flag, only lists them)",
    )
    parser.add_argument(
        "--intervene",
        action="store_true",
        help="Force open a bot_busy issue for debugging",
    )
    parser.add_argument(
        "--issue",
        type=int,
        metavar="NUMBER",
        help="Issue number for intervention mode (requires --intervene)",
    )
    parser.add_argument(
        "--no-install-from-github",
        action="store_true",
        help="Skip installing packages from GitHub even when configured in pyproject.toml",
    )


def configure_vscodeclaude_status(parser: argparse.ArgumentParser) -> None:
    """Add the vscodeclaude status command's arguments."""
    parser.add_argument(
        "--repo",
        type=str,
        metavar="NAME",
        help="Filter to specific repository only",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Dump the full detection signals and decision per session (read-only)",
    )


def configure_icoder(parser: argparse.ArgumentParser) -> None:
    """Add the icoder command's arguments."""
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    add_project_dir_arg(parser)
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        metavar="SECONDS",
        help="LLM inactivity timeout in seconds — max silence before cancelling (default: 300)",
    )
    parser.add_argument(
        "--no-format-tools",
        action="store_true",
        help="Disable tool output formatting (show raw output)",
    )

    # Session continuation options (all three are mutually exclusive)
    continue_group = parser.add_mutually_exclusive_group()
    continue_group.add_argument(
        "--continue-session-from",
        type=str,
        metavar="FILE",
        help="Resume conversation from a specific .jsonl event-log file",
    )
    continue_group.add_argument(
        "--continue-session",
        action="store_true",
        help="Open a session picker over prior icoder logs in the project",
    )
    continue_group.add_argument(
        "--session-id",
        type=str,
        metavar="ID",
        help="Direct session ID for continuation",
    )
    parser.add_argument(
        "--initial-color",
        type=str,
        default=None,
        metavar="COLOR",
        help="Set prompt border color at startup (named color or hex code)",
    )
    parser.add_argument(
        "--tool-display",
        choices=["oneline", "compressed"],
        default="compressed",
        help="Default tier for tool display blocks (default: compressed)",
    )


def configure_hub(parser: argparse.ArgumentParser) -> None:
    """Add the hub command's arguments."""
    parser.add_argument(
        "--no-launch",
        action="store_true",
        help="Turn Launch interactive / bot off for this run (not saved)",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start in the tray with the window hidden (not saved)",
    )
