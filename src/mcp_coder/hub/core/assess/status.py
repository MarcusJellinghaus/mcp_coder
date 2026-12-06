"""``status`` contributor: resolves a row's status, category and assignment once.

Every later contributor reads the resolved status from the draft.
"""

from __future__ import annotations

from mcp_coder.jenkins_operations.console_log import status_labels

from ..model import AssessContext, Assignment, Attention, RowFacts
from .base import RowDraft


def assignment_of(assignees: list[str], me: str | None) -> Assignment:
    """Return ``none`` without assignees, ``me`` when I am one (casefolded)."""
    if not assignees:
        return "none"
    if me and me.casefold() in {login.casefold() for login in assignees}:
        return "me"
    return "other"


class StatusContributor:
    """Pending label, else the cached ``status-*`` labels, via the catalogue."""

    name = "status"
    order = 100

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the status labels, status, category and assignment.

        2+ or unknown status labels leave the status ``None`` and raise a dark
        red reason.
        """
        issue = facts.issue.value
        if issue is None:
            return
        memory = ctx.memory.get(facts.key)
        if memory is not None and memory.pending_label is not None:
            labels: tuple[str, ...] = (memory.pending_label.label,)
        else:
            labels = tuple(status_labels(issue["labels"]))
        draft.status_labels = labels
        if len(labels) >= 2:
            draft.raise_attention(
                Attention.DARK_RED, f"2+ status labels: {', '.join(labels)}"
            )
        elif labels:
            info = ctx.labels.status(labels[0])
            if info is None:
                draft.raise_attention(
                    Attention.DARK_RED, f"unknown status label {labels[0]}"
                )
            else:
                draft.status = info
                draft.category = info.category
        draft.assignment = assignment_of(issue["assignees"], ctx.me)
