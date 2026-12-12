"""Issue-cache builder for vscodeclaude: cached issues per configured repo.

Rate limits are re-raised; any other failure of a repo is logged and the repo
is reported in ``failed_repos``.
"""

import logging
from collections import defaultdict
from collections.abc import Collection, Mapping
from typing import Any

from ...mcp_workspace_github import (
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...utils.repo_config import load_repo_config
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import repo_full_name_from_url
from .types import VSCodeClaudeSession

logger = logging.getLogger(__name__)


def build_cached_issues_by_repo(
    repo_names: list[str],
    sessions: list[VSCodeClaudeSession] | None = None,
    force_refresh: bool = False,
    extra_issues: Mapping[str, Collection[int]] | None = None,
) -> tuple[dict[str, dict[int, IssueData]], set[str]]:
    """Build cached issues dict for all configured repos.

    Args:
        repo_names: List of repository config names
        sessions: Optional list of sessions. If provided, session issue numbers
                  will be included as additional_issues to ensure closed issues
                  from existing sessions are fetched.
        force_refresh: Bypass the cache age check and fetch every repo's
                       issues from GitHub.
        extra_issues: More issue numbers per repo full name to pass as
                      ``additional_issues`` (e.g. closed issues a caller
                      still shows).

    Returns:
        Tuple of (cached_issues_by_repo, failed_repos)
    """
    cached_issues_by_repo: dict[str, dict[int, IssueData]] = {}
    failed_repos: set[str] = set()

    # Build session issue numbers by repo if sessions provided
    sessions_by_repo: dict[str, list[int]] = defaultdict(list)
    if sessions:
        for session in sessions:
            sessions_by_repo[session["repo"]].append(session["issue_number"])
        logger.debug(
            "Building cache with %d session issue numbers across %d repos",
            sum(len(issues) for issues in sessions_by_repo.values()),
            len(sessions_by_repo),
        )
    for extra_repo, numbers in (extra_issues or {}).items():
        sessions_by_repo[extra_repo].extend(numbers)

    for repo_name in repo_names:
        repo_full_name = ""
        try:
            repo_config: dict[str, Any] = load_repo_config(repo_name)
            repo_url_val = repo_config.get("repo_url", "")
            repo_url = repo_url_val if isinstance(repo_url_val, str) else ""
            if not repo_url:
                continue

            repo_full_name = repo_full_name_from_url(repo_url)
            if not repo_full_name:
                continue

            # Session and extra issue numbers for this repo, de-duplicated
            additional_issues: list[int] | None = None
            if repo_full_name in sessions_by_repo:
                additional_issues = list(
                    dict.fromkeys(sessions_by_repo[repo_full_name])
                )
                logger.debug(
                    "Fetching cache for %s with %d additional session issues",
                    repo_full_name,
                    len(additional_issues),
                )

            # Create issue manager and fetch cached issues
            issue_manager_instance: IssueManager = IssueManager(repo_url=repo_url)
            all_issues = get_all_cached_issues(
                RepoIdentifier.from_full_name(repo_full_name),
                issue_manager=issue_manager_instance,
                force_refresh=force_refresh,
                cache_refresh_minutes=get_cache_refresh_minutes(),
                additional_issues=additional_issues,  # ← Include closed session issues
            )

            # Build issues_by_number dict
            issues_by_number: dict[int, IssueData] = {
                issue["number"]: issue for issue in all_issues
            }
            cached_issues_by_repo[repo_full_name] = issues_by_number

        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow per sub-workflow error types
            raise_if_rate_limited(e)
            logger.warning(f"Failed to build cache for {repo_name}: {e}")
            if repo_full_name:
                failed_repos.add(repo_full_name)

    return cached_issues_by_repo, failed_repos
