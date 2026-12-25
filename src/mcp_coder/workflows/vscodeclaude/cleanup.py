"""Cleanup functions for vscodeclaude feature.

This is an ``apply()`` consumer of the assessment pipeline: it reads the prebuilt
:class:`SessionAssessment` map (the eligibility + git-status safety matrix already
decided in ``assess_session``) and never re-derives stale/closed logic or re-checks
git status to gate a destructive delete.
"""

import logging
from collections.abc import Collection
from pathlib import Path
from typing import Literal

from ...utils.folder_deletion import (
    DeletionFailureReason,
    safe_delete_folder,
)
from .assessment_layers import guard_reason
from .helpers import (
    add_to_be_deleted,
    load_to_be_deleted,
    remove_from_to_be_deleted,
)
from .sessions import (
    load_sessions,
    remove_session,
    warn_orphan_folders,
)
from .types import (
    LaunchOutcome,
    SessionAction,
    SessionAssessment,
    VSCodeClaudeSession,
    record_outcome,
)
from .workspace import get_workspace_file_path

logger = logging.getLogger(__name__)

# Result bucket of one cleanup_session call (keys of cleanup_stale_sessions' dict).
CleanupKind = Literal["deleted", "skipped"]

DELETE_FAILED_REASON = "delete failed (queued)"
"""Reason of the ``skipped`` outcome of a delete that failed (queued for retry)."""


def get_stale_sessions(
    assessments: dict[str, SessionAssessment],
) -> list[tuple[VSCodeClaudeSession, SessionAssessment]]:
    """Return non-active sessions whose decision implies cleanup handling.

    Reads the prebuilt assessments instead of re-deriving eligibility: the
    closed/stale/blocked/unassigned/ineligible classification and the next action
    were decided once in ``assess_session`` (R1). Active sessions are skipped here
    (``a.verdict.active`` covers both ``KEEP_ACTIVE`` and zombie
    ``INVESTIGATE_ZOMBIE`` — both stay tracked), ``RESTART`` sessions are left
    for the restart path, and ``HOLD`` sessions (blocked by an open dependency)
    are kept as they are. What remains is the cleanup action space:
    ``DELETE`` / ``REMOVE_MISSING`` / ``SKIP``.

    Args:
        assessments: Folder-path -> :class:`SessionAssessment` map built once per
            run by ``build_assessments``.

    Returns:
        List of ``(session, assessment)`` pairs that cleanup must act on.
    """
    store = load_sessions()
    stale_sessions: list[tuple[VSCodeClaudeSession, SessionAssessment]] = []

    for session in store["sessions"]:
        assessment = assessments.get(session["folder"])
        if assessment is None:
            continue
        # Skip active (KEEP_ACTIVE + zombie INVESTIGATE_ZOMBIE both stay tracked).
        if assessment.verdict.active:
            continue
        # RESTART is the restart path's job; HOLD keeps the session untouched.
        if assessment.decision.action in (SessionAction.RESTART, SessionAction.HOLD):
            continue
        stale_sessions.append((session, assessment))

    return stale_sessions


def _remove_workspace_file(workspace_base: str, folder_name: str) -> None:
    """Delete the session's ``.code-workspace`` file; a failure is logged, not raised.

    Args:
        workspace_base: Path to workspace directory.
        folder_name: Session folder name (the workspace file's stem).
    """
    workspace_file = get_workspace_file_path(workspace_base, folder_name)
    try:
        workspace_file.unlink(missing_ok=True)
    except OSError:
        logger.warning("Failed to delete workspace file: %s", workspace_file)


