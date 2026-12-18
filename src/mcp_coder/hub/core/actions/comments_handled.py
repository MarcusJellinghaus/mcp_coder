"""Mark comments handled: the handled watermark of a PR row.

``mark_comments_handled`` is a row action, menu only, on every PR row. A row
action's ``run`` cannot write settings (``ActionContext.settings`` is a
frozen snapshot), so ``run`` is a no-op and the UI handler stores the
watermark on an ok result. It still takes the row's slot, so it is turned
down while the row is busy. Nothing is written to GitHub; the watermark takes
effect on the next ``pr_health`` run.
"""

from __future__ import annotations

from ..model import HubSnapshot, RepoName, RowView
from .base import Action
from .menu import _no_op


def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row is a PR row (a PR without an issue row)."""
    del repo, snapshot
    return row is not None and row.kind == "pr"


MARK_COMMENTS_HANDLED = Action(
    id="mark_comments_handled",
    label="Mark comments handled",
    order=135,
    scope="row",
    applies=_applies,
    run=_no_op,
)
