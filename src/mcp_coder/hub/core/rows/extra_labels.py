"""Extra-label row selector.

``extra_labels``: open cached issues carrying a label chosen under
``view.extra_labels`` in ``hub.json`` (View → Label groups…), whatever
their status or assignment; ``status-*`` labels never match. Every match is
picked, so ``selected_by`` lists it even when another selector picked the row
too.
"""

from __future__ import annotations

from collections.abc import Mapping

from mcp_coder.config.label_config import non_status_labels
from mcp_coder.mcp_workspace_github import IssueData

from ..model import AssessContext, IssueKey, RowFacts
from .base import RowSelector

EXTRA_LABELS = "extra_labels"
"""Selector name; a row picked by it alone has ``selected_by == (EXTRA_LABELS,)``."""

EXTRA_LABELS_KEY = "view.extra_labels"
"""Settings path of the chosen labels."""


def clean_extra_labels(raw: object) -> list[str]:
    """Return the string entries of ``raw``, deduplicated casefolded, order kept.

    ``hub.json`` is hand-editable, so anything but a list or tuple yields
    ``[]`` and non-string entries are dropped. The first spelling of each
    label is kept.
    """
    if not isinstance(raw, (list, tuple)):
        return []
    seen: set[str] = set()
    kept: list[str] = []
    for entry in raw:
        if not isinstance(entry, str):
            continue
        folded = entry.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        kept.append(entry)
    return kept


def select_extra_labels(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]:
    """Pick the open cached issues with a chosen label, compared casefolded.

    Only non-status labels match, as in the ``LABELS`` cell the label groups
    read: a ``status-*`` entry in ``view.extra_labels`` picks nothing. Status
    and assignment do not matter; only the open-issue cache is read, nothing
    is fetched.

    Returns:
        The picked keys.
    """
    del facts, selected
    wanted = {
        label.casefold()
        for label in clean_extra_labels(ctx.settings.get(EXTRA_LABELS_KEY, []))
    }
    if not wanted:
        return set()
    return {
        key
        for key, issue in issues.items()
        if issue["state"] == "open"
        and any(
            label.casefold() in wanted for label in non_status_labels(issue["labels"])
        )
    }


EXTRA_LABELS_SELECTOR = RowSelector(
    EXTRA_LABELS, 320, frozenset({"active", "groups", "all"}), select_extra_labels
)
