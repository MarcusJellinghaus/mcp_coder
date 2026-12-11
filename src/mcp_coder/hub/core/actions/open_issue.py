"""Row action ``open_issue``: open the row's GitHub issue in the browser."""

from __future__ import annotations

import webbrowser

from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext


def _issue_row(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is an issue row; ``run`` guards a missing row."""
    del repo, snapshot
    return row is None or row.kind == "issue"


def _open(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Open the issue url in the default browser.

    Returns:
        ``ActionResult(ok=True)``, or a not-ok result when there is no row
        or no browser could be opened.
    """
    del ctx
    if row is None:
        return ActionResult(ok=False, message="issue not listed")
    if not webbrowser.open(row.url):
        return ActionResult(ok=False, message=f"could not open {row.url}")
    return ActionResult(ok=True)


OPEN_ISSUE = Action(
    id="open_issue",
    label="Open issue",
    order=110,
    scope="row",
    applies=_issue_row,
    run=_open,
)