def delete_session_folder(
    session: VSCodeClaudeSession,
    workspace_base: str,
) -> bool:
    """Delete session folder, then workspace file, then session record.

    Ordering fix + lock veto: the folder is deleted FIRST, and the
    ``.code-workspace`` launcher only once the folder is gone — whether this call
    deleted it or it was already gone. On a failed delete (locked folder) the
    entry is queued in ``.to_be_deleted`` for retry and the session is left
    tracked — ``remove_session`` is never called on a failed delete and the
    workspace file is never unlinked (lock-failure veto).

    Args:
        session: Session to delete.
        workspace_base: Path to workspace directory.

    Returns:
        True if the folder was removed (or already gone) and the session record
        removed; False on a failed delete (entry queued for retry).
    """
    folder_path = Path(session["folder"])
    folder_name = folder_path.name

    if folder_path.exists():
        deletion = safe_delete_folder(folder_path)
        if not deletion.success:
            if deletion.reason == DeletionFailureReason.LOCKED_EMPTY_DIR:
                logger.error(
                    "Failed to delete session folder - directory is empty "
                    "but locked by Windows (close Explorer or any app with "
                    "a window open to this folder, then retry): %s",
                    deletion.detail or folder_path,
                )
            else:
                reason_label = deletion.reason.value if deletion.reason else "unknown"
                logger.error(
                    "Failed to delete session folder (%s): %s",
                    reason_label,
                    deletion.detail or folder_path,
                )
            # Lock veto: queue for retry, keep the session tracked, do NOT unlink
            # the workspace file.
            add_to_be_deleted(workspace_base, folder_name)
            return False
        logger.info("Deleted folder: %s", folder_path)

    # Only once the folder is gone (deleted above, or already gone), remove the
    # launcher file.
    _remove_workspace_file(workspace_base, folder_name)

    # Remove session from store.
    remove_session(session["folder"])
    return True


def _retry_to_be_deleted(
    workspace_base: str,
    assessments: dict[str, SessionAssessment],
    exclude_repos: frozenset[str] = frozenset(),
    outcomes: list[LaunchOutcome] | None = None,
) -> set[str]:
    """Retry queued ``.to_be_deleted`` folders, consuming the assessment map.

    ``.to_be_deleted`` is keyed by folder NAME; ``assessments`` is keyed by folder
    PATH, so each entry is resolved under ``workspace_base`` to look up its
    assessment. A live folder (assessment ``verdict.active``) is spared and left in
    the queue — the assessment, not a cmdline-only check, decides liveness.
    Entries are also spared while their verdict is ``NO_WINDOW`` or not yet
    confirmed inactive (:func:`guard_reason`). Entries without an assessment
    are retried as before.

    An entry whose session belongs to a repo in ``exclude_repos`` stays queued.
    The sessions store is read only when ``exclude_repos`` is non-empty or
    ``outcomes`` is given; entries without a session are retried.

    A successful retry of an entry that still has a session records one
    ``deleted`` outcome. The session stays tracked here: the stale pass removes
    it, and must not record a second outcome for the same folder.

    Returns:
        Paths (``str``) of the folders deleted by this retry.
    """
    to_delete = load_to_be_deleted(workspace_base)
    sessions_by_name: dict[str, VSCodeClaudeSession] = (
        {Path(s["folder"]).name: s for s in load_sessions()["sessions"]}
        if exclude_repos or outcomes is not None
        else {}
    )
    deleted: set[str] = set()
    for folder_name in list(to_delete):
        session = sessions_by_name.get(folder_name)
        if session is not None and session["repo"] in exclude_repos:
            logger.debug(
                "Leaving .to_be_deleted entry %s queued — repo %s is excluded.",
                folder_name,
                session["repo"],
            )
            continue

        folder_path = Path(workspace_base) / folder_name
        assessment = assessments.get(str(folder_path))

        # Assessment exists + active -> spare the live folder; leave it queued.
        if assessment is not None and assessment.verdict.active:
            logger.debug(
                "Sparing .to_be_deleted entry — session is live on %s; "
                "leaving entry queued.",
                folder_name,
            )
            continue

        # Folder gone (inactive assessment or no assessment) -> drop the entry.
        if not folder_path.exists():
            remove_from_to_be_deleted(workspace_base, folder_name)
            logger.info("Removed stale .to_be_deleted entry: %s", folder_name)
            continue

        # Inactive but NO_WINDOW or not yet confirmed -> spare; leave it queued.
        if assessment is not None:
            reason = guard_reason(
                assessment.verdict, assessment.transition, SessionAction.DELETE
            )
            if reason is not None:
                logger.info(
                    "Sparing .to_be_deleted entry %s (%s); leaving it queued.",
                    folder_name,
                    reason,
                )
                continue

        # Confirmed inactive assessment OR no assessment, folder present -> retry.
        deletion = safe_delete_folder(folder_path)
        if deletion.success:
            remove_from_to_be_deleted(workspace_base, folder_name)
            logger.info("Retry-deleted soft-deleted folder: %s", folder_name)
            deleted.add(str(folder_path))
            if session is not None:
                record_outcome(
                    outcomes,
                    session["repo"],
                    session["issue_number"],
                    "deleted",
                    "queued delete retried",
                )

    return deleted


