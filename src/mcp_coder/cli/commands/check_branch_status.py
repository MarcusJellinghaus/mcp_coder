"""CLI command for checking branch status and optionally running auto-fixes.

This module provides the check-branch-status command that collects comprehensive
branch status information and can automatically fix CI failures when requested.
"""

import argparse
import asyncio
import logging
from pathlib import Path
from typing import Any

from mcp_coder.mcp_workspace_git import (
    get_current_branch_name,
    has_remote_tracking_branch,
)

from ...checks.branch_status import (
    GITHUB_TOKEN_HINT,
    BranchStatusPollResult,
    BranchStatusReport,
    CIStatus,
    LinkedBranchStatus,
    collect_branch_status,
    linked_branch_blocks,
    poll_branch_status,
)
from ...checks.ci_policy import assess_ci
from ...mcp_workspace_github import get_github_token
from ...utils.log_utils import OUTPUT
from ...workflow_steps.ci import check_and_fix_ci
from ...workflow_steps.commit import (
    BRANCH_MOVED_NEXT_STEP,
    PushRejectedError,
    check_formatter_config,
)
from ...workflow_steps.constants import CI_MAX_FIX_ATTEMPTS
from ...workflow_utils.phase_log import log_phase
from ...workflows.utils import resolve_project_dir
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)
from ..utils import (
    parse_llm_method_from_args,
    resolve_claude_cwd,
    resolve_claude_settings_path,
    resolve_llm_method,
    resolve_mcp_config_path,
)

logger = logging.getLogger(__name__)


def _safe_print(text: str) -> None:
    """Print text, falling back to ASCII for terminals that can't encode it.

    Windows consoles may raise UnicodeEncodeError on emoji (e.g. the lock
    glyph). The ascii-replace fallback keeps the message visible instead of
    letting the error bubble up into a silent outer except.
    """
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", errors="replace").decode("ascii"))


_HEARTBEAT_INTERVAL = 60  # seconds between "still waiting" lines
_NO_PR_MSG = "No PR found for branch '%s' within timeout (%ds)."


def _pr_wait_outcome(
    result: BranchStatusPollResult, branch: str, pr_timeout: int
) -> int | None:
    """Map a PR poll result to an exit code, logging one line.

    Args:
        result: Result of the PR-only ``poll_branch_status`` call.
        branch: Current branch name, for the log line.
        pr_timeout: Seconds the PR wait was allowed, for the log line.

    Returns:
        ``None`` to continue with the report, ``1`` when no PR appeared by
        the timeout, ``2`` when the PR lookup failed or the branch is not on
        origin (no wait ran).
    """
    report = result.report
    if report.pr_found is True:
        logger.log(
            OUTPUT,
            "PR #%s found (%s). Proceeding with branch-status check.",
            report.pr_number,
            report.pr_url,
        )
        return None
    if report.pr_found is None:
        logger.log(OUTPUT, "Could not look up a PR for branch '%s'.", branch)
        return 2
    if result.wait_context is None:
        logger.log(OUTPUT, "Branch '%s' is not on origin. Push first.", branch)
        return 2
    logger.log(OUTPUT, _NO_PR_MSG, branch, pr_timeout)
    return 1


async def _ci_heartbeat(ci_timeout: int) -> None:
    """Log a "still waiting" line every ``_HEARTBEAT_INTERVAL`` seconds.

    Stops before ``ci_timeout``; the caller cancels it once the poll returns.
    """
    for elapsed in range(_HEARTBEAT_INTERVAL, ci_timeout, _HEARTBEAT_INTERVAL):
        await asyncio.sleep(_HEARTBEAT_INTERVAL)
        logger.log(OUTPUT, "Still waiting for CI... (%ds elapsed)", elapsed)


