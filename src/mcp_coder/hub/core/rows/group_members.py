"""The ``group_members`` row selector of the ``groups`` scope."""

from __future__ import annotations

from collections.abc import Mapping

from mcp_coder.mcp_workspace_github import IssueData

from ..model import AssessContext, IssueKey, RowFacts
from .base import RowSelector


def select_group_members(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick every member of each work group that has an ``active`` row.

    ``links.components`` holds only open cached issues of shown repos, so the
    picks are the open members. Picks the ``active`` selector did not make
    become context rows.

    Returns:
        The picked keys.
    """
    del issues, facts
    components = ctx.links.components
    wanted = {
        components[key]
        for key in selected.get("active", frozenset())
        if key in components
    }
    return {key for key, group in components.items() if group in wanted}


GROUP_MEMBERS_SELECTOR = RowSelector(
    "group_members", 150, frozenset({"groups"}), select_group_members
)
