"""CLI handler for the gh-tool issue-stats command.

This module resolves the command arguments and calls the issue statistics
logic in workflows/coordinator/issue_stats.py.
"""

import argparse
import logging

from ....workflows.coordinator.issue_stats import run_issue_stats
from ....workflows.utils import resolve_project_dir

logger = logging.getLogger(__name__)


def execute_coordinator_issue_stats(args: argparse.Namespace) -> int:
    """Execute coordinator issue-stats command.

    Args:
        args: Parsed arguments with:
            - project_dir: Optional project directory path
            - filter: Category filter ('all', 'human', 'bot')
            - details: Show individual issue details

    Returns:
        Exit code (0 for success, 1 for error)
    """
    try:
        logger.info("Starting coordinator issue-stats command execution")

        # Resolve project directory with validation
        project_dir = resolve_project_dir(args.project_dir)
        logger.info(f"Project directory: {project_dir}")

        run_issue_stats(
            project_dir, filter_category=args.filter, show_details=args.details
        )

        logger.info("Issue statistics command completed successfully")
        return 0

    except ValueError as e:
        logger.error("%s", e)
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return 1
