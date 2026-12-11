"""Row action ``history``: status changes and Jenkins builds of one issue."""

from __future__ import annotations

from .. import history
from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext


def _issue_row(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is an issue row; ``run`` guards a missing row."""
    del repo, snapshot
    return row is None or row.kind == "issue"


def _history(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Load the row's issue history from GitHub and Jenkins.

    Nothing is merged into the snapshot or cached; the front end shows the
    payload. A failing part is reported inside the payload, so the result
    stays ok even when both parts failed.

    Returns:
        An ok result carrying the ``HistoryPayload``, or a not-ok result when
        there is no row.
    """
    if row is None:
        return ActionResult(ok=False, message="issue not listed")
    payload = history.load_history(
        ctx.registry, row.repo_name, row.key, ctx.snapshot.paused_until
    )
    return ActionResult(ok=True, payload=payload)


HISTORY = Action(
    id="history",
    label="History",
    order=130,
    scope="row",
    applies=_issue_row,
    run=_history,
    busy_label="loading history…",
)
