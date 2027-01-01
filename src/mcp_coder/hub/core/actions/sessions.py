"""Session row actions: show, open or reopen a session, force-delete its folder.

Each reads the row's ``SESSION_CELL``: ``applies`` / ``confirm`` are cell reads,
so every show / open / delete rule lives in the ``interactive_session``
contributor. The delete re-assesses under the shared session locks, because the
cell's verdict can be one sessions poll old. The open holds ``SESSIONS_LOCK``
for the whole run: holding ``DETECTION_LOCK`` across git clone / setup would
stall the sessions source, so a reopen takes ``DETECTION_LOCK`` (nested, same
order as ``session_change_locks``) only around its re-assessment. Show takes no
lock: it only raises a window or opens an existing workspace file.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from mcp_coder.workflow_utils.issue_helpers import get_issue_status
from mcp_coder.workflows.vscodeclaude.assessment import (
    WindowAsker,
    build_assessments,
)
from mcp_coder.workflows.vscodeclaude.cleanup import delete_session_folder
from mcp_coder.workflows.vscodeclaude.config import load_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.detection import (
    bring_window_to_front,
    find_session_window,
)
from mcp_coder.workflows.vscodeclaude.eligible_launch import process_eligible_issues
from mcp_coder.workflows.vscodeclaude.intervention import run_intervention
from mcp_coder.workflows.vscodeclaude.macos_windows import Answer, forget, remember
from mcp_coder.workflows.vscodeclaude.session_launch import launch_vscode
from mcp_coder.workflows.vscodeclaude.session_reopen import (
    dirty_reopen_message,
    reopen_closed_session,
    reopen_copy,
)
from mcp_coder.workflows.vscodeclaude.sessions import load_sessions_strict
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    LaunchOutcome,
    VSCodeClaudeConfig,
    record_outcome,
)
from mcp_coder.workflows.vscodeclaude.workspace import get_workspace_file_path

from ..assess.hold import blocker_refs
from ..assess.interactive_session import SESSION_CELL, SessionCell
from ..cycles.launch_log import format_outcome
from ..cycles.launch_log import logger as launch_logger
from ..detection_lock import DETECTION_LOCK
from ..interactive import SESSIONS_LOCK, session_change_locks, snapshot_cache
from ..model import HubSnapshot, IssueKey, RepoName, RowView
from ..repos import RepoRef
from ..results import ActionResult
from .base import Action, ActionContext

_REFRESH_SESSIONS: Mapping[str, bool] = MappingProxyType({"sessions": False})
"""Refresh the sessions source at once (no full refresh) after an open / delete attempt."""

_OPEN_MODES: frozenset[str] = frozenset({"launch", "intervention"})
"""Open modes that start a new session (``OPEN_SESSION``)."""

_LOSS_TEXT: Mapping[DirtyReason, str] = MappingProxyType(
    {
        "uncommitted": "Uncommitted changes will be lost.",
        "unpushed": "Unpushed commits will be lost.",
        "stash": "Stashed changes will be lost.",
    }
)
"""Force-delete warning per dirty reason; same keys as ``DIRTY_REASON_TEXT``."""

INTERVENTION_CONFIRM = (
    "Start an intervention session (automation disabled) on the linked branch "
    "if any, else the default branch?"
)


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
        The question with folder and git status, plus a data-loss warning
        naming the dirty reason for a dirty folder; ``None`` without a
        session cell.
    """
    cell = _cell(row)
    if cell is None:
        return None
    lines = ["Delete session folder?", f"{cell.folder}", f"Git: {cell.git}"]
    if cell.git == "Dirty":
        lines.append(_LOSS_TEXT[cell.dirty_reason or "uncommitted"])
    return "\n".join(lines)


