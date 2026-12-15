"""Create plan command implementation.

This module provides the CLI command interface for the create-plan workflow,
which generates implementation plans for GitHub issues.
"""

import argparse
from typing import TYPE_CHECKING

from ...workflows.create_plan import run_create_plan_workflow
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)

if TYPE_CHECKING:
    from ..context import CommandContext


def execute_create_plan(args: argparse.Namespace, ctx: "CommandContext") -> int:
    """Execute the create-plan workflow command.

    The pipeline resolves ``ctx`` and wraps this call in the workflow error
    boundary.

    Args:
        args: Parsed command line arguments with ``issue_number``.
        ctx: Resolved workflow context.

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    return run_create_plan_workflow(
        args.issue_number,
        ctx.project_dir,
        ctx.provider,
        ctx.mcp_config,
        ctx.settings_file,
        ctx.update_issue_labels,
        ctx.post_issue_comments,
    )


def configure_create_plan(parser: argparse.ArgumentParser) -> None:
    """Add the create-plan command's arguments."""
    parser.epilog = "Sets failure labels and posts comments on error."
    parser.add_argument(
        "issue_number", type=int, help="GitHub issue number to create plan for"
    )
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
