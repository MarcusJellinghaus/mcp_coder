"""``whose_turn`` contributor: the watch's label rule as a typed cell.

The rule matches the old watcher's ``decide``: an ignore label or an open
blocker, several or no status labels, an unknown label and a human-action
label are the human's turn; a bot pickup / busy label and a ``bots_follow_up``
label keep the watch going; a merged label is done. A ``bots_follow_up``
label (status-10) with a PR fact but no open PR, or with an ambiguous branch
lookup, is the human's turn.

Reads the cached GitHub labels, never the pending log label nor
``draft.status`` (an ``ignore_status`` label empties that), so a label result
waits for an issue read. Runs on context rows; sessions and assignment do not
change the cell.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from mcp_coder.jenkins_operations.console_log import status_labels
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker, ignore_reasons
from mcp_coder.workflows.pr_health.assess import PrHealth

from ..labels import LabelCatalogue
from ..model import AssessContext, CellKey, RowFacts
from ..sources.pr_health import PR
from .base import RowDraft

WhoseTurnKind = Literal["your_turn", "keep_watching", "done"]
PrReason = Literal["no_open_pr", "lookup_ambiguous"]


@dataclass(frozen=True)
class WhoseTurn:
    """Who acts next on an issue, by its cached labels.

    ``labels`` are the issue's status labels in issue order; for ``done`` the
    merged label alone. ``ignore`` are the ignore labels as written, then
    ``blocked by dependency``. ``pr_reason`` is set only for a
    ``bots_follow_up`` label whose PR fact shows no usable open PR.
    """

    kind: WhoseTurnKind
    labels: tuple[str, ...]
    ignore: tuple[str, ...] = ()
    pr_reason: PrReason | None = None


WHOSE_TURN: CellKey[WhoseTurn] = CellKey("whose_turn")

_KEEP_WATCHING = frozenset({"bot_pickup", "bot_busy"})


def whose_turn(
    labels: Sequence[str],
    ignore: Sequence[str],
    catalogue: LabelCatalogue,
    pr: PrHealth | None,
) -> WhoseTurn:
    """Apply the label rule to an open issue.

    Args:
        labels: The issue's status labels, in issue order
        ignore: The issue's ignore reasons (``ignore_reasons``)
        catalogue: The workflow labels
        pr: The issue's ``PrHealth``; ``None`` without a PR fact

    Returns:
        The decision; order: ignore, merged, not exactly one label, unknown
        label, follow-up PR checks, category
    """
    status = tuple(labels)
    if ignore:
        return WhoseTurn("your_turn", status, tuple(ignore))
    for label in status:
        info = catalogue.status(label)
        if info is not None and info.internal_id == "merged":
            return WhoseTurn("done", (label,))
    if len(status) != 1:
        return WhoseTurn("your_turn", status)
    info = catalogue.status(status[0])
    if info is None:
        return WhoseTurn("your_turn", status)
    if info.bots_follow_up and pr is not None:
        if pr.branch_status == "ambiguous":
            return WhoseTurn("your_turn", status, pr_reason="lookup_ambiguous")
        if pr.pr_number is None:
            return WhoseTurn("your_turn", status, pr_reason="no_open_pr")
    if info.category in _KEEP_WATCHING or info.bots_follow_up:
        return WhoseTurn("keep_watching", status)
    return WhoseTurn("your_turn", status)


class WhoseTurnContributor:
    """Sets ``WHOSE_TURN`` from the cached issue's labels and the PR fact."""

    name = "whose_turn"
    order = 160

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Decide the cell; context rows included."""
        issue = facts.issue.value
        if issue is None:
            return
        names = list(issue["labels"])
        ignore = ignore_reasons(
            names, has_open_blocker(issue), ctx.labels.ignore_labels
        )
        fact = facts.get(PR)
        pr = fact.value if fact is not None else None
        draft.set_cell(
            WHOSE_TURN, whose_turn(status_labels(names), ignore, ctx.labels, pr)
        )