def _delete_run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Re-assess the row's session and delete its folder when it is still inactive.

    On macOS what is remembered about the window is dropped first and VS Code
    is asked anew, so a window closed just now doesn't block the delete. A
    window VS Code can't tell about doesn't block it either: the user confirmed
    the delete.

    Holds ``session_change_locks()`` for the whole run, so it waits for a
    running launch cycle. A rate limit of the re-assessment propagates to the
    engine.

    Returns:
        ``ok=True`` once the folder and session record are gone; ``ok=False``
        when there is no session, its window is open, it is active again, or
        the folder could not be deleted. A failed delete is queued in
        ``.to_be_deleted`` only where windows can be checked.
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
        forget(folder)
        assessments = build_assessments(
            [session],
            snapshot_cache(ctx.snapshot, ctx.registry, [session]),
            decision_log_level=logging.DEBUG,
            window_asker=WindowAsker(force=True),
        )
        assessment = assessments[session["folder"]]
        if assessment.verdict.active:
            reason = (
                "window is open"
                if assessment.signals.window_remembered
                else "session is active again"
            )
            return ActionResult(
                ok=False,
                message=f"{reason} — not deleted",
                refresh=_REFRESH_SESSIONS,
            )
        queue_on_failure = not assessment.signals.windows_uncheckable
        deleted = delete_session_folder(
            session,
            load_vscodeclaude_config()["workspace_base"],
            queue_on_failure=queue_on_failure,
        )
        if not deleted and assessment.signals.window_check is not None:
            remember(folder, Answer.FAILED)
    if deleted:
        message = f"deleted {folder}"
    elif queue_on_failure:
        message = f"{folder} is locked — queued in .to_be_deleted for retry"
    else:
        message = (
            f"could not delete {folder} — close what holds it, then Force-delete again"
        )
    return ActionResult(ok=deleted, message=message, refresh=_REFRESH_SESSIONS)


