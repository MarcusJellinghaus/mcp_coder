"""The ``kept_merged`` row selector: closed issues merged during this hub run.

"Merged" means the issue carries the ``merged`` status label, or it closed
while the hub remembered a PR number for it (a hand-made PR whose
``Closes #N`` left the label as it was). Only issues this run saw open and
picked by ``active`` carry the ``seen_active_open`` marker, so issues merged
before the hub started are not picked. Kept rows are context rows: ``active``
did not pick them.
"""

from __future__ import annotations

from collections.abc import Mapping

from mcp_coder.jenkins_operations.console_log import status_labels
from mcp_coder.mcp_workspace_github import IssueData

from ..assess.next_action import MERGED_ID
from ..model import AssessContext, IssueKey, RowFacts, RowView
from .base import RowSelector

KEPT_MERGED = "kept_merged"
"""Selector name; a kept row has it in ``row.selected_by`` and not ``active``."""


def is_kept_merged(row: RowView) -> bool:
    """Return whether the row is kept only because it was merged during this run."""
    return KEPT_MERGED in row.selected_by and "active" not in row.selected_by


def select_kept_merged(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick closed issues this run saw open and active that were merged.

    An issue counts as merged when a PR number is remembered for it, or when
    its single status label is the catalogue's ``merged`` status. The status
    label of an issue with an ``ignore_status`` label is not counted.

    Returns:
        The picked keys.
    """
    del facts, selected
    picked: set[IssueKey] = set()
    for key, issue in issues.items():
        memory = ctx.memory.get(key)
        if issue["state"] != "closed" or memory is None:
            continue
        if not memory.seen_active_open:
            continue
        labels = status_labels(issue["labels"])
        info = ctx.labels.status(labels[0]) if len(labels) == 1 else None
        merged_label = (
            ctx.labels.ignore_status_label(issue["labels"]) is None
            and info is not None
            and info.internal_id == MERGED_ID
        )
        if memory.last_pr_number is not None or merged_label:
            picked.add(key)
    return picked


KEPT_MERGED_SELECTOR = RowSelector(
    KEPT_MERGED, 110, frozenset({"active", "groups", "all"}), select_kept_merged
)
