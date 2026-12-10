"""Actions ``dismiss_merged`` (one row) and ``clear_merged`` (all rows) for kept rows.

Both reset ``RowMemory.seen_active_open``, so the ``kept_merged`` selector
stops picking the issue on the next publish. Dismiss applies only to rows kept
by ``kept_merged``: never to open issues, and never to closed session rows
(``active`` still picks them), which stay so the session cleanup is not missed.
Nothing is persisted: a hub restart drops every kept row anyway.
"""

from __future__ import annotations

import dataclasses

from ..memory import RowMemory
from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from ..rows.merged import is_kept_merged
from .base import Action, ActionContext


def _forget(memory: RowMemory) -> RowMemory:
    """Reset ``seen_active_open``: the ``kept_merged`` selector stops picking the issue.

    Returns:
        The memory with ``seen_active_open`` cleared and every other field kept.
    """
    return dataclasses.replace(memory, seen_active_open=False)


def _applies_dismiss(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is kept only because it was merged during this run."""
    del repo, snapshot
    return row is not None and is_kept_merged(row)


def _dismiss(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return one memory update for the row.

    Returns:
        An ok result resetting the row's marker; a failed result for any row
        that is not kept.
    """
    del ctx
    if row is None or not is_kept_merged(row):
        return ActionResult(ok=False, message="not a merged row")
    return ActionResult(ok=True, memory={row.key: _forget})


def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return ``True``: menu actions run without an ``applies`` check."""
    del row, repo, snapshot
    return True


def _clear(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return one memory update per kept row in ``ctx.snapshot.scope_rows``.

    Returns:
        An ok result; without kept rows it has no updates and says so.
    """
    del row
    keys = [r.key for r in ctx.snapshot.scope_rows if is_kept_merged(r)]
    if not keys:
        return ActionResult(ok=True, message="no merged rows")
    return ActionResult(
        ok=True,
        message=f"cleared {len(keys)} merged row(s)",
        memory=dict.fromkeys(keys, _forget),
    )


DISMISS_MERGED = Action(
    id="dismiss_merged",
    label="Dismiss merged/closed issue",
    order=128,
    scope="row",
    applies=_applies_dismiss,
    run=_dismiss,
)
CLEAR_MERGED = Action(
    id="clear_merged",
    label="Clear merged rows",
    order=25,
    scope="global",
    applies=_always,
    run=_clear,
)
