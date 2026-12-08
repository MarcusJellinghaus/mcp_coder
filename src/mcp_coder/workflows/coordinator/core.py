"""Core business logic for coordinator package.

This module contains:
- Stage ordering of issues
- Issue filtering functions (direct fetch, and a filter for cached issue lists)
- Workflow dispatch function
"""

import logging
from enum import Enum

from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING

from ...config.label_config import (
    get_ignore_label_names,
    get_labels_config_path,
    load_labels_config,
)
from ...jenkins_operations.client import JenkinsClient
from ...jenkins_operations.diagnostics import job_url_path
from ...jenkins_operations.executor import build_jenkins_label
from ...mcp_workspace_github import (
    IssueBranchManager,
    IssueData,
    IssueManager,
    RepoIdentifier,
)
from ...utils.log_utils import OUTPUT
from ...workflow_utils.issue_helpers import ignore_reason
from ...workflow_utils.rate_limit import as_rate_limit
from .command_templates import PRIORITY_ORDER, WORKFLOW_TEMPLATES
from .park import ParkCandidate, issues_to_park

logger = logging.getLogger(__name__)


def stage_index(issue: IssueData) -> int:
    """Position of the issue's stage in PRIORITY_ORDER; lower is dispatched first.

    Returns:
        Index of the first label found in PRIORITY_ORDER, len(PRIORITY_ORDER) if none.
    """
    for label in issue["labels"]:
        if label in PRIORITY_ORDER:
            return PRIORITY_ORDER.index(label)
    return len(PRIORITY_ORDER)


def _filter_eligible_issues(issues: list[IssueData]) -> list[IssueData]:
    """Filter issues for eligibility (same logic as get_eligible_issues).

    Args:
        issues: List of issues to filter

    Returns:
        Eligible issues in input order; the coordinator sorts globally.
    """
    # Load label configuration
    labels_config = load_labels_config(get_labels_config_path())

    # Extract bot_pickup labels and ignore_labels
    bot_pickup_labels = set()
    for label in labels_config["workflow_labels"]:
        if label["category"] == "bot_pickup":
            bot_pickup_labels.add(label["name"])

    ignore = {name.lower() for name in get_ignore_label_names(labels_config)}

    # Filter issues (only open state)
    eligible_issues = []
    for issue in issues:
        # Skip if not open
        if issue.get("state") != "open":
            continue

        issue_labels = set(issue["labels"])

        # Count bot_pickup labels on this issue
        bot_pickup_count = len(issue_labels & bot_pickup_labels)

        # Skip if not exactly one bot_pickup label
        if bot_pickup_count != 1:
            continue

        # Skip if it has an ignore label (compared ignoring case)
        # or an open native blocker
        if ignore_reason(issue, ignore) is not None:
            continue

        # Issue is eligible
        eligible_issues.append(issue)

    return eligible_issues


def get_eligible_issues(
    issue_manager: IssueManager,
    log_level: str = "INFO",  # pylint: disable=unused-argument
    parked: list[ParkCandidate] | None = None,
) -> list[IssueData]:
    """Get issues ready for automation.

    Args:
        issue_manager: IssueManager instance for GitHub API calls
        log_level: Logging level for debug output
        parked: Optional sink; when given, the park candidates among all
            fetched open issues are appended to it. The return value does
            not depend on it.

    Returns:
        Eligible issues in the order list_issues returned them; the
        coordinator sorts globally.

    """
    # Load label configuration
    labels_config = load_labels_config(get_labels_config_path())

    # Extract bot_pickup labels (labels with category="bot_pickup")
    bot_pickup_labels = set()
    for label in labels_config["workflow_labels"]:
        if label["category"] == "bot_pickup":
            bot_pickup_labels.add(label["name"])

    # Lowercase ignore-label names; issue labels are compared ignoring case
    ignore = {name.lower() for name in get_ignore_label_names(labels_config)}

    # Query all open issues (exclude pull requests)
    all_issues = issue_manager.list_issues(state="open", include_pull_requests=False)
    logger.debug(f"Found {len(all_issues)} open issues")
    if parked is not None:
        parked.extend(issues_to_park(all_issues, labels_config))

    # Filter issues
    eligible_issues = []
    for issue in all_issues:
        issue_labels = set(issue["labels"])

        # Count bot_pickup labels on this issue
        bot_pickup_count = len(issue_labels & bot_pickup_labels)

        # Skip if not exactly one bot_pickup label
        if bot_pickup_count != 1:
            continue

        # Skip if it has an ignore label (compared ignoring case)
        # or an open native blocker
        if ignore_reason(issue, ignore) is not None:
            continue

        # Issue is eligible
        eligible_issues.append(issue)

    logger.debug(f"Filtered to {len(eligible_issues)} eligible issues")

    return eligible_issues


class DispatchResult(Enum):
    """Outcome of dispatch_workflow."""

    STARTED = "started"
    NOT_STARTED = "not_started"  # no linked branch, or invalid repo URL
    STARTED_LABEL_RATE_LIMITED = "started_label_rate_limited"


