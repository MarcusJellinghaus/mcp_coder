"""CLI command handlers for coordinator package.

The coordinator command monitors GitHub issues and dispatches workflows based on
labels. Use --dry-run to trigger Jenkins integration tests instead.
"""

import argparse
import logging
from datetime import UTC, datetime

from ....jenkins_operations.client import JenkinsClient
from ....jenkins_operations.client_base import JenkinsError
from ....jenkins_operations.credentials import get_jenkins_credentials
from ....mcp_workspace_github import GitHubRateLimitError, get_rate_limit_status
from ....utils.log_utils import OUTPUT
from ....utils.user_config import (
    get_config_file_path,
    get_dispatch_delay_seconds,
    load_config,
)
from ....utils.user_config_template import create_default_config
from ....workflow_utils.rate_limit import as_rate_limit, log_rate_limit_stop
from ....workflows.coordinator.cycle import DispatchCycleResult, run_dispatch_cycle
from ....workflows.coordinator.dispatch_lock import DispatchLockError
from ....workflows.coordinator.dry_run import start_test_job
from ....workflows.coordinator.run_budget import (
    budget_state_path,
    load_budget_state,
    save_run_budget,
    skip_until,
)
from ...utils import log_command_startup

__all__ = [
    "execute_coordinator",
    "execute_coordinator_test",
    "execute_coordinator_run",
    "format_job_output",
]


logger = logging.getLogger(__name__)


def format_job_output(job_path: str, queue_id: int, url: str | None) -> str:
    """Format job trigger output message.

    Args:
        job_path: Jenkins job path
        queue_id: Queue ID from Jenkins
        url: Job URL if available (may be None if not started yet)

    Returns:
        Formatted output string
    """
    output = f"Job triggered: {job_path} - test - queue: {queue_id}"

    if url:
        output += f"\n{url}"
    else:
        # Construct fallback message when job URL not available yet
        output += "\n(Job URL will be available once build starts)"

    return output


def execute_coordinator(args: argparse.Namespace) -> int:
    """Route `mcp-coder coordinator`: dry-run (Jenkins test) or dispatch run.

    Returns:
        Exit code from the executed coordinator action.
    """
    if args.dry_run:
        # Validate dry-run args
        if not args.repo:
            logger.error("--dry-run requires --repo NAME")
            logger.log(
                OUTPUT,
                "Try 'mcp-coder coordinator --help' for more information.",
            )
            return 1
        if not args.branch_name:
            logger.error("--dry-run requires --branch-name BRANCH")
            logger.log(
                OUTPUT,
                "Try 'mcp-coder coordinator --help' for more information.",
            )
            return 1
        # Map args to what execute_coordinator_test expects
        args.repo_name = args.repo
        args.log_level = args.coordinator_log_level
        return execute_coordinator_test(args)
    else:
        # Validate run args
        if not args.all and not args.repo:
            logger.error("Either --all or --repo must be specified")
            logger.log(
                OUTPUT,
                "Try 'mcp-coder coordinator --help' for more information.",
            )
            return 1
        return execute_coordinator_run(args)


def execute_coordinator_test(args: argparse.Namespace) -> int:
    """Execute coordinator test command.

    Args:
        args: Parsed command line arguments with:
            - repo_name: Repository name to test
            - branch_name: Git branch to test

    Returns:
        int: Exit code (0 for success, 1 for error)
    """
    try:
        # Auto-create config on first run
        created = create_default_config()
        if created:
            config_path = get_config_file_path()
            logger.info(
                "Created default config file. Please update with your credentials.",
            )
            logger.log(OUTPUT, "Created default config file at %s", config_path)
            logger.log(
                OUTPUT, "Please update it with your Jenkins and repository information."
            )
            return 1  # Exit to let user configure

        job = start_test_job(args.repo_name, args.branch_name, args.log_level)

        # Format and print output
        output = format_job_output(job.job_path, job.queue_id, job.url)
        logger.log(OUTPUT, "%s", output)

        return 0

    except ValueError as e:
        logger.error("%s", e)
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
        # Let all other exceptions bubble up; main.py's top-level boundary logs
        # the traceback.
        logger.error(f"Unexpected error: {e}")
        raise


def _skipped_by_budget(now: datetime) -> bool:
    """Log the skip line and return True when the saved budget says the run is not due.

    Returns:
        True if this run is skipped.
    """
    skip = skip_until(load_budget_state(budget_state_path(), now), now)
    if skip is None:
        return False
    reason, until = skip
    logger.log(
        OUTPUT,
        "%s, coordinator run skipped; next run not before %s",
        reason,
        f"{until:%Y-%m-%d %H:%M:%S %Z}",
    )
    return True


