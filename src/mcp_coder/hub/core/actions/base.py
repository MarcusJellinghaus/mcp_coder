"""Actions: row, global and repo commands run on the action pool."""

from __future__ import annotations

from collections.abc import Callable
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