def dispatch_workflow(
    issue: IssueData,
    workflow_name: str,  # pylint: disable=unused-argument
    repo_config: dict[str, str],
    repo_name: str,
    jenkins_client: JenkinsClient,
    issue_manager: IssueManager,
    branch_manager: IssueBranchManager,
    log_level: str,
) -> DispatchResult:
    """Trigger Jenkins job for workflow and update issue label.

    Args:
        issue: GitHub issue data
        workflow_name: Workflow to execute ("create-plan", "implement", "create-pr")
        repo_config: Repository configuration with repo_url, executor_job_path, credentials
        repo_name: Repository name, used to build the Jenkins job's LABEL
        jenkins_client: Jenkins client for job triggering
        issue_manager: IssueManager for label updates
        branch_manager: IssueBranchManager for branch resolution
        log_level: Log level to pass to workflow command

    Returns:
        STARTED when the Jenkins job started and the label was swapped;
        NOT_STARTED when no job was started (no linked branch, or invalid
        repo URL); STARTED_LABEL_RATE_LIMITED when the job started but the
        label swap hit a GitHub rate limit.

    Raises:
        ValueError: If linked branch missing for implement/create-pr
    """
    # Step 1: Find current workflow label from issue
    current_label = None
    for label in issue["labels"]:
        if label in WORKFLOW_MAPPING:
            current_label = label
            break

    if not current_label:
        raise ValueError(f"No workflow label found on issue #{issue['number']}")

    workflow_config = WORKFLOW_MAPPING[current_label]

    # Step 2: Determine branch name based on branch_strategy
    if workflow_config["branch_strategy"] == "main":
        branch_name = "main"
    else:  # from_issue
        # Parse repo URL to extract owner and name for branch resolution
        try:
            repo_id = RepoIdentifier.from_repo_url(repo_config["repo_url"])
        except ValueError:
            logger.error(
                f"Invalid GitHub URL in repo config: {repo_config['repo_url']}"
            )
            return DispatchResult.NOT_STARTED

        repo_owner, issue_repo_name = repo_id.owner, repo_id.repo_name

        # Resolve branch with PR fallback (checks linkedBranches then draft/open PRs)
        resolved_branch = branch_manager.get_branch_with_pr_fallback(
            issue_number=issue["number"],
            repo_owner=repo_owner,
            repo_name=issue_repo_name,
        )

        if not resolved_branch:
            logger.error(
                f'No branch found for issue #{issue["number"]} "{issue["title"]}"\n'
                f"  Checked: linkedBranches, draft/open PRs\n"
                f"  Issue URL: {issue['url']}\n"
                f"  Requirement: Issue must have linked branch or draft/open PR"
            )
            return DispatchResult.NOT_STARTED

        branch_name = resolved_branch

    # Step 3: Select appropriate command template based on executor_os and build command
    # Data-driven lookup: an unknown workflow raises KeyError here instead of
    # silently misrouting. str.format() ignores extra kwargs, so all three
    # placeholders are passed uniformly (branch_name is always bound above).
    executor_os = repo_config.get("executor_os", "linux")
    linux_tpl, windows_tpl = WORKFLOW_TEMPLATES[workflow_config["workflow"]]
    template = windows_tpl if executor_os == "windows" else linux_tpl
    command = template.format(
        log_level=log_level, issue_number=issue["number"], branch_name=branch_name
    )

    # Step 4: Build Jenkins job parameters
    params = {
        "REPO_URL": repo_config["repo_url"],
        "BRANCH_NAME": branch_name,
        "COMMAND": command,
        "GITHUB_CREDENTIALS_ID": repo_config["github_credentials_id"],
        "LABEL": build_jenkins_label(
            repo_name, f"#{issue['number']}", workflow_config["workflow"]
        ),
    }

    # Step 5: Trigger Jenkins job
    queue_id = jenkins_client.start_job(repo_config["executor_job_path"], params)

    # Step 6: Get job status to retrieve build URL
    job_status = jenkins_client.get_job_status(queue_id)

    # Build Jenkins links: pipeline URL and build URL (if available)
    jenkins_base_url = jenkins_client.base_url
    pipeline_url = jenkins_base_url + job_url_path(repo_config["executor_job_path"])

    if job_status.url:
        # Build has started - show build URL
        jenkins_link = f"Build: {job_status.url}"
    else:
        # Build still queued - show pipeline URL only
        jenkins_link = f"Pipeline: {pipeline_url}"

    # Step 7: Update issue labels (remove old, add new)
    try:
        issue_manager.remove_labels(issue["number"], current_label)
        issue_manager.add_labels(issue["number"], workflow_config["next_label"])
    except Exception as exc:  # pylint: disable=broad-exception-caught
        if as_rate_limit(exc) is None:
            raise
        logger.error(
            "Issue #%d: Jenkins job started, label not updated "
            "(old label '%s', intended label '%s'): %s",
            issue["number"],
            current_label,
            workflow_config["next_label"],
            exc,
        )
        return DispatchResult.STARTED_LABEL_RATE_LIMITED

    # Step 8: Log success with issue and Jenkins links
    issue_url = issue["url"]
    logger.log(
        OUTPUT,
        f"Successfully dispatched {workflow_config['workflow']} workflow for issue #{issue['number']}: "
        f"removed '{current_label}', added '{workflow_config['next_label']}' | "
        f"Issue: {issue_url} | {jenkins_link}",
    )
    return DispatchResult.STARTED
