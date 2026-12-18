"""``status`` contributor: resolves a row's status, category and assignment once.

Every later contributor reads the resolved status from the draft.
"""

from __future__ import annotations

from mcp_coder.config.label_config import IgnoreLabel
from mcp_coder.jenkins_operations.console_log import status_labels

from ..labels import non_status_labels
from ..model import AssessContext, Assignment, Attention, CellKey, RowFacts
from .base import RowDraft

ASSIGNEES: CellKey[tuple[str, ...]] = CellKey("assignees")
"""The issue's assignee logins; the current user (casefolded match) shows as ``me``."""

IGNORED_STATUS: CellKey[IgnoreLabel] = CellKey("ignored_status")
"""The issue's ignore_status label; set instead of a status."""

LABELS: CellKey[tuple[str, ...]] = CellKey("labels")
"""The issue's labels without ``status-*`` ones, in issue order."""

TWO_LABELS_REASON = "2+ status labels"
"""Start of the attention reason for an issue with 2+ status labels."""

UNKNOWN_LABEL_REASON = "unknown status label"
"""Start of the attention reason for a status label not in the catalogue."""

NO_STATUS_REASON = "no status label"
"""Attention reason of an open issue without any status label (yellow).

Must not start with ``TWO_LABELS_REASON`` or ``UNKNOWN_LABEL_REASON``: the
Status cell shows ``—`` for it, not ``?``.
"""


def is_status_reason(reason: str) -> bool:
    """Return whether an attention reason comes from this contributor."""
    return reason.startswith((TWO_LABELS_REASON, UNKNOWN_LABEL_REASON))


def assignment_of(assignees: list[str], me: str | None) -> Assignment:
    """Return ``none`` without assignees, ``me`` when I am one (casefolded)."""
    if not assignees:
        return "none"
    if me and me.casefold() in {login.casefold() for login in assignees}:
        return "me"
    return "other"


def assignee_names(assignees: list[str], me: str | None) -> tuple[str, ...]:
    """Return the assignee logins in order, with my login (casefolded) as ``me``."""
    mine = me.casefold() if me else None
    return tuple("me" if login.casefold() == mine else login for login in assignees)


class StatusContributor:
    """Pending label, else the cached ``status-*`` labels, via the catalogue."""

    name = "status"
    order = 100

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the status labels, status, category, assignment, assignees and labels.

        2+ or unknown status labels leave the status ``None`` and raise a dark
        red reason. An ``ignore_status`` label replaces the status: the
        ``IGNORED_STATUS`` cell is set and the ``status-*`` labels (pending
        label included) are not read, so every status-driven rule skips the row.
        An open, non-context issue without any status label raises a yellow
        ``NO_STATUS_REASON``.
        """
        issue = facts.issue.value
        if issue is None:
            return
        ignored = ctx.labels.ignore_status_label(issue["labels"])
        if ignored is not None:
            draft.set_cell(IGNORED_STATUS, ignored)
        else:
            self._resolve_status(issue["labels"], facts, ctx, draft)
            if (
                not draft.context
                and issue["state"] == "open"
                and not draft.status_labels
            ):
                draft.raise_attention(Attention.YELLOW, NO_STATUS_REASON)
        draft.assignment = assignment_of(issue["assignees"], ctx.me)
        draft.set_cell(ASSIGNEES, assignee_names(issue["assignees"], ctx.me))
        # The cached labels, not the pending label: the column and the label
        # groups describe the issue as GitHub has it.
        draft.set_cell(LABELS, non_status_labels(issue["labels"]))

    @staticmethod
    def _resolve_status(
        issue_labels: list[str], facts: RowFacts, ctx: AssessContext, draft: RowDraft
    ) -> None:
        """Set the status labels, status and category from the ``status-*`` labels."""
        memory = ctx.memory.get(facts.key)
        if memory is not None and memory.pending_label is not None:
            labels: tuple[str, ...] = (memory.pending_label.label,)
        else:
            labels = tuple(status_labels(issue_labels))
        draft.status_labels = labels
        if len(labels) >= 2:
            draft.raise_attention(
                Attention.DARK_RED, f"{TWO_LABELS_REASON}: {', '.join(labels)}"
            )
        elif labels:
            info = ctx.labels.status(labels[0])
            if info is None:
                draft.raise_attention(
                    Attention.DARK_RED, f"{UNKNOWN_LABEL_REASON} {labels[0]}"
                )
            else:
                draft.status = info
                draft.category = info.category