def _save_budget(started_at: datetime, rate_limit: GitHubRateLimitError | None) -> None:
    """Save the run's budget state; a failure is only logged."""
    try:
        save_run_budget(
            budget_state_path(),
            started_at=started_at,
            seen=get_rate_limit_status(),
            rate_limit=rate_limit,
            now=datetime.now(UTC),
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught  # a failed save must not replace the run's error or exit code
        logger.info("Coordinator budget state not saved: %s", exc)


def _dispatch_and_save(
    args: argparse.Namespace,
    repo_names: list[str],
    jenkins_client: JenkinsClient,
    *,
    delay: int,
    started_at: datetime,
) -> DispatchCycleResult:
    """Run the dispatch cycle; an ``--all`` run then saves its budget state.

    The save also runs when the cycle raises, with the rate limit it hit;
    the exception then propagates unchanged.

    Returns:
        The cycle's result.
    """
    rate_limit: GitHubRateLimitError | None = None
    try:
        return run_dispatch_cycle(
            repo_names,
            jenkins_client,
            force_refresh=args.force_refresh,
            log_level=args.log_level,
            delay=delay,
            check_repo_alerts=True,
        )
    except Exception as exc:
        rate_limit = as_rate_limit(exc)
        raise
    finally:
        if args.all:
            _save_budget(started_at, rate_limit)


def execute_coordinator_run(args: argparse.Namespace) -> int:
    """Execute coordinator run command.

    Args:
        args: Parsed command line arguments with:
            - all: Process all repositories (bool)
            - repo: Single repository name (str, optional)
            - log_level: Logging level (str)

    Returns:
        int: Exit code (0 for success, a cycle skipped because another
        driver holds the dispatch lock, or an ``--all`` run skipped by the
        saved GitHub budget; 1 for error)

    """
    try:
        started_at = datetime.now(UTC)
        log_command_startup("coordinator run")

        # Step 1: Auto-create config on first run
        created = create_default_config()
        if created:
            config_path = get_config_file_path()
            logger.info(
                "Created default config file. Please update with your credentials.",
            )
            logger.log(OUTPUT, "Created default config file at %s", config_path)
            logger.log(
                OUTPUT, "Please update it with your Jenkins and repository information."
            )
            return 1  # Exit to let user configure

        # Wrong TOML type -> ValueError -> ERROR line, exit 1
        delay = get_dispatch_delay_seconds()

        # Step 2: Determine repository list
        if args.repo:
            # Single repository mode
            repo_names = [args.repo]
        elif args.all:
            # All repositories mode - extract from config
            config_data = load_config()

            repos_section = config_data.get("coordinator", {}).get("repos", {})
            repo_names = list(repos_section.keys())

            if not repo_names:
                logger.error("No repositories configured in config file")
                return 1
        else:
            # Should not reach here due to argparse mutually exclusive group
            logger.error("Either --all or --repo must be specified")
            return 1

        if args.all and not args.force_refresh and _skipped_by_budget(started_at):
            return 0

        # Step 3: Get Jenkins credentials (shared across all repos)
        server_url, username, api_token = get_jenkins_credentials()
        jenkins_client = JenkinsClient(server_url, username, api_token)

        result = _dispatch_and_save(
            args, repo_names, jenkins_client, delay=delay, started_at=started_at
        )
        if result.lock_skipped:
            # The cycle already printed the skip line; nothing was dispatched.
            return 0
        if result.failed:
            return 1

        logger.log(
            OUTPUT,
            "Finished dispatching eligible issues: %d workflow(s) started",
            result.started,
        )

        # Step 6: Success - all repos processed
        return 0

    except GitHubRateLimitError as e:
        log_rate_limit_stop(e)
        return 0

    except JenkinsError as e:
        # Job lookup or capacity check failed: the message is the diagnosis.
        logger.error("%s", e)
        return 1

    except DispatchLockError as e:
        # The lock file could not be opened: the message names its path.
        logger.error("%s", e)
        return 1

    except ValueError as e:
        if (rl := as_rate_limit(e)) is not None:
            log_rate_limit_stop(rl)
            return 0
        logger.error("%s", e)
        return 1

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
        if (rl := as_rate_limit(e)) is not None:
            log_rate_limit_stop(rl)
            return 0
        # Let all other exceptions bubble up with full traceback
        logger.error(f"Unexpected error: {e}", exc_info=True)
        raise


def configure_coordinator(parser: argparse.ArgumentParser) -> None:
    """Add the coordinator command's arguments (direct command, no subcommands)."""
    # --dry-run mode (replaces old "coordinator test")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Trigger Jenkins test instead of dispatching workflows",
    )

    # Run mode args (--all or --repo, mutually exclusive)
    run_group = parser.add_mutually_exclusive_group()
    run_group.add_argument(
        "--all", action="store_true", help="Process all repositories from config"
    )
    run_group.add_argument(
        "--repo",
        type=str,
        metavar="NAME",
        help="Process single repository (e.g., mcp_coder)",
    )

    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Force full cache refresh, bypass all caching",
    )

    # Dry-run specific args (for Jenkins test trigger)
    parser.add_argument(
        "--branch-name",
        type=str,
        help="Git branch to test (required with --dry-run)",
    )
    parser.add_argument(
        "--log-level-coordinator",
        type=str.upper,
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="DEBUG",
        help="Log level for mcp-coder commands in test script (default: DEBUG)",
        metavar="LEVEL",
        dest="coordinator_log_level",
    )
