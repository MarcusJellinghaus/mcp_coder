"""Row action ``update_branch``: merge the base into a PR that is behind it.

Offered on status-10 issue rows whose PR is behind its base and has no
escalation target, and on same-repo PR rows not authored by
``dependabot[bot]`` (dependabot has its own rebase command). ``run`` calls
GitHub's REST update-branch at the PR's known head SHA, so a branch that moved
since the last ``pr_health`` read is refused rather than updated blindly.

GitHub's "update with rebase" is not offered: it force-rewrites the branch and
breaks every checkout of it. No dispatch lock is taken, as no label is written.
Errors the manager does not map to an outcome (authentication, permission,
rate limits) propagate to the action runner, which reports them.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from types import MappingProxyType

from mcp_coder.mcp_workspace_github import PullRequestManager, UpdateBranchResult

from ..assess.interactive_session import SESSION_CELL
from ..assess.pr_cell import PR_CELL, PR_NO_LAUNCH, PR_SAME_REPO
from ..model import HubSnapshot, RepoName, RowView
from ..pr_rows import PR_AUTHOR
from ..results import ActionResult
from ..sources.pr_health import SOURCE_NAME
from .base import Action, ActionContext
from .dependabot import DEPENDABOT_LOGIN

logger = logging.getLogger(__name__)

ERROR_MESSAGE = "Branch update failed — see hub.log"
"""Status-bar text when the update request failed without GitHub's verdict."""

_REFRESH_PR_HEALTH: Mapping[str, bool] = MappingProxyType({SOURCE_NAME: False})
"""Refresh the PR health at once after GitHub accepted or refused the update."""


def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row's PR is behind its base and may be updated now."""
    del repo, snapshot
    if row is None:
        return False
    cell = row.cells.get(PR_CELL)
    if (
        cell is None
        or cell.mergeable_state != "behind"
        or not cell.number
        or not cell.head_sha
        or SOURCE_NAME in row.stale
    ):
        return False
    if row.kind == "issue":
        if row.status is None or row.status.internal_id != "pr_created":
            return False
        if row.held or cell.escalation_target is not None:
            return False
        session = row.cells.get(SESSION_CELL)
        return session is not None and not session.no_launch
    author = row.cells.get(PR_AUTHOR) or ""
    return (
        row.cells.get(PR_SAME_REPO) is True
        and row.cells.get(PR_NO_LAUNCH) is False
        and author.casefold() != DEPENDABOT_LOGIN
    )


def _confirm(row: RowView | None) -> str | None:
    """Return the confirm text naming the base branch and the PR.

    Returns:
        ``"Merge <base> into the branch of PR #N? CI runs again."``; ``None``
        without a PR cell.
    """
    cell = row.cells.get(PR_CELL) if row is not None else None
    if cell is None:
        return None
    base = cell.base_branch or "its base branch"
    return f"Merge {base} into the branch of PR #{cell.number}? CI runs again."


def _run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Ask GitHub to merge the base into the PR branch at its known head SHA.

    Returns:
        ``ok=True`` once GitHub accepted the update; ``ok=False`` with
        GitHub's message when it refused, or ``ERROR_MESSAGE`` on an error.
        Accepted and refused force a ``pr_health`` re-check of the row key.
    """
    if ctx.options.no_launch:
        return ActionResult(ok=False, message="update branch disabled (--no-launch)")
    cell = row.cells.get(PR_CELL) if row is not None else None
    ref = ctx.registry.by_full_name(row.key[0]) if row is not None else None
    if (
        row is None
        or cell is None
        or cell.number is None
        or cell.head_sha is None
        or ref is None
        or not _applies(row, None, ctx.snapshot)
    ):
        return ActionResult(ok=False, message="nothing to update")
    result: UpdateBranchResult = PullRequestManager(
        repo_url=ref.repo_url
    ).update_branch(cell.number, expected_head_sha=cell.head_sha)
    outcome = result["outcome"]
    level = logging.WARNING if outcome == "error" else logging.INFO
    logger.log(
        level,
        "Hub update branch: %s PR #%d at %s → %s (%s) %s",
        ref.full_name,
        cell.number,
        cell.head_sha,
        outcome,
        result["status"],
        result["message"],
    )
    if outcome == "error":
        return ActionResult(ok=False, message=ERROR_MESSAGE)
    accepted = outcome == "accepted"
    return ActionResult(
        ok=accepted,
        message=(
            f"Branch update started for PR #{cell.number}"
            if accepted
            else result["message"]
        ),
        refresh=_REFRESH_PR_HEALTH,
        force={SOURCE_NAME: frozenset({row.key})},
    )


UPDATE_BRANCH = Action(
    id="update_branch",
    label="Update branch (merge main in)",
    order=77,
    scope="row",
    applies=_applies,
    run=_run,
    confirm=_confirm,
    busy_label="updating branch…",
)
