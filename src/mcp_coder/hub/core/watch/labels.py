"""Label lines and label results of the watch.

The GitHub-read ``label:`` line shows the status labels of the cached issue;
the result comes from the row's ``WHOSE_TURN`` cell, never from display text.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime

from mcp_coder.jenkins_operations.console_log import status_labels
from mcp_coder.jenkins_operations.label_mismatch import MismatchResult
from mcp_coder.mcp_workspace_github import IssueData

from ..assess.jenkins_mismatch import LAUNCH_BOT_OFF
from ..assess.whose_turn import WhoseTurn
from ..labels import LabelCatalogue

_PR_REASONS = {
    "no_open_pr": "no open PR",
    "lookup_ambiguous": "PR lookup ambiguous",
}


def issue_status(issue: IssueData) -> tuple[str, ...]:
    """Return the issue's status labels, in issue order."""
    return tuple(status_labels(list(issue["labels"])))


def label_text(labels: Sequence[str]) -> str:
    """Return ``label: <l1>,<l2>``; ``label: none`` without a status label."""
    return f"label: {','.join(labels) or 'none'}"


def follow_up(labels: Sequence[str], catalogue: LabelCatalogue) -> bool:
    """Return whether one of the labels has ``bots_follow_up`` (``PR created``)."""
    return any(
        info is not None and info.bots_follow_up
        for info in (catalogue.status(label) for label in labels)
    )


def label_result(cell: WhoseTurn) -> tuple[str, str] | None:
    """Return ``(result name, detail)`` of a cell; ``None`` for ``keep_watching``."""
    if cell.kind == "keep_watching":
        return None
    if cell.kind == "done":
        return "done", cell.labels[0] if cell.labels else "none"
    detail = ",".join(cell.labels) or "none"
    if cell.ignore:
        detail += f" ({','.join(cell.ignore)})"
    if cell.pr_reason is not None:
        detail += f" ({_PR_REASONS[cell.pr_reason]})"
    return "your-turn", detail


def waiting_text(mismatch: MismatchResult, launch_bot_on: bool) -> str:
    """Return ``<reason>[; Launch bot off: dispatch only by the scheduled job]``.

    ``mismatch.reason`` of the ``waiting`` rule starts with ``waiting: ``.
    """
    if launch_bot_on:
        return mismatch.reason
    return f"{mismatch.reason}; {LAUNCH_BOT_OFF}"


def waiting_cause(text: str) -> str:
    """Return the ``waiting:`` text without numbers: a count change alone is no new cause."""
    return re.sub(r"\d+", "", text)


def waiting_line(text: str, since: datetime | None) -> str:
    """Return ``<text>; waiting since HH:MM`` (local time); ``text`` without a start."""
    if since is None:
        return text
    return f"{text}; waiting since {since.astimezone():%H:%M}"


def is_failure(label: str, catalogue: LabelCatalogue) -> bool:
    """Return whether ``labels.json`` marks the status label ``failure: true``."""
    info = catalogue.status(label)
    return info is not None and info.failure


def failure_label(issue: IssueData, catalogue: LabelCatalogue) -> str | None:
    """Return the open issue's single status label when it is a failure label."""
    status = issue_status(issue)
    if issue["state"] != "open" or len(status) != 1:
        return None
    return status[0] if is_failure(status[0], catalogue) else None


def label_commands(label: str, catalogue: LabelCatalogue) -> str | None:
    """Return the ``next:`` commands of one status label; ``None`` without."""
    info = catalogue.status(label)
    if info is None or not info.commands:
        return None
    return ", ".join(info.commands)


def next_commands(cell: WhoseTurn, catalogue: LabelCatalogue) -> str | None:
    """Return the ``next:`` commands of a ``your_turn`` cell; ``None`` without.

    Only for exactly one status label, no ignore label and no PR reason, and
    only when ``labels.json`` lists ``vscodeclaude.commands`` for it.
    """
    if (
        cell.kind != "your_turn"
        or len(cell.labels) != 1
        or cell.ignore
        or cell.pr_reason is not None
    ):
        return None
    return label_commands(cell.labels[0], catalogue)
