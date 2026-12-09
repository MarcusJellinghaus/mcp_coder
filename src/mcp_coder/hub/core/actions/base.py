"""Actions: row, global and repo commands run on the action pool."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from ..model import HubSnapshot, RepoName, RowView
from ..options import HubOptions
from ..repos import RepoRegistry
from ..results import ActionResult
from ..settings import Settings

ActionScope = Literal["row", "global", "repo"]


@dataclass(frozen=True)
class ActionContext:
    """What one action run gets; ``repo`` is the target of a ``repo`` action."""

    options: HubOptions
    settings: Settings
    registry: RepoRegistry
    snapshot: HubSnapshot
    repo: RepoName | None


@dataclass(frozen=True)
class Action:  # pylint: disable=too-many-instance-attributes
    """One command; ``busy_label`` marks the row while it runs (``None`` = no marker)."""

    id: str
    label: str
    order: int
    scope: ActionScope
    applies: Callable[[RowView | None, RepoName | None, HubSnapshot], bool]
    run: Callable[[ActionContext, RowView | None], ActionResult]
    inline: bool = False
    confirm: Callable[[RowView | None], str | None] | None = None
    busy_label: str | None = None
    long_running: bool = False
    """Runs on the separate long-running pool (sessions, launches)."""


def applicable_actions(
    actions: Sequence[Action],
    *,
    row: RowView | None,
    repo: RepoName | None,
    snapshot: HubSnapshot,
    scope: ActionScope,
) -> list[Action]:
    """Return the actions of ``scope`` that apply, in registry order.

    ``applies`` receives the target repo only for ``repo`` actions; row and
    global actions get ``None``.

    Returns:
        The applying actions; a front end builds its context menu from them.
    """
    target = repo if scope == "repo" else None
    return [
        action
        for action in actions
        if action.scope == scope and action.applies(row, target, snapshot)
    ]


def inline_action(
    actions: Sequence[Action], row: RowView, snapshot: HubSnapshot
) -> Action | None:
    """Return the applicable inline row action with the lowest ``order``."""
    candidates = [
        action
        for action in applicable_actions(
            actions, row=row, repo=None, snapshot=snapshot, scope="row"
        )
        if action.inline
    ]
    return min(candidates, key=lambda action: action.order, default=None)
