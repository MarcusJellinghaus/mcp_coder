"""Park gate: move blocked issues at a promotion target to its blocked target.

An issue at a label's ``promotes_to`` (for example ``status-02:awaiting-planning``)
that has an open native blocker and no ignore label belongs at that label's
``promotes_to_when_blocked`` (for example ``status-01b:analysed-awaiting-blocker``)
instead of being skipped on every cycle.

This module must not import ``core`` or ``cycle``: ``core`` imports it.
"""

from typing import Any, NamedTuple

from ...config.label_config import get_ignore_label_names, get_promotions
from ...mcp_workspace_github import IssueData
from ...workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY, ignore_reason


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
