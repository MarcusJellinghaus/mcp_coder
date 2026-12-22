"""Issue helpers shared by workflows.

Topics: status label, ignore reasons (ignore labels and open native blockers;
issues at an analyse-issue status are exempt from the blocker reason),
comment marker, linked branch.
"""

import logging
from collections.abc import Iterable

from mcp_coder.config.label_config import status_labels
from mcp_coder.config.workflow_mapping import (
    BUSY_OF_STEP,
    DISPATCH_OF_STEP,
    ISSUE_ANALYSIS_STEPS,
)
from mcp_coder.mcp_workspace_github import (
    BranchLookup,
    BranchLookupCache,
    BranchLookupError,
    GithubException,
    IssueData,
)

logger = logging.getLogger(__name__)

__all__ = [
    "BLOCKED_BY_DEPENDENCY",
    "get_issue_status",
    "has_open_blocker",
    "ignore_reason",
    "ignore_reasons",
    "is_marked",
    "lookup_branch",
    "lookup_branch_status",
]

BLOCKED_BY_DEPENDENCY = "blocked by dependency"
"""Ignore reason for an issue with an open native "blocked by" link."""

_BLOCKER_EXEMPT: frozenset[str] = frozenset(
    label
    for step in ISSUE_ANALYSIS_STEPS
    for label in (DISPATCH_OF_STEP[step], BUSY_OF_STEP[step])
)
"""Statuses whose issues are processed despite an open native blocker."""


def get_issue_status(issue: IssueData) -> str:
    """Get the status label from an issue.

    Args:
        issue: Issue data dict

    Returns:
        Status label string or empty string if none found
    """
    return next(iter(status_labels(issue["labels"])), "")


def has_open_blocker(issue: IssueData) -> bool:
    """Return True if the issue has at least one open native blocker.

    ``blocked_by_open`` may be missing or None (unknown); both mean not blocked,
    so the field is read with ``.get()``.

    Args:
        issue: Issue data dict

    Returns:
        True if ``blocked_by_open`` is greater than zero
    """
    return (issue.get("blocked_by_open") or 0) > 0


def ignore_reason(issue: IssueData, ignore_labels: Iterable[str]) -> str | None:
    """Return why the issue is ignored, or None if it is not.

    A matching ignore label wins over an open native blocker. An issue at an
    analyse-issue status is not ignored for an open native blocker.

    Args:
        issue: Issue data dict
        ignore_labels: Configured ignore label names, matched ignoring case

    Returns:
        The matching label as written on the issue, else
        ``BLOCKED_BY_DEPENDENCY`` for an open native blocker (not at an
        analyse-issue status), else None
    """
    reasons = ignore_reasons(issue["labels"], has_open_blocker(issue), ignore_labels)
    return reasons[0] if reasons else None


def ignore_reasons(
    label_names: Iterable[str], blocked: bool, ignore_labels: Iterable[str]
) -> list[str]:
    """Return every reason an issue is ignored; empty if it is not.

    An open native blocker is not a reason for an issue at an analyse-issue
    status (``status-11`` / ``status-11i`` / ``status-11a`` /
    ``status-11ai``): analysing a blocked issue is allowed. Ignore labels
    count on every status.

    Args:
        label_names: Label names on the issue
        blocked: Whether the issue has an open native blocker
        ignore_labels: Configured ignore label names, matched ignoring case

    Returns:
        The matching labels as written on the issue, in issue order, then
        ``BLOCKED_BY_DEPENDENCY`` for an open native blocker unless the
        issue is at an analyse-issue status
    """
    names = list(label_names)
    ignore = {name.lower() for name in ignore_labels}
    reasons = [name for name in names if name.lower() in ignore]
    if blocked and not any(name in _BLOCKER_EXEMPT for name in names):
        reasons.append(BLOCKED_BY_DEPENDENCY)
    return reasons


def is_marked(body: str, marker: str = "❌") -> bool:
    """Return True if the first line of ``body`` contains ``marker``.

    mcp-coder's automated notes carry the marker on their first line.

    Args:
        body: Comment body text
        marker: Marker string to look for

    Returns:
        True if the first line contains the marker
    """
    if not body:
        return False
    return marker in body.splitlines()[0]


def lookup_branch_status(
    cache: BranchLookupCache, issue: IssueData, *, log_level: int = logging.WARNING
) -> BranchLookup | None:
    """Return the issue's branch lookup, or None on a lookup error (logged at ``log_level``).

    Raises:
        GitHubRateLimitError: On a rate limit (propagates).
    """  # noqa: DOC502  # raised by cache.lookup, not caught here
    try:
        return cache.lookup(issue)
    except (BranchLookupError, ValueError, GithubException) as exc:
        logger.log(
            log_level, "Branch lookup failed for issue #%d: %s", issue["number"], exc
        )
        return None


def lookup_branch(cache: BranchLookupCache, issue: IssueData) -> str | None:
    """Return the issue's single branch, or None for not_found/ambiguous/lookup errors.

    Raises:
        GitHubRateLimitError: On a rate limit (propagates).
    """  # noqa: DOC502  # raised by lookup_branch_status, not caught here
    result = lookup_branch_status(cache, issue, log_level=logging.WARNING)
    return None if result is None else result.branch