async def _poll_ci(
    project_dir: Path, ci_timeout: int, llm_mode: bool
) -> BranchStatusPollResult:
    """Wait for CI via ``poll_branch_status`` and return its result.

    In human mode a start line is logged and a heartbeat ticker runs beside
    the poll; the ticker is cancelled when the poll returns or raises. LLM
    mode logs nothing.

    Args:
        project_dir: Project directory.
        ci_timeout: Seconds to wait for CI completion.
        llm_mode: True to suppress progress output.

    Returns:
        The poll result (final report and wait context).
    """
    with log_phase("ci_wait"):
        if llm_mode:
            return await poll_branch_status(
                project_dir, ci_timeout=ci_timeout, pr_timeout=0
            )
        logger.log(OUTPUT, "Waiting for CI completion (timeout: %ds)...", ci_timeout)
        ticker = asyncio.create_task(_ci_heartbeat(ci_timeout))
        try:
            return await poll_branch_status(
                project_dir, ci_timeout=ci_timeout, pr_timeout=0
            )
        finally:
            ticker.cancel()


def _exit_code(report: BranchStatusReport, fail_on_reviews: bool) -> int:
    """Map a report to a process exit code. Evaluated 2 -> 1 -> 0.

    Precedence: undeterminable (2) wins over blocking (1) wins over clean (0).

    Three causes feed the ladder: the CI verdict, the issue's linked-branch
    state, and PR-review feedback. Only the review terms are gated on
    fail_on_reviews; the linked-branch terms participate whenever the check ran,
    mirroring upstream, which suppresses "Ready to merge" on a blocking linked
    branch regardless of the flag.

    Args:
        report: Collected branch status report.
        fail_on_reviews: When True, PR-review feedback participates in the gate;
            when False, it is informational only.

    Returns:
        2 if CI truth, the linked-branch lookup, or the (gated) review state is
        undeterminable; 1 if determined and blocking; 0 if proven clean.
    """
    verdict = assess_ci(report.ci_status, require_proven=False)
    if verdict == "undeterminable":
        return 2
    if report.linked_branch_status is LinkedBranchStatus.UNKNOWN:
        return 2
    if fail_on_reviews and report.pr_feedback_undeterminable:
        return 2
    if verdict == "failed":
        return 1
    if linked_branch_blocks(report.linked_branch_status):
        return 1
    if fail_on_reviews and report.pr_feedback_blocks_merge:
        return 1
    return 0


