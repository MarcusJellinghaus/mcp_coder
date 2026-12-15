"""Create PR command implementation.

This module provides the CLI command interface for the create-pr workflow,
which generates PR summaries and cleans up repository state.
"""

import argparse
from typing import TYPE_CHECKING

from ...workflows.create_pr.core import run_create_pr_workflow
from ..shared_args import (
    add_auto_merge_arg,
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)

if TYPE_CHECKING:
    from ..context import CommandContext


def execute_create_pr(args: argparse.Namespace, ctx: "CommandContext") -> int:
    """Execute the create-pr workflow command.

    The pipeline resolves ``ctx`` (including ``auto_merge``) and wraps this
    call in the workflow error boundary.

    Args:
        args: Parsed command line arguments.
        ctx: Resolved workflow context.

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    del args  # everything the workflow needs is in ctx
    return run_create_pr_workflow(
        ctx.project_dir,
        ctx.provider,
        ctx.mcp_config,
        ctx.settings_file,
        ctx.update_issue_labels,
        ctx.post_issue_comments,
        auto_merge=ctx.auto_merge,
    )


def configure_create_pr(parser: argparse.ArgumentParser) -> None:
    """Add the create-pr command's arguments."""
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
    add_auto_merge_arg(parser)
