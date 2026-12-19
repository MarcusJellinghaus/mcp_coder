"""Analyse-issue command implementation.

CLI interface of the analyse-issue workflow, which analyses a GitHub issue
and rewrites its body in the review layout.
"""

import argparse
import logging
from typing import TYPE_CHECKING

from ...workflows.analyse_issue import run_analyse_issue_workflow
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)

if TYPE_CHECKING:
    from ..context import CommandContext

logger = logging.getLogger(__name__)


def execute_analyse_issue(args: argparse.Namespace, ctx: "CommandContext") -> int:
    """Execute the analyse-issue workflow command.

    The workflow writes labels and comments on every run, so it refuses to
    start unless the repo config switches both on. The pipeline resolves
    ``ctx`` and wraps this call in the workflow error boundary.

    Args:
        args: Parsed command line arguments with ``issue_number``.
        ctx: Resolved workflow context.

    Returns:
        int: Exit code (0 for success, 1 for a refused start or an error)
    """
    if not (ctx.update_issue_labels and ctx.post_issue_comments):
        logger.error(
            "analyse-issue needs update_issue_labels and post_issue_comments "
            "on for this repository ([coordinator.repos.*] in config.toml)"
        )
        return 1
    return run_analyse_issue_workflow(
        args.issue_number,
        ctx.project_dir,
        ctx.provider,
        ctx.mcp_config,
        ctx.settings_file,
        auto_approve=args.auto_approve,
    )


def configure_analyse_issue(parser: argparse.ArgumentParser) -> None:
    """Add the analyse-issue command's arguments."""
    parser.epilog = (
        "Needs issue labels and comments switched on for the repository in config.toml."
    )
    parser.add_argument("issue_number", type=int, help="GitHub issue number to analyse")
    add_project_dir_arg(parser)
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help=(
            "Approve the issue (status-02, or status-01b if blocked) "
            "when no open questions remain"
        ),
    )