def execute_check_branch_status(args: argparse.Namespace) -> int:  # noqa: C901  # complexity baseline, #1893
    """Execute branch status check command.

    Args:
        args: Parsed command line arguments with:
            - project_dir: Optional project directory path
            - ci_timeout: Seconds to wait for CI (0 = no wait)
            - fix: Maximum number of CI fix attempts (0 = no fix)
            - llm_truncate: Whether to use LLM-friendly output format
            - llm_method: LLM method for fixes (if --fix enabled)
            - mcp_config: Optional MCP configuration path
            - fail_on_reviews: Gate the exit code on PR-review feedback

    Returns:
        Exit code (0 for success, 1 for failure, 2 for technical error or
        undeterminable reviews)
    """
    try:
        logger.info("Starting branch status check")

        # Read via getattr (as with wait_for_pr / ci_timeout below) so a
        # hand-built args namespace without the flag defaults to off.
        fail_on_reviews = getattr(args, "fail_on_reviews", False)

        # Resolve project directory with validation
        project_dir = resolve_project_dir(args.project_dir)

        # Hoisted out of the --fix block below so the resolver's context report
        # happens once per run, not only on runs that call an LLM.
        project_dir = resolve_claude_cwd(project_dir)

        current_branch = get_current_branch_name(project_dir)
        if not current_branch:
            logger.error("Could not determine current branch")
            return 2

        report: BranchStatusReport | None = None
        ci_poll: BranchStatusPollResult | None = None

        if getattr(args, "wait_for_pr", False):
            # Proactive guard: --wait-for-pr cannot look up PRs without a
            # token. Fail cleanly with the actionable hint instead of a
            # silent poll failure.
            if get_github_token() is None:
                _safe_print(f"CI Status: \U0001f512 UNAVAILABLE — {GITHUB_TOKEN_HINT}")
                return 2

            # Guard: check remote tracking branch
            if not has_remote_tracking_branch(project_dir):
                logger.log(
                    OUTPUT,
                    "Branch '%s' has no remote tracking branch. Push first.",
                    current_branch,
                )
                return 2

            logger.log(
                OUTPUT,
                "Waiting for PR creation on branch '%s' (timeout: %ds)...",
                current_branch,
                args.pr_timeout,
            )

            if args.pr_timeout == 0:
                # A zero timeout cannot find a PR; the poller is not called.
                logger.log(OUTPUT, _NO_PR_MSG, current_branch, args.pr_timeout)
                return 1

            pr_poll = asyncio.run(
                poll_branch_status(
                    project_dir, pr_timeout=args.pr_timeout, ci_timeout=0
                )
            )
            code = _pr_wait_outcome(pr_poll, current_branch, args.pr_timeout)
            if code is not None:
                return code
            # Without a wait context the poller skipped the wait and prepended
            # a "Push branch…" recommendation; a PR was found, so that report
            # is not reused and the plain collection below runs instead.
            if pr_poll.wait_context is not None:
                report = pr_poll.report

        # Wait for CI completion if a timeout is given. Skip the wait when no
        # GitHub token is present: the missing-token case degrades to the
        # partial report below.
        if args.ci_timeout > 0 and get_github_token() is not None:
            ci_poll = asyncio.run(
                _poll_ci(project_dir, args.ci_timeout, args.llm_truncate)
            )
            report = ci_poll.report
        elif report is None:
            logger.debug("Collecting branch status information")
            report = collect_branch_status(project_dir)

        # Display status report. Pass fail_on_reviews unconditionally: feedback
        # renders by default; the flag only adds the Review Gate header (and,
        # below, the exit-code gate). The wait context is passed only when a
        # CI wait ran, so the no-wait path renders without a Wait: line.
        fmt_kwargs: dict[str, Any] = {"fail_on_reviews": fail_on_reviews}
        if ci_poll is not None and ci_poll.wait_context is not None:
            fmt_kwargs["wait_context"] = ci_poll.wait_context
        output = (
            report.format_for_llm(**fmt_kwargs)
            if args.llm_truncate
            else report.format_for_human(**fmt_kwargs)
        )
        _safe_print(output)

        # CI pending hint
        if getattr(args, "ci_timeout", 0) == 0 and report.ci_status == CIStatus.PENDING:
            logger.log(OUTPUT, "CI pending. Use --ci-timeout to wait for completion.")

        # Undeterminable CI truth (missing token, or collection failure); nothing
        # to fix. Hoisted above the --fix block so exit code 2 is consistent on
        # the read-only, --ci-timeout and --fix paths alike, and so no pointless
        # fix attempt runs (the partial report is already printed above).
        if assess_ci(report.ci_status, require_proven=False) == "undeterminable":
            return _exit_code(report, fail_on_reviews)

        # Run auto-fixes if requested
        if args.fix > 0:
            logger.info("Auto-fix mode enabled")

            # Parse LLM method for fixes
            llm_method, _ = resolve_llm_method(args.llm_method)
            provider = parse_llm_method_from_args(llm_method)

            # Resolve paths for fix operations
            mcp_config = resolve_mcp_config_path(
                args.mcp_config, project_dir=args.project_dir
            )
            settings_file = resolve_claude_settings_path(
                args.settings, project_dir=args.project_dir
            )

            # Attempt fixes
            fix_success = _run_auto_fixes(
                project_dir,
                report,
                provider,
                mcp_config,
                settings_file=settings_file,
                fix_attempts=args.fix,
            )

            if not fix_success:
                logger.error("Auto-fix operations failed")
                return 1

            logger.info("Auto-fix operations completed successfully")
            # If fixes succeeded, return success regardless of initial CI status.
            # Known limitation (intentional): neither --fail-on-reviews nor the
            # linked-branch check is evaluated on this path — the --fix success
            # path returns before the exit-code gate (_exit_code).
            return 0

        # No fixes attempted — the pure exit-code contract decides (2 -> 1 -> 0).
        return _exit_code(report, fail_on_reviews)

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow to specific GitHub/CI exceptions
        logger.error(
            "Unexpected error in check_branch_status command: %s", e, exc_info=True
        )
        return 2  # Technical error


