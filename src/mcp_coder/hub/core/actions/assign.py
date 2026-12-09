"""Row actions ``assign_me`` / ``unassign_me``: add or remove the current user.

Menu only. The write goes through ``IssueManager.edit_issue``; the issue is then
re-read into the shared issue cache, and the ``issue_cache`` refresh rebuilds
the launch preview and status rows from it, so the row shows its create texts
right after assigning. Assigning can start a VS Code session on the next
Launch interactive cycle, which the confirm says when that is likely.
Unassigning makes the issue's session ineligible, so the Launch interactive
cycle later removes a clean, inactive session folder.
"""

from __future__ import annotations

import dataclasses
import logging
from typing import cast

from mcp_coder.mcp_workspace_github import (
    IssueData,
    IssueManager,
    RepoIdentifier,
    refresh_issue_in_cache,
)

from ..assess.interactive_session import SESSION_CELL
from ..model import Fact, HubSnapshot, RepoName, RowView
from ..rate_budget import utc_now
from ..results import ActionResult
from ..sources.issue_cache import ME
from ..sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from .base import Action, ActionContext

logger = logging.getLogger(__name__)

ASSIGN_CONFIRM = "Assigning this issue may start a VS Code session."


def _me(snapshot: HubSnapshot) -> str | None:
    """Return the current user's login from the ``ME`` global fact."""
    fact = snapshot.global_facts.get(ME)
    return fact.value if fact is not None else None


def _editable(row: RowView | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row's open issue can have my assignment changed."""
    if row is None:
        return False
    issue = snapshot.issues.get(row.key)
    if issue is None or issue["state"] != "open" or not _me(snapshot):
        return False
    cell = row.cells.get(SESSION_CELL)
    return cell is not None and not cell.no_launch


def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row's open, unassigned issue can be assigned to me."""
    del repo
    return row is not None and row.assignment == "none" and _editable(row, snapshot)


def _applies_unassign(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether I can be removed from the row's open issue."""
    del repo
    return row is not None and row.assignment == "me" and _editable(row, snapshot)


def _confirm(row: RowView | None) -> str | None:
    """Return ``ASSIGN_CONFIRM`` when assigning may start a session.

    Returns:
        The text when Launch interactive runs for the repo, the status is
        session-eligible and the row is not held; else ``None``.
    """
    cell = row.cells.get(SESSION_CELL) if row is not None else None
    if (
        row is not None
        and cell is not None
        and cell.launch_interactive
        and row.status is not None
        and row.status.session_eligible
        and not row.held
    ):
        return ASSIGN_CONFIRM
    return None


def _edit_me(ctx: ActionContext, row: RowView | None, *, remove: bool) -> ActionResult:
    """Assign or unassign the current user and re-read the issue into the cache.

    Errors of the edit itself are logged and returned as a not-ok result.
    A failed cache re-read after a successful edit keeps ``ok=True``: the
    snapshot issue patched with the returned assignees is the fact, and no
    ``issue_cache`` refresh is requested.

    Returns:
        ``ok=True`` with the refreshed issue as replacement fact, a
        ``refreshed_at`` memory stamp and an ``issue_cache`` refresh; else
        ``ok=False`` with the reason and no facts.
    """
    verb = "unassign" if remove else "assign"
    if ctx.options.no_launch:
        return ActionResult(ok=False, message=f"{verb} disabled (--no-launch)")
    applies = _applies_unassign if remove else _applies
    me = _me(ctx.snapshot)
    ref = ctx.registry.by_name(row.repo_name) if row is not None else None
    issue = ctx.snapshot.issues.get(row.key) if row is not None else None
    if (
        row is None
        or ref is None
        or issue is None
        or not me
        or not applies(row, None, ctx.snapshot)
    ):
        return ActionResult(ok=False, message=f"nothing to {verb}")
    key = row.key
    number = key[1]
    read_at = utc_now()
    try:
        manager = IssueManager(repo_url=ref.repo_url)
        edited = (
            manager.edit_issue(number, remove_assignees=[me])
            if remove
            else manager.edit_issue(number, add_assignees=[me])
        )
        if edited["number"] == 0:
            return ActionResult(ok=False, message=f"{verb} failed — see hub.log")
        assigned = me.casefold() in {login.casefold() for login in edited["assignees"]}
        if assigned == remove:
            return ActionResult(ok=False, message=f"GitHub did not {verb} @{me}")
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Hub %s: issue #%d %s @%s failed: %s",
            verb,
            number,
            "from" if remove else "to",
            me,
            exc,
        )
        return ActionResult(ok=False, message=f"{verb} error: {exc}")
    if remove:
        logger.info("Hub unassign: @%s removed from issue #%d", me, number)
        message = f"unassigned @{me} from #{number}"
    else:
        logger.info("Hub assign: issue #%d assigned to @%s", number, me)
        message = f"assigned #{number} to @{me}"
    refresh: dict[str, bool] = {ISSUE_CACHE: False}
    try:
        data = refresh_issue_in_cache(
            RepoIdentifier.from_full_name(ref.full_name), manager, number
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Hub %s: cache refresh of issue #%d failed: %s", verb, number, exc
        )
        data = None
        message += f" — cache refresh failed: {exc}"
        # The disk cache still holds the pre-edit entry; re-reading it would
        # overwrite the patched fact.
        refresh = {}
    fact = (
        data
        if data is not None
        else cast(IssueData, {**issue, "assignees": edited["assignees"]})
    )
    return ActionResult(
        ok=True,
        message=message,
        refresh=refresh,
        issues={key: Fact(fact, read_at)},
        memory={key: lambda m: dataclasses.replace(m, refreshed_at=read_at)},
    )


def _run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Assign the row's issue to the current user.

    Returns:
        The result of ``_edit_me`` with ``remove=False``.
    """
    return _edit_me(ctx, row, remove=False)


def _run_unassign(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Remove the current user from the row's issue's assignees.

    Returns:
        The result of ``_edit_me`` with ``remove=True``.
    """
    return _edit_me(ctx, row, remove=True)


ASSIGN_ME = Action(
    id="assign_me",
    label="Assign to me",
    order=125,
    scope="row",
    applies=_applies,
    run=_run,
    confirm=_confirm,
    busy_label="assigning…",
)

UNASSIGN_ME = Action(
    id="unassign_me",
    label="Unassign me",
    order=125,
    scope="row",
    applies=_applies_unassign,
    run=_run_unassign,
    busy_label="unassigning…",
)
