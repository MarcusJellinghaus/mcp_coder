"""Row actions ``add_favourite`` / ``remove_favourite``: the local favourites list.

Menu only. A row action's ``run`` cannot write settings
(``ActionContext.settings`` is a frozen snapshot), so ``run`` is a no-op and
the UI handler calls ``engine.set_local_favourite`` on an ok result. Both
still take the row's slot, so they are turned down while the row is busy.
Nothing is written to GitHub.
"""

from __future__ import annotations

from ..model import HubSnapshot, RepoName, RowView
from ..rows.favourites import is_favourite, is_local_favourite
from .base import Action
from .menu import _no_op


def _applies_add(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row's open issue is no favourite of either kind yet."""
    del repo
    if row is None:
        return False
    issue = snapshot.issues.get(row.key)
    return issue is not None and issue["state"] == "open" and not is_favourite(row)


def _applies_remove(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is a local favourite; a label favourite stays one."""
    del repo, snapshot
    return row is not None and is_local_favourite(row)


ADD_FAVOURITE = Action(
    id="add_favourite",
    label="Add to favourites",
    order=130,
    scope="row",
    applies=_applies_add,
    run=_no_op,
)

REMOVE_FAVOURITE = Action(
    id="remove_favourite",
    label="Remove from favourites",
    order=130,
    scope="row",
    applies=_applies_remove,
    run=_no_op,
)
