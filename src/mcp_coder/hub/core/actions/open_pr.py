"""Row action ``open_pr``: open the row's pull request in the browser.

Applies only when the ``PR_CELL`` of the row has a PR number: an open PR, or
the remembered PR of a merged row. Rows whose cell carries flags only ("CI
failing", "merged" without a remembered PR) have nothing to open.
"""

from __future__ import annotations

import webbrowser

from ..assess.pr_cell import PR_CELL
from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext


def _pr_url(row: RowView | None) -> str | None:
    """Return ``PR_CELL.url`` when the row's PR cell has a number, else ``None``."""
    if row is None:
        return None
    cell = row.cells.get(PR_CELL)
    if cell is None or cell.number is None:
        return None
    return cell.url


def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row has a PR number: open, or remembered for a merged row."""
    del repo, snapshot
    return _pr_url(row) is not None


def _open(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Open the PR url in the default browser.

    Returns:
        ``ActionResult(ok=True)``, or a not-ok result when the row has no PR
        or no browser could be opened.
    """
    del ctx
    url = _pr_url(row)
    if url is None:
        return ActionResult(ok=False, message="no PR")
    if not webbrowser.open(url):
        return ActionResult(ok=False, message=f"could not open {url}")
    return ActionResult(ok=True)


OPEN_PR = Action(
    id="open_pr",
    label="Open PR",
    order=100,
    scope="row",
    applies=_applies,
    run=_open,
)
