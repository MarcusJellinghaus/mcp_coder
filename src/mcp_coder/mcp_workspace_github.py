"""Thin shim re-exporting GitHub operations.

Centralises all GitHub operation imports into a single module.
Most symbols come from mcp_workspace.github_operations; the exceptions are
get_github_token (mcp_workspace.config), set_traffic_log_context
(mcp_workspace.traffic_log), and check_linked_branch / LinkedBranchStatus
(mcp_workspace.checks).
"""

# Sourced from mcp_workspace.checks (not github_operations): the linked-branch check
# for an explicit issue. Re-exported here because workflow_utils can't import
# mcp_coder.checks.
from mcp_workspace.checks.branch_status_rendering import LinkedBranchStatus
from mcp_workspace.checks.linked_branch import check_linked_branch

# Sourced from mcp_workspace.config (not github_operations): GitHub token resolver
# (env var → config file → None). Re-exported here so callers obey the CLAUDE.md rule
# against importing mcp_workspace.* directly.
from mcp_workspace.config import get_github_token

# Top-level package exports
from mcp_workspace.github_operations import (
    BaseGitHubManager,
    CheckResult,
    CIResultsManager,
    CIStatusData,
    GithubException,
    GitHubRateLimitError,
    IssueIdentityMismatchError,
    LabelData,
    LabelsManager,
    MergeResult,
    PullRequestData,
    PullRequestManager,
    RateLimitStatus,
    RepoIdentifier,
    UpdateBranchResult,
    detect_base_branch,
    detect_base_branch_with_source,
    get_authenticated_username,
    get_rate_limit_status,
    get_trusted_commenters,
    github_security_rows,
    is_trusted_author,
    verify_github,
)

# Caching: run-scoped issue → branch lookup cache
from mcp_workspace.github_operations.caching.branches import (
    BranchLookupCache,
    invalidate_branch_entry,
)

# Caching: recognise rate-limit exceptions raised by managers
from mcp_workspace.github_operations.caching.errors import to_rate_limit_error

# Caching: run-scoped open-PR cache (caching/__init__.py is import-free)
from mcp_workspace.github_operations.caching.pull_requests import (
    OpenPullRequest,
    PullRequestCache,
)

# Caching: repo security alerts (caching/__init__.py is import-free)
from mcp_workspace.github_operations.caching.repo_alerts import (
    RepoAlertItem,
    RepoAlertKind,
    RepoAlerts,
    get_repo_alerts,
)

# CI results submodule (TypedDicts + helpers)
from mcp_workspace.github_operations.ci_results_manager import (
    JobData,
)

# Issues subpackage
from mcp_workspace.github_operations.issues import (
    BodyTrust,
    BodyTrustResult,
    BranchLookup,
    BranchLookupError,
    CommentData,
    EventData,
    IssueBranchManager,
    IssueData,
    IssueEventType,
    IssueManager,
    IssuePR,
    IssuePRs,
    create_empty_issue_data,
    get_all_cached_issues,
    get_issue_cache_last_checked,
    query_issue_prs,
    refresh_issue_in_cache,
    update_issue_labels_in_cache,
)
from mcp_workspace.github_operations.issues.base import parse_base_branch
from mcp_workspace.github_operations.issues.linked_branches_mixin import ClosingPRRef

# PR submodule (TypedDicts)
from mcp_workspace.github_operations.pr_types import (
    AlertData,
    ChangesRequestedData,
    ConversationCommentData,
    PRFeedback,
    ReviewThreadData,
)

# Sourced from mcp_workspace.traffic_log (not github_operations): registers the
# command name written on every traffic-log line. Re-exported for the same reason
# as get_github_token.
from mcp_workspace.traffic_log import set_traffic_log_context

__all__: list[str] = [
    # Base manager
    "BaseGitHubManager",
    "get_authenticated_username",
    # Verification
    "CheckResult",
    "github_security_rows",
    "verify_github",
    # CI results
    "CIResultsManager",
    "CIStatusData",
    "JobData",
    # Re-exported so ci.py can classify raised exceptions without a direct
    # `github` import, which the github_library_isolation contract forbids.
    "GithubException",
    # Rate limits
    "GitHubRateLimitError",
    "to_rate_limit_error",
    "RateLimitStatus",
    "get_rate_limit_status",
    # Labels
    "LabelData",
    "LabelsManager",
    # PR
    "PullRequestManager",
    "PullRequestData",
    "MergeResult",
    "UpdateBranchResult",
    "PullRequestCache",
    "OpenPullRequest",
    "AlertData",
    "ChangesRequestedData",
    "ConversationCommentData",
    "PRFeedback",
    "ReviewThreadData",
    # Trust
    "get_trusted_commenters",
    "is_trusted_author",
    "BodyTrust",
    "BodyTrustResult",
    # Repository
    "RepoIdentifier",
    # Repo security alerts
    "RepoAlertItem",
    "RepoAlertKind",
    "RepoAlerts",
    "get_repo_alerts",
    # Issues
    "IssueManager",
    "IssueBranchManager",
    "BranchLookup",
    "BranchLookupError",
    "BranchLookupCache",
    "invalidate_branch_entry",
    "ClosingPRRef",
    "IssueEventType",
    "IssueIdentityMismatchError",
    "IssueData",
    "CommentData",
    "EventData",
    "create_empty_issue_data",
    "get_all_cached_issues",
    "get_issue_cache_last_checked",
    "update_issue_labels_in_cache",
    "refresh_issue_in_cache",
    "IssuePR",
    "IssuePRs",
    "query_issue_prs",
    "check_linked_branch",
    "LinkedBranchStatus",
    # Base branch detection
    "detect_base_branch",
    "detect_base_branch_with_source",
    "parse_base_branch",
    # Token resolver (sourced from mcp_workspace.config)
    "get_github_token",
    # Traffic log context (sourced from mcp_workspace.traffic_log)
    "set_traffic_log_context",
]
