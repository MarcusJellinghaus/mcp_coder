"""Park gate: move blocked issues at a promotion target to its blocked target.

An issue at a label's ``promotes_to`` (for example ``status-02:awaiting-planning``)
that has an open native blocker and no ignore label belongs at that label's
``promotes_to_when_blocked`` (for example ``status-01b:analysed-awaiting-blocker``)
instead of being skipped on every cycle.

This module must not import ``core`` or ``cycle``: ``core`` imports it.
"""

import logging
from typing import Any, NamedTuple

from ...config.label_config import (
    build_label_lookups,
    get_ignore_label_names,
    get_promotions,
)
from ...mcp_workspace_github import (
    GithubException,
    IssueData,
    IssueManager,
    RepoIdentifier,
    update_issue_labels_in_cache,
)
from ...workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY, ignore_reason
from ...workflow_utils.label_transitions import update_workflow_label
from ...workflow_utils.rate_limit import raise_if_rate_limited

logger = logging.getLogger(__name__)


class ParkCandidate(NamedTuple):
    """An issue to move from its bot_pickup label to the blocked target."""

    issue: IssueData
    from_label: str
    to_label: str


def issues_to_park(
    issues: list[IssueData], labels_config: dict[str, Any]
) -> list[ParkCandidate]:
    """Select the open issues that should be parked.

    An issue qualifies when it is open, carries exactly one bot_pickup label,
    that label is the ``promotes_to`` of an entry with ``promotes_to_when_blocked``,
    and its ignore reason is an open native blocker. An ignore label wins over
    the blocker, so an issue with one is never parked.

    Args:
        issues: Issues to check
        labels_config: Loaded label configuration

    Returns:
        Park candidates in input order; empty when nothing qualifies.
    """
    targets = {
        to: blocked for _, to, blocked in get_promotions(labels_config) if blocked
    }
    bot_pickup = {
        label["name"]
        for label in labels_config["workflow_labels"]
        if label["category"] == "bot_pickup"
    }
    ignore = get_ignore_label_names(labels_config)

    candidates: list[ParkCandidate] = []
    for issue in issues:
        if issue.get("state") != "open":
            continue
        pickup = set(issue["labels"]) & bot_pickup
        if len(pickup) != 1:
            continue
        (label,) = pickup
        if label not in targets:
            continue
        if ignore_reason(issue, ignore) == BLOCKED_BY_DEPENDENCY:
            candidates.append(ParkCandidate(issue, label, targets[label]))
    return candidates


def park_issues(
    repo_name: str,
    repo_identifier: RepoIdentifier,
    issue_manager: IssueManager,
    candidates: list[ParkCandidate],
    labels_config: dict[str, Any],
) -> list[int]:
    """Move each candidate to its blocked target label; return the parked issue numbers.

    The repository's labels are checked once up front: when a target label is
    missing nothing is written, so no issue loses its label half-way. A failed
    transition skips that issue; a failed cache update keeps it parked, since the
    label on GitHub has already moved.

    Args:
        repo_name: Repository name used in log lines
        repo_identifier: Repository whose issue cache is patched
        issue_manager: Issue manager of the repository
        candidates: Issues to park, from ``issues_to_park``
        labels_config: Loaded label configuration

    Returns:
        Parked issue numbers in candidate order; empty when nothing was parked.

    Raises:
        GitHubRateLimitError: If a GitHub rate limit is hit.
    """  # noqa: DOC502 - raised via raise_if_rate_limited / helpers
    if not candidates:
        return []

    try:
        available = {label["name"] for label in issue_manager.get_available_labels()}
    except (ValueError, GithubException) as exc:
        raise_if_rate_limited(exc)
        logger.warning(
            "coordinator: %s: label lookup failed, nothing parked: %s", repo_name, exc
        )
        return []

    missing = {c.to_label for c in candidates} - available
    if missing:
        logger.warning(
            "coordinator: %s: label(s) missing, nothing parked "
            "(run gh-tool define-labels): %s",
            repo_name,
            ", ".join(sorted(missing)),
        )
        return []

    name_to_id = build_label_lookups(labels_config)["name_to_id"]
    parked: list[int] = []
    for candidate in candidates:
        number = candidate.issue["number"]
        if not update_workflow_label(
            issue_manager,
            name_to_id[candidate.from_label],
            name_to_id[candidate.to_label],
            validated_issue_number=number,
            log_level=logging.DEBUG,
        ):
            logger.warning(
                "coordinator: %s #%d not parked at %s",
                repo_name,
                number,
                candidate.to_label,
            )
            continue

        count = candidate.issue.get("blocked_by_open") or 0
        logger.info(
            "coordinator: %s #%d has %d open %s → %s",
            repo_name,
            number,
            count,
            "blocker" if count == 1 else "blockers",
            candidate.to_label.split(":")[0],
        )
        try:
            update_issue_labels_in_cache(
                repo_identifier,
                issue_number=number,
                old_label=candidate.from_label,
                new_label=candidate.to_label,
            )
        except Exception as cache_error:  # pylint: disable=broad-exception-caught  # cache errors are not typed
            raise_if_rate_limited(cache_error)
            logger.warning(
                "coordinator: %s #%d cache update failed: %s",
                repo_name,
                number,
                cache_error,
            )
        parked.append(number)
    return parked