def cleanup_session(
    session: VSCodeClaudeSession,
    assessment: SessionAssessment,
    workspace_base: str,
    *,
    dry_run: bool = False,
    log_level: int | None = None,
    outcomes: list[LaunchOutcome] | None = None,
    retried: Collection[str] = frozenset(),
) -> CleanupKind | None:
    """Act on one stale session's decision (DELETE / REMOVE_MISSING / SKIP).

    Runs no ``.to_be_deleted`` retry loop and no orphan detection, so it is safe
    for a single folder: queued entries of other folders are left alone. Other
    actions (RESTART, HOLD, KEEP_ACTIVE, ...) are not acted on — callers filter
    them, as :func:`get_stale_sessions` does.

    Args:
        session: Session record to act on.
        assessment: The session's assessment; ``decision.action`` drives the act.
        workspace_base: Path to workspace directory.
        dry_run: If True, a DELETE is only reported. It affects only DELETE:
            REMOVE_MISSING acts in a dry run too.
        log_level: Level of the "Skipping (...)" log line; ``None`` logs it
            at WARNING. The printed line is unaffected.
        outcomes: Optional caller-owned sink; see :func:`cleanup_stale_sessions`.
        retried: Folder paths whose outcome the ``.to_be_deleted`` retry already
            recorded; a delete or skip of these records no second outcome.

    Returns:
        ``"deleted"`` for a delete or a REMOVE_MISSING removal (dry run
        included), ``"skipped"`` for SKIP or a failed delete (queued for retry),
        ``None`` for a dry-run DELETE and for any other action.
    """
    folder = session["folder"]
    action = assessment.decision.action
    reason = assessment.decision.reason
    repo = session["repo"]
    issue = session["issue_number"]

    if action == SessionAction.DELETE:
        if dry_run:
            print(f"Add --cleanup to delete ({reason}): {folder}")
            record_outcome(outcomes, repo, issue, "would_delete", reason)
            return None
        if delete_session_folder(session, workspace_base=workspace_base):
            print(f"Deleted: {folder}")
            if folder not in retried:
                record_outcome(outcomes, repo, issue, "deleted", reason)
            return "deleted"
        print(f"Failed to delete: {folder}")
        record_outcome(outcomes, repo, issue, "skipped", DELETE_FAILED_REASON)
        return "skipped"

    if action == SessionAction.REMOVE_MISSING:
        # Folder gone - also clean up orphan workspace file to break the
        # orphan-workspace -> false-active -> cleanup-skipped loop. Nothing
        # of the user's is lost, so a dry run removes it too.
        _remove_workspace_file(workspace_base, Path(folder).name)
        remove_session(folder)
        print(f"Removed session (folder missing): {folder}")
        record_outcome(outcomes, repo, issue, "removed_missing", "folder missing")
        return "deleted"

    if action == SessionAction.SKIP:
        logger.log(
            logging.WARNING if log_level is None else log_level,
            "Skipping (%s): %s",
            reason,
            folder,
        )
        print(f"[WARN] Skipping ({reason}): {folder}")
        if folder not in retried:
            record_outcome(outcomes, repo, issue, "skipped", reason)
        return "skipped"

    return None


