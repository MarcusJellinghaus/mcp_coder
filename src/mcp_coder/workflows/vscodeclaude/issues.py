"""Issue filtering for vscodeclaude feature."""

import logging
import re

from ...config.label_config import LabelCatalogue, load_label_catalogue
from ...mcp_workspace_github import (
    BodyTrust,
    BranchLookupCache,
    IssueBranchManager,
    IssueData,
    IssueManager,
    RepoIdentifier,
)
from ...utils.user_config import load_config
from ...workflow_utils.issue_helpers import (
    get_issue_status,
    ignore_reason,
    lookup_branch,
)
from ...workflow_utils.issue_trust import evaluate_body_trust
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import get_github_username
from .types import VSCodeClaudeSession

logger = logging.getLogger(__name__)


def _get_status_priority(label: str) -> int:
    """Extract numeric priority from status label.

    Args:
        label: Label name like "status-07:code-review"

    Returns:
        Numeric priority (e.g., 7) or 0 if not a status label
    """
    match = re.search(r"status-(\d+):", label)
    return int(match.group(1)) if match else 0


def is_status_eligible_for_session(status: str) -> bool:
    """Check if status should have a VSCodeClaude session.

    Config-driven: returns True for any status that has a ``vscodeclaude``
    block with a non-empty ``commands`` list in labels.json.  This covers
    both happy-path human_action statuses (e.g. created, plan-review,
    code-review) and failure statuses (e.g. implementing-failed,
    ci-fix-needed).

    Returns False for bot_pickup / bot_busy statuses (no vscodeclaude
    config), statuses without commands (e.g. pr-created), and unknown
    status strings.

    Args:
        status: Status label like "status-07:code-review"

    Returns:
        True if status should have a VSCodeClaude session
    """
    info = load_label_catalogue().status(status)
    return info is not None and info.session_eligible


def status_requires_linked_branch(status: str) -> bool:
    """Check if status requires a linked branch to start/restart session.

    Config-driven: reads ``requires_branch`` from the vscodeclaude block
    in labels.json.  Statuses without a vscodeclaude config or without
    ``requires_branch: true`` return False.

    Args:
        status: Status label like "status-04:plan-review"

    Returns:
        True if the status config has ``requires_branch: true``
    """
    block = load_label_catalogue().vscodeclaude(status)
    return block is not None and block.requires_branch


def _is_issue_eligible(
    issue: IssueData,
    labels: LabelCatalogue,
    github_username: str,
) -> bool:
    """Check if an issue is eligible for vscodeclaude session.

    Args:
        issue: Issue to check
        labels: Label catalogue; its ignore labels match ignoring case
        github_username: Username that must be assigned

    Returns:
        True if issue has exactly one human_action label, no ignore labels,
        no open native blocker, and is assigned to github_username.
        False otherwise.
    """
    return (
        labels.only_label_in("human_action", issue["labels"]) is not None
        and ignore_reason(issue, labels) is None
        and github_username in issue["assignees"]
    )


def _filter_eligible_vscodeclaude_issues(
    all_issues: list[IssueData],
    github_username: str,
) -> list[IssueData]:
    """Filter issues for vscodeclaude eligibility from a pre-fetched list.

    This is a pure filtering function that works on already-fetched issues,
    enabling cache reuse across multiple operations.

    Filters for:
    - Open issues only (state == "open")
    - Exactly one human_action label
    - Assigned to github_username
    - No ignore_labels and no open native blocker

    Args:
        all_issues: Pre-fetched list of issues to filter
        github_username: Username to filter assignments

    Returns:
        List of eligible issues sorted by priority (later stages first)
    """
    labels = load_label_catalogue()

    # Filter issues - only open issues are eligible
    eligible_issues = [
        issue
        for issue in all_issues
        if issue["state"] == "open"
        and _is_issue_eligible(issue, labels, github_username)
    ]

    # Sort by numeric prefix descending (higher number = higher priority)
    def get_issue_priority(issue: IssueData) -> int:
        """Get max priority from issue's status labels.

        Returns:
            Maximum numeric priority from status labels.
        """
        return max(
            (_get_status_priority(label) for label in issue["labels"]), default=0
        )

    eligible_issues.sort(key=get_issue_priority, reverse=True)

    return eligible_issues


