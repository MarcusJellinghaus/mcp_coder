"""Fix-ci command implementation.

This module provides the CLI command interface for the fix-ci workflow,
which reuses the CI auto-fix loop to try to resolve a failing PR's CI
(dispatched from ``status-82:fixing-ci`` via Jenkins).
"""

import argparse
from typing import TYPE_CHECKING

from ...workflows.fix_ci.core import run_fix_ci_workflow
from ..shared_args import (
    add_auto_merge_arg,
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)

if TYPE_CHECKING:
    from ..context import CommandContext


def execute_fix_ci(args: argparse.Namespace, ctx: "CommandContext") -> int:
    """Execute the fix-ci workflow command.

    The pipeline resolves ``ctx`` (including ``auto_merge``) and wraps this
    call in the workflow error boundary.

    Args:
        args: Parsed command line arguments.
        ctx: Resolved workflow context.

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    del args  # everything the workflow needs is in ctx
    return run_fix_ci_workflow(
        ctx.project_dir,
        ctx.provider,
        ctx.mcp_config,
        ctx.settings_file,
        ctx.update_issue_labels,
        ctx.post_issue_comments,
        auto_merge=ctx.auto_merge,
    )


def configure_fix_ci(parser: argparse.ArgumentParser) -> None:
    """Add the fix-ci command's arguments."""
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
