"""Row actions ``open_pr`` and ``open_ci_run``: open a PR target in the browser.

``open_pr`` applies only when the ``PR_CELL`` of the row has a PR number: an
open PR, or the remembered PR of a merged row. Rows whose cell carries flags
only ("CI failing", "merged" without a remembered PR) have nothing to open.

``open_ci_run`` applies when the ``PR_CELL`` has the "CI failing" flag. An
open PR's cell (it has a ``head_sha``) opens the PR's ``/checks`` page; any
other cell opens ``PrCell.ci_run_url``, so a merged row's remembered PR never
stands in for the branch's own failing run.
"""

from __future__ import annotations

import webbrowser

from ..assess.pr_cell import CI_FAILING, PR_CELL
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


def _ci_run_url(row: RowView | None) -> str | None:
    """Return the CI target of a row whose PR cell has the ``CI failing`` flag, else ``None``."""
    if row is None:
        return None
    cell = row.cells.get(PR_CELL)
    if cell is None or not any(flag.text == CI_FAILING for flag in cell.flags):
        return None
    if cell.head_sha is not None and cell.url:
        return f"{cell.url}/checks"
    return cell.ci_run_url


def _open_url(url: str | None, missing: str) -> ActionResult:
    """Open ``url`` in the default browser.

    Returns:
        ``ActionResult(ok=True)``; not-ok with ``missing`` when ``url`` is
        ``None``, or with ``could not open <url>`` when no browser opened.
    """
    if url is None:
        return ActionResult(ok=False, message=missing)
    if not webbrowser.open(url):
        return ActionResult(ok=False, message=f"could not open {url}")
    return ActionResult(ok=True)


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
    return _open_url(_pr_url(row), "no PR")


def _ci_applies(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row's PR cell has failing CI with a known target."""
    del repo, snapshot
    return _ci_run_url(row) is not None


def _open_ci(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Open the failing CI run in the default browser.

    Returns:
        ``ActionResult(ok=True)``, or a not-ok result when the row has no
        failing CI target or no browser could be opened.
    """
    del ctx
    return _open_url(_ci_run_url(row), "no failing CI run")


OPEN_PR = Action(
    id="open_pr",
    label="Open PR",
    order=100,
    scope="row",
    applies=_applies,
    run=_open,
)

OPEN_CI_RUN = Action(
    id="open_ci_run",
    label="Open CI run",
    order=105,
    scope="row",
    applies=_ci_applies,
    run=_open_ci,
)
