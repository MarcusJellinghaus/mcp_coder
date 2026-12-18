"""The ``active`` and ``all_open`` row selectors."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from mcp_coder.jenkins_operations.console_log import status_labels
from mcp_coder.mcp_workspace_github import IssueData

from ..labels import LabelCatalogue
from ..model import AssessContext, IssueKey, RowFacts
from .base import RowSelector


def is_active_status(labels: Sequence[str], catalogue: LabelCatalogue) -> bool:
    """Return whether an issue's status labels make it active.

    No status label, 2+ or an unknown label are active; a single known label
    is active unless it is the catalogue's ``default`` status.
    """
    if not labels:
        return True
    if len(labels) > 1:
        return True
    info = catalogue.status(labels[0])
    return info is None or not info.default


def _assigned_to(issue: IssueData, me: str | None) -> bool:
    """Return whether ``me`` is among the assignees, compared casefolded."""
    if not me:
        return False
    return me.casefold() in {login.casefold() for login in issue["assignees"]}


def select_active(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick the rows of the Active view.

    Open issues with an active status or without a status label, open
    default-status issues assigned to me, and every cached issue
    ``status_rows`` lists (closed session issues included, so cleanup stays
    visible). An open issue with an
    ``ignore_status`` label is picked only when assigned to me, whatever its
    status label.

    Returns:
        The picked keys.
    """
    del facts, selected
    picked: set[IssueKey] = set()
    default = ctx.labels.default_status
    for key, issue in issues.items():
        if issue["state"] != "open":
            continue
        if ctx.labels.ignore_status_label(issue["labels"]) is not None:
            if _assigned_to(issue, ctx.me):
                picked.add(key)
            continue
        labels = status_labels(issue["labels"])
        mine = (
            default is not None and labels == [default] and _assigned_to(issue, ctx.me)
        )
        if mine or is_active_status(labels, ctx.labels):
            picked.add(key)
    picked.update(key for key in ctx.status_rows if key in issues)
    return picked


def select_all_open(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick every open cached issue.

    Returns:
        The picked keys.
    """
    del facts, selected, ctx
    return {key for key, issue in issues.items() if issue["state"] == "open"}


ACTIVE_SELECTOR = RowSelector(
    "active", 100, frozenset({"active", "groups", "all"}), select_active
)
ALL_OPEN_SELECTOR = RowSelector("all_open", 200, frozenset({"all"}), select_all_open)