def build_eligible_issues_with_branch_check(
    repo_names: list[str],
    cached_issues_by_repo: dict[str, dict[int, IssueData]],
) -> tuple[list[tuple[str, IssueData]], set[tuple[str, int]]]:
    """Build eligible issues list with branch requirement checking.

    Args:
        repo_names: List of repo config names from coordinator.repos
        cached_issues_by_repo: Issue cache keyed by ``repo_full_name`` ->
            ``{issue_number: IssueData}``. Nothing is fetched here, so a repo
            missing from it has no eligible issues.

    Returns:
        Tuple of:
        - List of (repo_full_name, issue) tuples for eligible issues
        - Set of (repo_full_name, issue_number) tuples for issues
          that require but lack a linked branch

    This function:
    1. Loops through each repo
    2. Loads repo config and GitHub username
    3. Filters the repo's cached issues for vscodeclaude eligibility
    4. For status-04/07 issues, checks for linked branch
    5. Adds to issues_without_branch set if branch missing/multiple
    """
    eligible_issues_list: list[tuple[str, IssueData]] = []
    issues_without_branch: set[tuple[str, int]] = set()

    for repo_name in repo_names:
        try:
            # Load repo config
            config_data = load_config()
            repos_section = config_data.get("coordinator", {}).get("repos", {})
            repo_config = repos_section.get(repo_name, {})
            repo_url = repo_config.get("repo_url", "")
            if not repo_url:
                continue

            # Get repo_full_name from repo_url
            try:
                repo_identifier = RepoIdentifier.from_repo_url(repo_url)
                repo_full_name = repo_identifier.full_name
            except ValueError:
                # Fallback: extract from URL directly
                url_clean = repo_url.rstrip("/")
                if url_clean.endswith(".git"):
                    url_clean = url_clean[:-4]
                parts = url_clean.split("/")
                if len(parts) >= 2:
                    repo_full_name = f"{parts[-2]}/{parts[-1]}"
                else:
                    continue

            # Get GitHub username from authenticated session
            try:
                github_username = get_github_username()
            except ValueError as e:
                raise_if_rate_limited(e)
                logger.warning(f"Failed to get GitHub username for {repo_name}: {e}")
                continue

            all_issues = cached_issues_by_repo.get(repo_full_name, {}).values()
            eligible_issues = _filter_eligible_vscodeclaude_issues(
                list(all_issues), github_username
            )

            # Run-scoped branch cache for linked branch checks
            branch_cache = BranchLookupCache.load(IssueBranchManager(repo_url=repo_url))

            # Add to result list and check branch requirements
            try:
                for issue in eligible_issues:
                    eligible_issues_list.append((repo_full_name, issue))

                    # Check if this issue needs branch but doesn't have one
                    status = get_issue_status(issue)
                    if status_requires_linked_branch(status):
                        branch = lookup_branch(branch_cache, issue)
                        if branch is None:
                            issues_without_branch.add((repo_full_name, issue["number"]))
            finally:
                branch_cache.save()

        except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            raise_if_rate_limited(e)
            logger.warning(f"Failed to process repo {repo_name}: {e}")
            continue

    return eligible_issues_list, issues_without_branch


def find_untrusted_launch_keys(
    eligible_issues: list[tuple[str, IssueData]],
    sessions: list[VSCodeClaudeSession],
    issues_without_branch: set[tuple[str, int]],
) -> set[tuple[str, int]]:
    """Return (repo_full_name, number) of launchable rows whose body is not trusted.

    Only rows a session could be created for are looked up: rows with a
    session, rows needing a branch and status-ineligible rows are skipped.
    A failed lookup counts as untrusted.

    Args:
        eligible_issues: Eligible issues as (repo_full_name, issue) tuples
        sessions: Current sessions; their issues are skipped
        issues_without_branch: (repo_full_name, issue_number) of issues that
            require but lack a linked branch; skipped

    Returns:
        Set of (repo_full_name, issue_number) for untrusted launchable rows.

    Raises:
        GitHubRateLimitError: If a trust lookup hit a GitHub rate limit.
    """  # noqa: DOC502 - raised inside evaluate_body_trust
    session_keys = {(s["repo"], s["issue_number"]) for s in sessions}
    managers: dict[str, IssueManager] = {}
    untrusted_keys: set[tuple[str, int]] = set()
    for repo_full_name, issue in eligible_issues:
        key = (repo_full_name, issue["number"])
        if key in session_keys or key in issues_without_branch:
            continue
        if not is_status_eligible_for_session(get_issue_status(issue)):
            continue
        if repo_full_name not in managers:
            managers[repo_full_name] = IssueManager(
                repo_url=f"https://github.com/{repo_full_name}"
            )
        trust = evaluate_body_trust(managers[repo_full_name], issue)
        if trust.status is not BodyTrust.TRUSTED:
            untrusted_keys.add(key)
    return untrusted_keys
