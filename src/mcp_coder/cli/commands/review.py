"""Review command implementations (``review-plan`` / ``review-implementation``).

These are thin CLI entry points over :func:`run_review_workflow`. The pipeline
resolves the shared workflow context (project directory, LLM method, MCP
config, settings, issue-interaction flags) and wraps the call in the workflow
error boundary; both verbs share one ``_execute_review`` helper that dispatches
to the review engine with the appropriate :class:`ReviewConfig` instance. No
``issue_number`` positional is accepted; the issue is derived from the current
branch inside the workflow.
"""

import argparse
from typing import TYPE_CHECKING

from ...workflows.review.config import (
    REVIEW_IMPLEMENTATION,
    REVIEW_PLAN,
    ReviewConfig,
)
from ...workflows.review.core import run_review_workflow
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)

if TYPE_CHECKING:
    from ..context import CommandContext


def execute_review_plan(args: argparse.Namespace, ctx: "CommandContext") -> int:
    """Execute the ``review-plan`` workflow command.

    Args:
        args: Parsed command line arguments.
        ctx: Resolved workflow context.

    Returns:
        int: Exit code propagated from :func:`run_review_workflow`.
    """
    del args  # everything the workflow needs is in ctx
    return _execute_review(ctx, REVIEW_PLAN)


def execute_review_implementation(
    args: argparse.Namespace, ctx: "CommandContext"
) -> int:
    """Execute the ``review-implementation`` workflow command.

    Args:
        args: Parsed command line arguments.
        ctx: Resolved workflow context.

    Returns:
        int: Exit code propagated from :func:`run_review_workflow`.
    """
    del args  # everything the workflow needs is in ctx
    return _execute_review(ctx, REVIEW_IMPLEMENTATION)


def _execute_review(ctx: "CommandContext", config: ReviewConfig) -> int:
    """Run the shared review workflow for ``config`` with the resolved context.

    Args:
        ctx: Resolved workflow context.
        config: The static review workflow config (``REVIEW_PLAN`` or
            ``REVIEW_IMPLEMENTATION``).

    Returns:
        int: Exit code (0 for success, 1 for error).
    """
    return run_review_workflow(
        config,
        ctx.project_dir,
        ctx.provider,
        ctx.mcp_config,
        ctx.settings_file,
        ctx.update_issue_labels,
        ctx.post_issue_comments,
    )


def configure_review_plan(parser: argparse.ArgumentParser) -> None:
    """Add the review-plan command's arguments."""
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


def configure_review_implementation(parser: argparse.ArgumentParser) -> None:
    """Add the review-implementation command's arguments."""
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
