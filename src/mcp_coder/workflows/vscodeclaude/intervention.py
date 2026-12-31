"""VSCodeClaude intervention mode: launch one session with automation disabled."""

import logging

from ...mcp_workspace_github import IssueBranchManager, IssueManager
from ...utils.log_utils import OUTPUT
from ...utils.repo_config import load_repo_config
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import load_repo_vscodeclaude_config, repo_full_name_from_url
from .cycle import rate_limit_or_raise
from .session_launch import prepare_and_launch_session
from .types import VSCodeClaudeConfig

logger = logging.getLogger(__name__)


def run_intervention(
    repo_name: str,
    issue_number: int,
    vscodeclaude_config: VSCodeClaudeConfig,
    *,
    skip_github_install: bool,
) -> int:
    """Launch an intervention session for one issue.

    A GitHub rate limit is raised as the converted ``GitHubRateLimitError``.

    Args:
        repo_name: Repository config name.
        issue_number: Issue to open the session for.
        vscodeclaude_config: VSCodeClaude config.
        skip_github_install: Skip the GitHub install in the session.

    Returns:
        Exit code (0 success, 1 error)
    """
    try:
        return _launch_intervention(
            repo_name, issue_number, vscodeclaude_config, skip_github_install
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        rate_limit = rate_limit_or_raise(exc)
        if rate_limit is exc:
            # "raise exc from exc" would replace the original GitHub cause.
            raise
        raise rate_limit from exc


def _launch_intervention(
    repo_name: str,
    issue_number: int,
    vscodeclaude_config: VSCodeClaudeConfig,
    skip_github_install: bool,
) -> int:
    """Handle intervention mode for vscodeclaude.

    Args:
        repo_name: Repository config name
        issue_number: Issue number
        vscodeclaude_config: VSCodeClaude config
        skip_github_install: Skip the GitHub install in the session

    Returns:
        Exit code (0 success, 1 error)
    """
    # Load repo config
    repo_config = load_repo_config(repo_name)
    repo_url_val = repo_config.get("repo_url")
    validated_config: dict[str, str] = {
        "repo_url": repo_url_val if isinstance(repo_url_val, str) else "",
    }

    # Create issue manager to get issue data
    repo_url = validated_config["repo_url"]
    issue_manager = IssueManager(repo_url=repo_url)
    branch_manager = IssueBranchManager(repo_url=repo_url)

    # Get issue
    try:
        issue = issue_manager.find_issue(issue_number)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise_if_rate_limited(exc)
        logger.error("Could not read issue #%s from GitHub: %s", issue_number, exc)
        return 1
    if issue is None:
        logger.error("Issue #%s not found", issue_number)
        return 1

    # Get linked branch
    repo_full_name = repo_full_name_from_url(repo_url)
    if not repo_full_name:
        logger.error("Could not parse repo URL: %s", repo_url)
        return 1
    repo_owner, repo_name_str = repo_full_name.split("/", 1)
    branch_name = branch_manager.get_branch_with_pr_fallback(
        issue_number, repo_owner, repo_name_str
    )
    if branch_name is None:
        logger.warning(
            "Issue #%d: no single branch could be resolved — using default branch",
            issue_number,
        )

    # Load repo vscodeclaude config
    repo_vscodeclaude_config = load_repo_vscodeclaude_config(repo_name)

    # Print warning
    logger.log(OUTPUT, "!" * 60)
    logger.log(OUTPUT, "INTERVENTION MODE - Automation disabled")
    logger.log(OUTPUT, "!" * 60)
    logger.log(OUTPUT, "Issue: #%s", issue_number)
    logger.log(OUTPUT, "Branch: %s", branch_name or "main")
    logger.log(OUTPUT, "!" * 60)

    # Prepare and launch session
    session = prepare_and_launch_session(
        issue=issue,
        repo_config=validated_config,
        vscodeclaude_config=vscodeclaude_config,
        repo_vscodeclaude_config=repo_vscodeclaude_config,
        branch_name=branch_name,
        issue_manager=issue_manager,
        is_intervention=True,
        skip_github_install=skip_github_install,
    )

    logger.log(OUTPUT, "Started intervention session: #%s", session["issue_number"])
    return 0
