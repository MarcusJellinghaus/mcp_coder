"""Global actions ``refresh`` and ``full_refresh`` of the issue cache.

``sessions`` follows ``issue_cache`` through ``after=``, so it is not listed.
"""

from __future__ import annotations

from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from ..sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from .base import Action, ActionContext


def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return ``True``: a refresh always applies."""
    del row, repo, snapshot
    return True


def _refresh(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Request an incremental ``issue_cache`` refresh.

    Returns:
        An ok result whose ``refresh`` is ``{"issue_cache": False}``.
    """
    del ctx, row
    return ActionResult(ok=True, refresh={ISSUE_CACHE: False})


def _full(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Request a full ``issue_cache`` refresh.

    Returns:
        An ok result whose ``refresh`` is ``{"issue_cache": True}``.
    """
    del ctx, row
    return ActionResult(ok=True, refresh={ISSUE_CACHE: True})


REFRESH = Action(
    id="refresh",
    label="Refresh",
    order=10,
    scope="global",
    applies=_always,
    run=_refresh,
)
FULL_REFRESH = Action(
    id="full_refresh",
    label="Full refresh",
    order=20,
    scope="global",
    applies=_always,
    run=_full,
)
