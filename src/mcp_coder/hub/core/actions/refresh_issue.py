"""Refresh row actions: ``refresh_issue`` (R-71, via MW1) and ``refresh_pr``.

An issue the ``pr_health`` source assesses also gets its PR re-checked:
the result carries a force mark for that source, which bypasses its caches.
A listed issue row is always displayed, so any open, non-parent issue row
qualifies, whatever selector listed it.

``refresh_pr`` reads nothing itself: on a PR row it only forces and refreshes
the ``pr_health`` source for the row's key, which re-reads that PR with its
cached results bypassed.
"""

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
from ..sources.pr_health import SOURCE_NAME as PR_HEALTH
from ..sources.pr_health import is_assessed
from .base import Action, ActionContext


def _issue_row(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row is an issue row; ``run`` guards a missing row."""
    del repo, snapshot
    return row is None or row.kind == "issue"


def _refresh(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Re-read the row's issue from GitHub; re-check its PR when assessed.

    The cache file is the one the ``issue_cache`` source reads, so the
    identifier is built from the repo's full name. When the ``pr_health``
    source assesses the re-read issue (same rule as the source; the row is
    listed, so it is among the displayed keys), the result
    marks the key for that source and requests its run, so the PR is
    re-checked with cached results bypassed. Exceptions (rate limit,
    ``ValueError``, any other) propagate to the engine's ``_run_action``,
    which logs them and turns them into a not-ok result.

    Returns:
        The refreshed issue fact plus a memory update stamping
        ``refreshed_at`` (and, for an assessed issue, the ``pr_health`` force
        mark and refresh request); a removal when the issue is gone or
        transferred; or a not-ok result when there is no row or its repo is
        not configured.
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
    result = ActionResult(
        ok=True,
        issues={row.key: Fact(data, read_at)},
        memory={row.key: lambda m: dataclasses.replace(m, refreshed_at=read_at)},
    )
    displayed = frozenset({row.key})
    if not is_assessed(row.key, data, displayed, ctx.snapshot.links.is_parent):
        return result
    return dataclasses.replace(
        result,
        force={PR_HEALTH: frozenset({row.key})},
        refresh={PR_HEALTH: False},
    )


REFRESH_ISSUE = Action(
    id="refresh_issue",
    label="Refresh issue",
    order=120,
    scope="row",
    applies=_issue_row,
    run=_refresh,
    busy_label="refreshing…",
)


def _pr_row(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row is a PR row; ``run`` guards a missing row."""
    del repo, snapshot
    return row is None or row.kind == "pr"


def _refresh_pr(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Force a ``pr_health`` re-check of the row's PR, cached results bypassed.

    No GitHub call here: the ``pr_health`` source re-reads a forced PR row
    with its PR cache bypassed, and forced keys skip its throttle.

    Returns:
        The ``pr_health`` force mark and refresh request for the row's key, or
        a not-ok result when there is no PR row.
    """
    del ctx
    if row is None or row.kind != "pr":
        return ActionResult(ok=False, message="PR not listed")
    return ActionResult(
        ok=True,
        force={PR_HEALTH: frozenset({row.key})},
        refresh={PR_HEALTH: False},
    )


REFRESH_PR = Action(
    id="refresh_pr",
    label="Refresh PR",
    order=121,
    scope="row",
    applies=_pr_row,
    run=_refresh_pr,
    busy_label="refreshing…",
)
