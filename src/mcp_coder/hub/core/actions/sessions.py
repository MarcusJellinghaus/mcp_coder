"""Session row actions: force-delete the session folder.

Each reads the row's ``SESSION_CELL``: ``applies`` / ``confirm`` are cell reads,
so every open / delete rule lives in the ``interactive_session`` contributor.
The delete re-assesses under the shared session locks, because the cell's
verdict can be one sessions poll old.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from types import MappingProxyType

from mcp_coder.workflows.vscodeclaude.assessment import build_assessments
from mcp_coder.workflows.vscodeclaude.cleanup import delete_session_folder
from mcp_coder.workflows.vscodeclaude.config import load_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions_strict

from ..assess.interactive_session import SESSION_CELL, SessionCell
from ..interactive import session_change_locks, snapshot_cache
from ..model import HubSnapshot, RepoName, RowView
from ..results import ActionResult
from .base import Action, ActionContext

_REFRESH_SESSIONS: Mapping[str, bool] = MappingProxyType({"sessions": False})
"""Refresh the sessions source at once (no full refresh) after a delete attempt."""


def _cell(row: RowView | None) -> SessionCell | None:
    """Return the row's ``SESSION_CELL``; ``None`` for no row / no cell."""
    if row is None:
        return None
    return row.cells.get(SESSION_CELL)


def _delete_applies(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row's session cell allows a force-delete."""
    del repo, snapshot
    cell = _cell(row)
    return cell is not None and cell.can_delete


def _delete_confirm(row: RowView | None) -> str | None:
    """Return the confirm text: folder and git status; reads the cell only.

    Returns:
        The question with folder and git status, plus a data-loss warning for
        a dirty folder; ``None`` without a session cell.
    """
    cell = _cell(row)
    if cell is None:
        return None
    lines = ["Delete session folder?", f"{cell.folder}", f"Git: {cell.git}"]
    if cell.git == "Dirty":
        lines.append("Uncommitted changes will be lost.")
    return "\n".join(lines)


def _delete_run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Re-assess the row's session and delete its folder when it is still inactive.

    Holds ``session_change_locks()`` for the whole run, so it waits for a
    running launch cycle. A rate limit of the re-assessment propagates to the
    engine.

    Returns:
        ``ok=True`` once the folder and session record are gone; ``ok=False``
        when there is no session, it is active again, or the folder is locked
        and queued in ``.to_be_deleted``.
    """
    cell = _cell(row)
    if cell is None or cell.folder is None:
        return ActionResult(ok=False, message="no session")
    folder = cell.folder
    with session_change_locks():
        session = next(
            (s for s in load_sessions_strict()["sessions"] if s["folder"] == folder),
            None,
        )
        if session is None:
            return ActionResult(
                ok=False,
                message="session no longer exists",
                refresh=_REFRESH_SESSIONS,
            )
        assessments = build_assessments(
            [session],
            snapshot_cache(ctx.snapshot, ctx.registry, [session]),
            fetch_missing=False,
            decision_log_level=logging.DEBUG,
        )
        if assessments[session["folder"]].verdict.active:
            return ActionResult(
                ok=False,
                message="session is active again — not deleted",
                refresh=_REFRESH_SESSIONS,
            )
        deleted = delete_session_folder(
            session, load_vscodeclaude_config()["workspace_base"]
        )
    message = (
        f"deleted {folder}"
        if deleted
        else f"{folder} is locked — queued in .to_be_deleted for retry"
    )
    return ActionResult(ok=deleted, message=message, refresh=_REFRESH_SESSIONS)


DELETE_SESSION_FOLDER = Action(
    id="delete_session_folder",
    label="Force-delete session folder",
    order=110,
    scope="row",
    applies=_delete_applies,
    run=_delete_run,
    confirm=_delete_confirm,
    busy_label="deleting…",
    long_running=True,
)
