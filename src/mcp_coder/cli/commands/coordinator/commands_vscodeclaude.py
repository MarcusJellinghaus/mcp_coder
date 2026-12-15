"""CLI command handlers for the coordinator VSCodeClaude command family.

These commands launch and monitor VSCodeClaude sessions for eligible GitHub
issues, mirroring the Jenkins-path handlers in ``commands.py``.
"""

import argparse
import logging

from ....utils.log_utils import OUTPUT
from ....utils.user_config import (
    get_config_file_path,
    load_config,
)
from ....utils.user_config_template import create_default_config
from ....workflow_utils.rate_limit import log_rate_limit_stop
from ....workflows.vscodeclaude import (
    load_sessions,
    load_vscodeclaude_config,
    render_explain,
)
from ....workflows.vscodeclaude.cycle import (
    collect_status,
    rate_limit_or_raise,
    run_launch_cycle,
)
from ....workflows.vscodeclaude.intervention import run_intervention
from ....workflows.vscodeclaude.status import display_status_table
from ...utils import log_command_startup

__all__ = [
    "execute_coordinator_vscodeclaude",
    "execute_coordinator_vscodeclaude_status",
]


logger = logging.getLogger(__name__)


def execute_coordinator_vscodeclaude(args: argparse.Namespace) -> int:
    """Execute coordinator vscodeclaude command.

    Args:
        args: Parsed arguments with:
            - repo: Optional repository filter
            - max_sessions: Optional max sessions override
            - cleanup: Whether to delete stale folders
            - intervene: Intervention mode flag
            - issue: Issue number for intervention

    Returns:
        Exit code (0 success, 1 error)
    """
    try:
        log_command_startup("coordinator vscodeclaude")

        # Auto-create config if needed
        created = create_default_config()
        if created:
            config_path = get_config_file_path()
            logger.log(OUTPUT, "Created default config at %s", config_path)
            logger.log(OUTPUT, "Please configure [vscodeclaude] section.")
            return 1

        # Load vscodeclaude config
        vscodeclaude_config = load_vscodeclaude_config()

        # Handle intervention mode
        if args.intervene:
            if not args.issue:
                logger.error("--intervene requires --issue NUMBER")
                return 1
            # Get the repo (required for intervention)
            if not args.repo:
                logger.error("--intervene requires --repo NAME")
                return 1
            try:
                return run_intervention(
                    args.repo,
                    args.issue,
                    vscodeclaude_config,
                    skip_github_install=getattr(args, "no_install_from_github", False),
                )
            except Exception as exc:  # pylint: disable=broad-exception-caught
                log_rate_limit_stop(rate_limit_or_raise(exc))
                return 0

        # Determine max sessions
        max_sessions = args.max_sessions or vscodeclaude_config["max_sessions"]

        # Get repo list for cache building
        config_data = load_config()
        repos_section = config_data.get("coordinator", {}).get("repos", {})
        repo_names = list(repos_section.keys())

        try:
            result = run_launch_cycle(
                repo_names,
                vscodeclaude_config,
                max_sessions=max_sessions,
                cleanup=args.cleanup,
                repo_filter=args.repo,
                skip_github_install=getattr(args, "no_install_from_github", False),
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_rate_limit_stop(rate_limit_or_raise(exc))
            return 0
        return 1 if result.no_repos_configured else 0

    except ValueError as e:
        logger.error("%s", e)
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
        # Let all other exceptions bubble up with full traceback
        logger.error(f"Unexpected error: {e}", exc_info=True)
        raise


def execute_coordinator_vscodeclaude_status(args: argparse.Namespace) -> int:
    """Execute coordinator vscodeclaude status command.

    Args:
        args: Parsed arguments with:
            - repo: Optional repository filter

    Returns:
        Exit code (0 success)
    """
    # Load sessions first (needed for cache building)
    store = load_sessions()
    sessions = store["sessions"]

    # Get repo list for cache building
    config_data = load_config()
    repos_section = config_data.get("coordinator", {}).get("repos", {})
    repo_names = list(repos_section.keys())

    # Load vscodeclaude config for workspace_base
    vscodeclaude_config = load_vscodeclaude_config()

    # The whole GitHub part runs in one try: on a rate limit, print only the
    # rate-limit line (no table, no explain text) and exit 0.
    explain = getattr(args, "explain", False)
    try:
        data = collect_status(
            repo_names,
            sessions,
            repo_filter=args.repo,
            with_launch_preview=not explain,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log_rate_limit_stop(rate_limit_or_raise(exc))
        return 0

    # --explain: on-demand transparency. Render the already-built assessments
    # via the shared SessionAssessment.to_explain() serializer and return. This
    # stays WRITE-FREE (no apply_assessments, no audit).
    if explain:
        logger.log(OUTPUT, "%s", render_explain(data.assessments))
        return 0

    # Use display_status_table from status.py
    display_status_table(
        sessions=sessions,
        eligible_issues=data.eligible_issues,
        workspace_base=vscodeclaude_config["workspace_base"],
        assessments=data.assessments,
        repo_filter=args.repo,
        cached_issues_by_repo=data.cached_issues_by_repo,
        issues_without_branch=data.issues_without_branch,
        untrusted_keys=data.untrusted_keys,
    )

    return 0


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
