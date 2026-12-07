"""The ``favourites`` row selector: open issues carrying a favourite label."""

from __future__ import annotations

from collections.abc import Mapping

from mcp_coder.mcp_workspace_github import IssueData

from ..model import AssessContext, IssueKey, RowFacts, RowView
from .base import RowSelector

FAVOURITES = "favourites"
"""Selector name; a row is a favourite when it is in ``row.selected_by``."""


def is_favourite(row: RowView) -> bool:
    """Return whether the ``favourites`` selector picked the row."""
    return FAVOURITES in row.selected_by


def select_favourites(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick the open cached issues with a favourite label, compared casefolded.

    Status, assignment and ignore labels do not matter; only the open-issue
    cache is read, nothing is fetched.

    Returns:
        The picked keys.
    """
    del facts, selected
    wanted = ctx.labels.favourite_labels
    if not wanted:
        return set()
    return {
        key
        for key, issue in issues.items()
        if issue["state"] == "open"
        and any(label.casefold() in wanted for label in issue["labels"])
    }


FAVOURITES_SELECTOR = RowSelector(
    FAVOURITES, 300, frozenset({"active", "groups", "all"}), select_favourites
)
