"""Global actions behind the Settings menu entries.

``repos`` has no side effects: it hands the repo settings dialog what only
the core action context has (every configured repo, hidden ones too, and
``--no-launch``). ``open_config`` is a no-op here: opening a file is a
desktop matter, done by its UI handler.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext


@dataclass(frozen=True)
class ReposPayload:
    """What the repo settings dialog shows; ``repos`` lists shown and hidden repos."""

    repos: tuple[RepoName, ...]
    no_launch: bool
    snapshot: HubSnapshot


def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return ``True``: a menu action always applies."""
    del row, repo, snapshot
    return True


def _repos(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the repo dialog's input; changes nothing.

    Returns:
        An ok result whose payload is a ``ReposPayload``.
    """
    del row
    payload = ReposPayload(
        repos=tuple(ref.name for ref in ctx.registry.refs),
        no_launch=ctx.options.no_launch,
        snapshot=ctx.snapshot,
    )
    return ActionResult(ok=True, payload=payload)


def _no_op(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return an ok result; the UI handler of the action does the work.

    Returns:
        ``ActionResult(ok=True)``.
    """
    del ctx, row
    return ActionResult(ok=True)


REPOS = Action(
    id="repos",
    label="Repos…",
    order=30,
    scope="global",
    applies=_always,
    run=_repos,
)

OPEN_CONFIG = Action(
    id="open_config",
    label="Open config",
    order=40,
    scope="global",
    applies=_always,
    run=_no_op,
)
