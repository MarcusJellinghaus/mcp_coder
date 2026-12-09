"""Per-repo batch launch for VSCodeClaude.

Picks a repo's eligible issues (capacity, eligibility filter, existing-session
check, branch lookup) and starts each through ``prepare_and_launch_session``,
recording launch outcomes.
"""

import logging

from ...mcp_workspace_github import (
    BranchLookupCache,
    IssueBranchManager,
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.issue_helpers import get_issue_status, lookup_branch
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import (
    get_github_username,
    get_repo_full_name,
    load_repo_vscodeclaude_config,
)
from .issues import (
    _filter_eligible_vscodeclaude_issues,
    is_status_eligible_for_session,
    status_requires_linked_branch,
)
from .session_launch import prepare_and_launch_session
from .sessions import get_session_for_issue
from .types import (
    LaunchOutcome,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    record_outcome,
)

logger = logging.getLogger(__name__)

__all__ = ["process_eligible_issues"]


def process_eligible_issues(
    repo_name: str,
    repo_config: dict[str, str],
    vscodeclaude_config: VSCodeClaudeConfig,
    max_sessions: int,
    current_count: int,
    all_cached_issues: list[IssueData] | None = None,
    skip_github_install: bool = False,
    log_level: int | None = None,
    outcomes: list[LaunchOutcome] | None = None,
) -> list[VSCodeClaudeSession]:
    """Process eligible issues for a repository.

    Args:
        repo_name: Repository config name used to load per-repo VSCodeClaude config.
        repo_config: Repository config dict containing at minimum ``repo_url``.
        vscodeclaude_config: Global VSCodeClaude config (workspace_base, max_sessions, etc.).
        max_sessions: Maximum number of concurrent sessions allowed across all repos.
        current_count: Running count of active+restarted+newly-launched sessions across
            all repos in this command run. Tracked by the caller so capacity decisions
            are consistent across the per-repo loop.
        all_cached_issues: Pre-fetched list of all issues for the repo. When provided,
            ``get_all_cached_issues`` is not called, avoiding a duplicate-protection
            cache miss. Defaults to ``None``, in which case issues are fetched from
            cache as before (backward-compatible).
        skip_github_install: If True, skip installing packages from GitHub.
        log_level: Level of the "has no linked branch" log line; ``None``
            logs it at ERROR.
        outcomes: Optional caller-owned sink; gets one ``started`` outcome per
            launched session and one repo-level ``skipped`` outcome when
            capacity stops eligible issues from starting.

    Returns:
        List of sessions that were started during this call.

    The function:
    - Skips immediately if max sessions are reached.
    - Fetches issues from cache only when ``all_cached_issues`` is not supplied.
    - Filters eligible issues, skips those with existing sessions or missing branches.
    - Starts new sessions up to the remaining available slot count.
    """
    if current_count >= max_sessions:
        logger.debug(
            "Already at max sessions (%d/%d), skipping",
            current_count,
            max_sessions,
        )
        if outcomes is not None:
            record_outcome(
                outcomes,
                get_repo_full_name(repo_config),
                None,
                "skipped",
                f"at capacity ({current_count}/{max_sessions})",
            )
        return []

    # Get GitHub username
    github_username = get_github_username()

    # Get repo full name for session lookup
    repo_full_name = get_repo_full_name(repo_config)

    # Create managers using direct imports
    # Build repo_url from repo_full_name for proper instantiation
    repo_url = f"https://github.com/{repo_full_name}"
    logger.debug(
        "process_eligible_issues: processing repo %s (url: %s)",
        repo_full_name,
        repo_url,
    )
    issue_manager = IssueManager(repo_url=repo_url)

    # Get all cached issues and filter for vscodeclaude eligibility
    if all_cached_issues is None:
        logger.debug(
            "process_eligible_issues: no pre-fetched issues provided, fetching from cache"
        )
        all_cached_issues = get_all_cached_issues(
            RepoIdentifier.from_full_name(repo_full_name),
            issue_manager=issue_manager,
            force_refresh=False,
            cache_refresh_minutes=get_cache_refresh_minutes(),
        )
    eligible_issues = _filter_eligible_vscodeclaude_issues(
        all_cached_issues, github_username
    )

    # Filter to statuses that are eligible for sessions (config-driven)
    actionable_issues: list[IssueData] = [
        issue
        for issue in eligible_issues
        if is_status_eligible_for_session(get_issue_status(issue))
    ]

    # Filter out issues that already have sessions
    issues_to_start: list[IssueData] = []
    for issue in actionable_issues:
        existing = get_session_for_issue(
            repo_full_name,
            issue["number"],
            workspace_base=vscodeclaude_config["workspace_base"],
        )
        if existing is None:
            issues_to_start.append(issue)

    # Load repo-specific config
    repo_vscodeclaude_config = load_repo_vscodeclaude_config(repo_name)

    # Start new sessions up to max
    started_sessions: list[VSCodeClaudeSession] = []
    available_slots = max_sessions - current_count
    if len(issues_to_start) > available_slots:
        record_outcome(
            outcomes,
            repo_full_name,
            None,
            "skipped",
            f"at capacity: {len(issues_to_start) - available_slots} "
            "eligible issue(s) not started",
        )

    branch_cache = BranchLookupCache.load(IssueBranchManager(repo_url=repo_url))
    try:
        for issue in issues_to_start[:available_slots]:
            try:
                # Get issue status
                status = get_issue_status(issue)

                # Get linked branch
                branch_name = lookup_branch(branch_cache, issue)

                # Check if status requires linked branch
                if status_requires_linked_branch(status) and branch_name is None:
                    logger.log(
                        logging.ERROR if log_level is None else log_level,
                        "Issue #%d at %s has no linked branch - skipping",
                        issue["number"],
                        status,
                    )
                    continue

                # Prepare and launch session
                session = prepare_and_launch_session(
                    issue=issue,
                    repo_config=repo_config,
                    vscodeclaude_config=vscodeclaude_config,
                    repo_vscodeclaude_config=repo_vscodeclaude_config,
                    branch_name=branch_name,
                    issue_manager=issue_manager,
                    is_intervention=False,
                    skip_github_install=skip_github_install,
                )
                started_sessions.append(session)
                record_outcome(
                    outcomes, repo_full_name, issue["number"], "started", status
                )

            except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
                raise_if_rate_limited(e)
                logger.error(
                    "Failed to start session for issue #%d: %s",
                    issue["number"],
                    str(e),
                )
    finally:
        branch_cache.save()

    return started_sessions
