"""Row action ``refresh_issue``: quick refresh of one issue (R-71) via MW1."""

from __future__ import annotations

import dataclasses

from mcp_coder.mcp_workspace_github import (
    IssueManager,
    RepoIdentifier,
    refresh_issue_in_cache,
)

from ..model import Fact, HubSnapshot, RepoName, RowView
from ..rate_budget import utc_now
from ..results import ActionResult
from .base import Action, ActionContext


def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return ``True``: every row can be refreshed; ``run`` guards the rest."""
    del row, repo, snapshot
    return True


def _refresh(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Re-read the row's issue from GitHub into the shared issue cache.

    The cache file is the one the ``issue_cache`` source reads, so the
    identifier is built from the repo's full name. Exceptions (rate limit,
    ``ValueError``, any other) propagate to the engine's ``_run_action``,
    which logs them and turns them into a not-ok result.

    Returns:
        The refreshed issue fact plus a memory update stamping
        ``refreshed_at``; a removal when the issue is gone or transferred;
        or a not-ok result when there is no row or its repo is not configured.
    """
    if row is None:
        return ActionResult(ok=False, message="issue not listed")
    ref = ctx.registry.by_name(row.repo_name)
    if ref is None:
        return ActionResult(ok=False, message=f"repo {row.repo_name} not configured")
    read_at = utc_now()
    data = refresh_issue_in_cache(
        RepoIdentifier.from_full_name(ref.full_name),
        IssueManager(repo_url=ref.repo_url),
        row.key[1],
    )
    if data is None:
        return ActionResult(ok=True, removed_issues=frozenset({row.key}))
    return ActionResult(
        ok=True,
        issues={row.key: Fact(data, read_at)},
        memory={row.key: lambda m: dataclasses.replace(m, refreshed_at=read_at)},
    )


REFRESH_ISSUE = Action(
    id="refresh_issue",
    label="Refresh issue",
    order=120,
    scope="row",
    applies=_always,
    run=_refresh,
    busy_label="refreshing…",
)
