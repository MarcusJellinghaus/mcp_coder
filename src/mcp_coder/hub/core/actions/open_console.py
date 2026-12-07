"""Row action ``open_console``: the row's Jenkins build console in the browser.

``webbrowser.open`` runs on the action worker and needs no Qt, so the action
has no UI handler.
"""

from __future__ import annotations

import webbrowser

from ..assess.jenkins_cell import JENKINS_CELL
from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext


def console_url(row: RowView | None) -> str | None:
    """Return ``<build url>console`` of the row's Jenkins cell.

    Returns:
        The console URL; ``None`` without a row, a Jenkins cell or a build URL.
    """
    cell = row.cells.get(JENKINS_CELL) if row is not None else None
    if cell is None or not cell.url:
        return None
    base = cell.url if cell.url.endswith("/") else cell.url + "/"
    return base + "console"


def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row shows a Jenkins build with a URL."""
    del repo, snapshot
    return console_url(row) is not None


def _open(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Open the console of the row's build in the default browser.

    Returns:
        ``ok`` when the browser accepted the URL; otherwise a message saying
        why nothing was opened.
    """
    del ctx
    url = console_url(row)
    if url is None:
        return ActionResult(ok=False, message="no Jenkins build")
    opened = webbrowser.open(url)
    return ActionResult(ok=opened, message="" if opened else f"could not open {url}")


OPEN_CONSOLE = Action(
    id="open_console",
    label="Open Jenkins console",
    order=60,
    scope="row",
    applies=_applies,
    run=_open,
)