def _run_auto_fixes(
    project_dir: Path,
    report: BranchStatusReport,
    provider: str,
    mcp_config: str | None,
    settings_file: str | None = None,
    fix_attempts: int = CI_MAX_FIX_ATTEMPTS,
) -> bool:
    """Attempt automatic fixes based on status report.

    Args:
        project_dir: Project directory path
        report: Branch status report
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional MCP configuration path
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        fix_attempts: Maximum number of CI fix attempts in total
            (passed to check_and_fix_ci as max_fix_attempts).

    Returns:
        True if no fix was needed or check_and_fix_ci succeeded, False otherwise.
    """
    logger.debug("Analyzing status report for auto-fixable issues")

    # Only auto-fix CI failures - other issues are informational only
    if report.ci_status != CIStatus.FAILED:
        logger.info(
            "No auto-fixable issues found - all fixes require manual intervention"
        )
        return True  # Success when no fixes needed

    formatter_err = check_formatter_config(project_dir, warn_legacy_key=True)
    if formatter_err:
        logger.error(formatter_err)
        return False

    logger.info("CI failures detected - attempting automatic fixes")

    try:
        # Get current branch from project directory
        current_branch = get_current_branch_name(project_dir)
        if not current_branch:
            logger.error("Could not determine current branch name")
            return False

        return check_and_fix_ci(
            project_dir,
            current_branch,
            provider,
            mcp_config,
            settings_file,
            max_fix_attempts=fix_attempts,
        )

    except PushRejectedError as exc:
        logger.error("CI fix stopped: %s. %s", exc, BRANCH_MOVED_NEXT_STEP)
        return False

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow to specific GitHub/CI exceptions
        logger.error(f"Exception during CI fix: {e}")
        return False


def _validate_ci_timeout(value: str) -> int:
    """Validate ci-timeout argument is non-negative integer.

    Returns:
        Validated non-negative integer value.

    Raises:
        ArgumentTypeError: If value is not a non-negative integer.
    """
    try:
        ivalue = int(value)
        if ivalue < 0:
            raise argparse.ArgumentTypeError("--ci-timeout must be non-negative")
        return ivalue
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--ci-timeout must be an integer") from exc


def _validate_fix(value: str) -> int:
    """Validate fix argument is non-negative integer.

    Returns:
        Validated non-negative integer value.

    Raises:
        ArgumentTypeError: If value is not a non-negative integer.
    """
    try:
        ivalue = int(value)
        if ivalue < 0:
            raise argparse.ArgumentTypeError("--fix must be non-negative")
        return ivalue
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--fix must be an integer") from exc


def _validate_pr_timeout(value: str) -> int:
    """Validate pr-timeout argument is non-negative integer.

    Returns:
        Validated non-negative integer value.

    Raises:
        ArgumentTypeError: If value is not a non-negative integer.
    """
    try:
        ivalue = int(value)
        if ivalue < 0:
            raise argparse.ArgumentTypeError("--pr-timeout must be non-negative")
        return ivalue
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--pr-timeout must be an integer") from exc


def configure_check_branch_status(parser: argparse.ArgumentParser) -> None:
    """Add the check branch-status command's arguments."""
    add_project_dir_arg(parser)
    parser.add_argument(
        "--ci-timeout",
        type=_validate_ci_timeout,
        default=0,
        metavar="SECONDS",
        help="Wait up to N seconds for CI completion (default: 0 = no wait)",
    )
    parser.add_argument(
        "--fix",
        nargs="?",
        type=_validate_fix,
        const=CI_MAX_FIX_ATTEMPTS,
        default=0,
        metavar="N",
        help=(
            "Fix CI failures: up to N fix attempts "
            f"(no N: {CI_MAX_FIX_ATTEMPTS}; 0 = no fix)"
        ),
    )
    parser.add_argument(
        "--llm-truncate",
        action="store_true",
        help="Truncate output for LLM consumption",
    )
    add_llm_method_arg(parser)
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    parser.add_argument(
        "--wait-for-pr",
        action="store_true",
        help="Wait for PR creation, then proceed with normal branch-status check",
    )
    parser.add_argument(
        "--pr-timeout",
        type=_validate_pr_timeout,
        default=600,
        metavar="SECONDS",
        help="Max seconds to wait for PR to appear (default: 600) (only used with --wait-for-pr)",
    )
    parser.add_argument(
        "--fail-on-reviews",
        action="store_true",
        help="Exit non-zero unless PR reviews are proven clean; also renders the "
        "Review Gate header (default: off = informational)",
    )