def _show_applies(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row has a live, active session to bring to front."""
    del repo, snapshot
    cell = _cell(row)
    return cell is not None and cell.open_mode == "show"


def _show_run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Bring the session's VS Code window to front, else open its workspace file.

    Takes no lock: the window search is uncached and opening a workspace file
    that VS Code already shows only focuses that window.

    Returns:
        ``ok=True`` once the window was raised or the workspace file opened.
    """
    del ctx
    cell = _cell(row)
    if row is None or cell is None or cell.open_mode != "show":
        return ActionResult(ok=False, message="nothing to show")
    repo_full_name, number = row.key
    hwnd = find_session_window(number, repo_full_name)
    if hwnd is not None and bring_window_to_front(hwnd):
        return ActionResult(
            ok=True, message=f"brought #{number} to front", refresh=_REFRESH_SESSIONS
        )
    if cell.folder is None:
        return ActionResult(ok=False, message="no session folder")
    config = load_vscodeclaude_config()
    launch_vscode(
        get_workspace_file_path(config["workspace_base"], Path(cell.folder).name)
    )
    return ActionResult(
        ok=True, message=f"opened {cell.folder}", refresh=_REFRESH_SESSIONS
    )


def _open_applies(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row's session cell starts a session (launch / intervention)."""
    del repo, snapshot
    cell = _cell(row)
    return cell is not None and cell.open_mode in _OPEN_MODES


def _reopen_applies(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the row's closed session can be reopened."""
    del repo, snapshot
    cell = _cell(row)
    return cell is not None and cell.open_mode == "reopen"


def _open_confirm(row: RowView | None) -> str | None:
    """Return the confirm text of Open session; reads the cell only.

    The reopen confirm is where the user learns that a dirty folder is opened
    as is: a successful run's message is never shown.

    Returns:
        The reopen question with folder and git status for a reopen,
        ``"N/max – start anyway?"`` for a launch at capacity,
        ``INTERVENTION_CONFIRM`` for an intervention, else ``None``.
    """
    cell = _cell(row)
    if cell is None or row is None:
        return None
    if cell.open_mode == "reopen":
        lines = [
            f"Reopen session for #{row.key[1]}?",
            f"Folder: {cell.folder} · Git: {cell.git} · "
            "VS Code and Claude will start in this folder.",
        ]
        if cell.git == "Dirty":
            lines.append(dirty_reopen_message(cell.dirty_reason))
        return "\n".join(lines)
    if cell.open_mode == "intervention":
        return INTERVENTION_CONFIRM
    capacity = cell.capacity
    if (
        cell.open_mode == "launch"
        and capacity is not None
        and capacity.current >= capacity.max_sessions
    ):
        return f"{capacity.current}/{capacity.max_sessions} – start anyway?"
    return None


def _open_launch(
    ctx: ActionContext, ref: RepoRef, key: IssueKey, config: VSCodeClaudeConfig
) -> tuple[bool, str, list[LaunchOutcome]]:
    """Start the issue's session through the cycle's own per-issue path.

    The issue comes from the snapshot, so nothing is fetched.

    Returns:
        Whether a session started, the status message and the outcomes.
    """
    number = key[1]
    issue = ctx.snapshot.issues.get(key)
    if issue is None:
        return False, f"#{number} is not cached — session not started", []
    outcomes: list[LaunchOutcome] = []
    process_eligible_issues(
        repo_name=ref.name,
        repo_config={"repo_url": ref.repo_url},
        vscodeclaude_config=config,
        max_sessions=1,
        current_count=0,
        all_cached_issues=[issue],
        outcomes=outcomes,
    )
    if any(outcome.kind == "started" for outcome in outcomes):
        return True, f"started session for #{number}", outcomes
    return False, f"#{number}: session not started — see hub.log", outcomes


def _open_intervention(
    ref: RepoRef, number: int, config: VSCodeClaudeConfig
) -> tuple[bool, str, list[LaunchOutcome]]:
    """Start an intervention session for the issue.

    Returns:
        Whether it started, the status message and the outcomes.
    """
    outcomes: list[LaunchOutcome] = []
    if run_intervention(ref.name, number, config) != 0:
        return False, f"#{number}: intervention not started — see hub.log", outcomes
    record_outcome(outcomes, ref.full_name, number, "started", "intervention")
    return True, f"started intervention session for #{number}", outcomes


def _open_reopen(ctx: ActionContext, folder: str, row: RowView) -> tuple[bool, str]:
    """Re-assess the stored session of ``folder`` and reopen it.

    Runs under ``SESSIONS_LOCK``; takes ``DETECTION_LOCK`` only around the
    re-assessment. The issue comes from the snapshot, so nothing is fetched;
    the row's blocker holds name the blockers in a refusal.

    Returns:
        Whether the session was reopened and the status message.
    """
    number = row.key[1]
    session = next(
        (s for s in load_sessions_strict()["sessions"] if s["folder"] == folder),
        None,
    )
    if session is None:
        return False, "session no longer exists"
    cache = snapshot_cache(ctx.snapshot, ctx.registry, [session])
    issue = cache.get(session["repo"], {}).get(number)
    copy = reopen_copy(session, get_issue_status(issue) if issue else None)
    with DETECTION_LOCK:
        assessment = build_assessments(
            [copy],
            cache,
            decision_log_level=logging.DEBUG,
            user_requested=True,
        )[folder]
    result = reopen_closed_session(
        session, assessment, cache, blocker_refs(row.key, row.hold_reasons)
    )
    if result.ok:
        launch_logger.info(
            "%s#%d reopened: %s", session["repo"], number, result.message
        )
    return result.ok, result.message


def _open_run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Open the row's session by the cell's ``open_mode``.

    Holds ``SESSIONS_LOCK`` for the whole run, so it waits for a running
    launch cycle. Each started or reopened session writes one launch-log line.
    A rate limit propagates to the engine. ``"show"`` (or no mode) opens
    nothing.

    Returns:
        ``ok=True`` once a session started or was reopened.
    """
    cell = _cell(row)
    ref = ctx.registry.by_full_name(row.key[0]) if row is not None else None
    if row is None or cell is None or ref is None:
        return ActionResult(ok=False, message="nothing to open")
    number = row.key[1]
    if cell.open_mode == "reopen" and cell.folder is not None:
        with SESSIONS_LOCK:
            ok, message = _open_reopen(ctx, cell.folder, row)
        return ActionResult(ok=ok, message=message, refresh=_REFRESH_SESSIONS)
    if cell.open_mode not in _OPEN_MODES:
        return ActionResult(ok=False, message="nothing to open")
    config = load_vscodeclaude_config()
    with SESSIONS_LOCK:
        if cell.open_mode == "launch":
            ok, message, outcomes = _open_launch(ctx, ref, row.key, config)
        else:
            ok, message, outcomes = _open_intervention(ref, number, config)
        for outcome in outcomes:
            launch_logger.info("%s", format_outcome(outcome))
    return ActionResult(ok=ok, message=message, refresh=_REFRESH_SESSIONS)


SHOW_SESSION = Action(
    id="show_session",
    label="Show session",
    order=95,
    scope="row",
    applies=_show_applies,
    run=_show_run,
)


OPEN_SESSION = Action(
    id="open_session",
    label="Open session",
    order=100,
    scope="row",
    applies=_open_applies,
    run=_open_run,
    confirm=_open_confirm,
    busy_label="opening…",
    long_running=True,
)


REOPEN_SESSION = Action(
    id="reopen_session",
    label="Open session",
    order=100,
    scope="row",
    applies=_reopen_applies,
    run=_open_run,
    confirm=_open_confirm,
    busy_label="opening…",
    long_running=True,
)
"""Reopen a closed session; same label as ``OPEN_SESSION``, so the menu shows one
"Open session" entry whatever the mode."""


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
