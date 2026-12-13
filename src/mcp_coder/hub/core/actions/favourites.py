"""Star actions: the list of issues and PRs starred on this machine.

``add_favourite`` (Star) / ``remove_favourite`` (Unstar) are row actions,
menu only. A row action's ``run`` cannot write settings
(``ActionContext.settings`` is a frozen snapshot), so ``run`` is a no-op and
the UI handler calls ``engine.set_local_favourite`` on an ok result. Both
still take the row's slot, so they are turned down while the row is busy.

``add_favourite_dialog`` (View → Star an issue…) is global: it hands the
dialog the shown repos; the dialog does the lookup and the write.
Nothing is written to GitHub.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import HubSnapshot, RepoName, RowView
from ..repos import RepoRef
from ..results import ActionResult
from ..rows.favourites import is_local_favourite
from .base import Action, ActionContext
from .menu import _always, _no_op


@dataclass(frozen=True)
class AddFavouritePayload:
    """What the Star an issue… dialog offers: the shown repos, registry order."""

    repos: tuple[RepoRef, ...]


def _applies_add(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row's open issue or PR is not starred yet.

    A pinned row can be starred too. A PR row lists an open PR, so only the
    starred check applies.
    """
    del repo
    if row is None:
        return False
    if row.kind == "pr":
        return not is_local_favourite(row)
    issue = snapshot.issues.get(row.key)
    return (
        issue is not None and issue["state"] == "open" and not is_local_favourite(row)
    )


def _applies_remove(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is starred; a pinned label stays on the issue."""
    del repo, snapshot
    return row is not None and is_local_favourite(row)


ADD_FAVOURITE = Action(
    id="add_favourite",
    label="Star",
    order=130,
    scope="row",
    applies=_applies_add,
    run=_no_op,
)

REMOVE_FAVOURITE = Action(
    id="remove_favourite",
    label="Unstar",
    order=130,
    scope="row",
    applies=_applies_remove,
    run=_no_op,
)


def _add_favourite_dialog(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the Star an issue… dialog's input; changes nothing.

    Returns:
        An ok result whose payload is an ``AddFavouritePayload``.
    """
    del row
    repos = tuple(
        ref for ref in ctx.registry.refs if ctx.settings.get(f"repos.{ref.name}.show")
    )
    return ActionResult(ok=True, payload=AddFavouritePayload(repos=repos))


ADD_FAVOURITE_DIALOG = Action(
    id="add_favourite_dialog",
    label="Star an issue…",
    order=60,
    scope="global",
    applies=_always,
    run=_add_favourite_dialog,
)
