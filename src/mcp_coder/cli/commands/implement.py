"""Implement command implementation.

This module provides the CLI command interface for the implement workflow,
which processes implementation tasks from the task tracker.
"""

import argparse
from typing import TYPE_CHECKING

from ...workflows.implement.core import run_implement_workflow
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)

if TYPE_CHECKING:
    from ..context import CommandContext


def execute_implement(args: argparse.Namespace, ctx: "CommandContext") -> int:
    """Execute the implement workflow command.

    The pipeline resolves ``ctx`` and wraps this call in the workflow error
    boundary.

    Args:
        args: Parsed command line arguments.
        ctx: Resolved workflow context.

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    del args  # everything the workflow needs is in ctx
    return run_implement_workflow(
        ctx.project_dir,
        ctx.provider,
        ctx.mcp_config,
        ctx.settings_file,
        ctx.update_issue_labels,
        ctx.post_issue_comments,
    )


def configure_implement(parser: argparse.ArgumentParser) -> None:
    """Add the implement command's arguments."""
    add_project_dir_arg(parser)
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    parser.add_argument(
        "--update-issue-labels",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Update GitHub issue labels on success/failure (default: from config)",
    )
    parser.add_argument(
        "--post-issue-comments",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Post GitHub comments on workflow failure (default: from config)",
    )