def cleanup_stale_sessions(
    workspace_base: str,
    assessments: dict[str, SessionAssessment],
    dry_run: bool = True,
    *,
    exclude_repos: frozenset[str] = frozenset(),
    log_level: int | None = None,
    outcomes: list[LaunchOutcome] | None = None,
    deleted_by_retry: set[str] | None = None,
) -> dict[str, list[str]]:
    """Clean up stale session folders by consuming prebuilt assessments.

    Args:
        workspace_base: Path to workspace directory.
        assessments: Folder-path -> :class:`SessionAssessment` map built once per
            run by ``build_assessments``.
        dry_run: If True, a DELETE is only reported. It affects only DELETE:
            REMOVE_MISSING acts in a dry run too. The ``.to_be_deleted`` retry
            and the orphan-folder scan run only without a dry run.
        exclude_repos: Full repo names (``owner/repo``) whose sessions are
            neither cleaned nor reported, and whose queued folders stay queued.
        log_level: Level of the "Skipping (...)" log line; ``None`` logs it
            at WARNING. The printed line is unaffected.
        outcomes: Optional caller-owned sink; gets one outcome per action:
            ``deleted``, ``would_delete`` (dry run), ``removed_missing`` and
            ``skipped`` (SKIP decision or failed delete). ``removed_missing``
            is recorded with and without a dry run.
        deleted_by_retry: Optional caller-owned set; gets the folder paths
            the ``.to_be_deleted`` retry deleted, so the caller records no
            second outcome (HOLD, restart) for them.

    Returns:
        Dict with "deleted" and "skipped" folder lists.

    The action is driven entirely by ``a.decision.action`` (decided upstream in
    ``decide``); cleanup never re-checks git status to gate a destructive delete:
    - ``DELETE``: delete folder, then workspace file, then session record.
    - ``REMOVE_MISSING``: remove session + orphan workspace file (folder gone).
    - ``SKIP``: report ``a.decision.reason`` (dirty / unverified non-empty /
      not yet confirmed inactive / no window). A guard-converted ``RESTART``
      lands here too, so every inactive session not acted on is reported.
    - ``HOLD``: never reaches cleanup (filtered in ``get_stale_sessions``); the
      session is kept silently until its native blocker closes.

    Retry logic: on non-dry-run, retries ``.to_be_deleted`` entries first,
    consuming the assessment map (live folders are spared, never deleted).
    """
    result: dict[str, list[str]] = {"deleted": [], "skipped": []}

    # Retry .to_be_deleted entries before processing stale sessions. A retried
    # folder's session may still reach the DELETE branch below; its outcome is
    # already recorded by the retry.
    retried: set[str] = set()
    if not dry_run:
        retried = _retry_to_be_deleted(
            workspace_base, assessments, exclude_repos, outcomes
        )
    if deleted_by_retry is not None:
        deleted_by_retry.update(retried)

    # Run orphan detection for all repos with active sessions.
    if not dry_run:
        store = load_sessions()
        session_folders = {Path(s["folder"]).name for s in store["sessions"]}
        to_be_deleted_set = load_to_be_deleted(workspace_base)
        sessions_by_repo: dict[str, set[int]] = {}
        for session in store["sessions"]:
            repo = session["repo"]
            sessions_by_repo.setdefault(repo, set()).add(session["issue_number"])

        for repo_full_name, issues in sessions_by_repo.items():
            for issue_number in issues:
                warn_orphan_folders(
                    workspace_base,
                    repo_full_name,
                    issue_number,
                    session_folders=session_folders,
                    to_be_deleted=to_be_deleted_set,
                )

    stale_sessions = [
        (session, assessment)
        for session, assessment in get_stale_sessions(assessments)
        if session["repo"] not in exclude_repos
    ]

    for session, assessment in stale_sessions:
        kind = cleanup_session(
            session,
            assessment,
            workspace_base,
            dry_run=dry_run,
            log_level=log_level,
            outcomes=outcomes,
            retried=retried,
        )
        if kind is not None:
            result[kind].append(session["folder"])

    if not stale_sessions:
        print("No stale sessions to clean up.")

    return result
