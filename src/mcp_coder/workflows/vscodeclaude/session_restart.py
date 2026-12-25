"""Session restart and recovery operations for VSCodeClaude workflow."""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from ...mcp_workspace_git import checkout_branch, fetch_remote, pull
from ...mcp_workspace_github import (
    BranchLookupCache,
    IssueBranchManager,
    IssueData,
)
from ...workflow_utils.issue_helpers import get_issue_status, lookup_branch
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import _get_configured_repos
from .issues import status_requires_linked_branch
from .session_launch import (
    launch_vscode,
    regenerate_session_files,
)
from .sessions import (
    load_sessions,
    remove_session,
    update_session_pid,
    update_session_status,
)
from .status import get_folder_git_status
from .types import (
    LaunchOutcome,
    SessionAction,
    SessionAssessment,
    VSCodeClaudeSession,
    record_outcome,
)
from .workspace import get_workspace_file_path

logger = logging.getLogger(__name__)


class BranchPrepResult(NamedTuple):
    """Result of branch preparation for session restart."""

    should_proceed: bool
    skip_reason: str | None = None
    branch_name: str | None = None


__all__ = [
    "launch_session_window",
    "restart_closed_sessions",
]

# Skip reason when VS Code was opened but the session store does not hold it.
SESSION_NOT_SAVED = "window opened, session not saved"


@dataclass
class _RestartRun:
    """Run-wide data of one restart_closed_sessions call."""

    configured_repos: set[str]
    # The caller's dict, read only: restart never writes to it.
    cached_issues_by_repo: dict[str, dict[int, IssueData]]
    branch_caches: dict[str, BranchLookupCache] = field(default_factory=dict)

    def branch_cache(self, repo_full_name: str) -> BranchLookupCache:
        """Return the repo's branch lookup cache, loading it on first use.

        One cache per repo, saved once at the end of the run, so a rate limit
        in one repo keeps the other repos' lookups.
        """
        cache = self.branch_caches.get(repo_full_name)
        if cache is None:
            cache = BranchLookupCache.load(
                IssueBranchManager(repo_url=f"https://github.com/{repo_full_name}")
            )
            self.branch_caches[repo_full_name] = cache
        return cache


class _RestartResult(NamedTuple):
    """Result of restarting one session."""

    session: VSCodeClaudeSession | None = None  # reloaded from the store
    skip_reason: str = ""


def _prepare_restart_branch(
    folder_path: Path,
    current_status: str,
    branch_cache: BranchLookupCache,
    issue: IssueData,
) -> BranchPrepResult:
    """Prepare branch for session restart.

    Handles git fetch, branch verification, dirty check, and checkout.

    Args:
        folder_path: Path to the git repository
        current_status: Current issue status label
        branch_cache: Run-scoped branch lookup cache of the issue's repo
        issue: The session's issue

    Returns:
        BranchPrepResult with:
        - should_proceed: True if restart can continue
        - skip_reason: None if success, else "No branch"/"Dirty"/"Git error"/"Multi-branch"
        - branch_name: Branch name if switched, None if staying on current
    """
    # 1. Always run git fetch origin (fatal if fails)
    if not fetch_remote(folder_path):
        logger.error("git fetch failed for %s", folder_path)
        return BranchPrepResult(False, "Git error", None)

    # 2. If status doesn't require branch, return success (stay on current branch)
    if not status_requires_linked_branch(current_status):
        return BranchPrepResult(True, None, None)

    # 3. Get linked branch from GitHub
    linked_branch = lookup_branch(branch_cache, issue)

    if not linked_branch:
        return BranchPrepResult(False, "No branch", None)

    # 4. Check if repo is dirty
    git_status = get_folder_git_status(folder_path)
    if git_status == "Dirty":
        return BranchPrepResult(False, "Dirty", None)

    # 5. Checkout and pull
    if not checkout_branch(linked_branch, folder_path):
        logger.error("Git operation failed: checkout of '%s'", linked_branch)
        return BranchPrepResult(False, "Git error", None)
    pulled = pull(folder_path)
    if not pulled["success"]:
        logger.error(
            "Git operation failed: pull: %s", pulled["stderr"] or pulled["error"]
        )
        return BranchPrepResult(False, "Git error", None)

    return BranchPrepResult(True, None, linked_branch)


def _skip_non_restart(
    session: VSCodeClaudeSession,
    assessment: SessionAssessment | None,
    outcomes: list[LaunchOutcome] | None,
) -> bool:
    """Return True when the session is no restart candidate.

    Removes the session of a missing folder (``REMOVE_MISSING``) and records
    its ``removed_missing`` outcome.
    """
    if assessment is None:
        return True

    # Skip active sessions. KEEP_ACTIVE and the zombie INVESTIGATE_ZOMBIE
    # both report verdict.active; a zombie (window or process still live,
    # folder gone) is kept tracked and warned, never restarted.
    if assessment.verdict.active:
        if assessment.decision.action == SessionAction.INVESTIGATE_ZOMBIE:
            logger.warning(
                "Zombie session for issue #%d: %s; keeping tracked, not restarting",
                session["issue_number"],
                assessment.decision.reason,
            )
        return True

    # Folder missing -> remove the orphaned session (gated by the assessment
    # instead of a local folder-existence check).
    if assessment.decision.action == SessionAction.REMOVE_MISSING:
        remove_session(session["folder"])
        logger.info(
            "Removed orphaned session for issue #%d (folder missing)",
            session["issue_number"],
        )
        record_outcome(
            outcomes,
            session["repo"],
            session["issue_number"],
            "removed_missing",
            "folder missing",
        )
        return True

    # Only RESTART candidates proceed; SKIP / DELETE are cleanup's job,
    # HOLD is kept as is (not restarted, not cleaned up).
    return assessment.decision.action != SessionAction.RESTART


def _prepare_restart(session: VSCodeClaudeSession, run: _RestartRun) -> str | None:
    """Prepare the session folder for the relaunch.

    Checks the repo, looks up the issue in the cache, stores a changed
    status, prepares the branch and rewrites the session files. Whether the
    session may restart at all (closed, status, hold) is the assessment's
    decision, not checked here. An unexpected error skips the session with a
    reason naming the failed step; a rate limit is re-raised.

    Returns:
        The skip reason, or None when the window can be launched.
    """
    repo_full_name = session["repo"]
    issue_number = session["issue_number"]
    if repo_full_name not in run.configured_repos:
        logger.info(
            "Skipping session for issue #%d: repo %s not in config",
            issue_number,
            repo_full_name,
        )
        return f"repo {repo_full_name} not in config"

    issue = run.cached_issues_by_repo.get(repo_full_name, {}).get(issue_number)
    if issue is None:
        logger.warning(
            "Skipping restart for issue #%d: issue data missing for %s",
            issue_number,
            repo_full_name,
        )
        return "issue data missing"
    current_status = get_issue_status(issue)

    # The status is stored before the branch check, so a failed reopen does
    # not leave the session with a stale status (the next cleanup could delete
    # the folder). This matters mainly for the user-requested reopen; in a
    # normal cycle a changed status already leads to deletion. An empty status
    # is never stored. A False return (session no longer stored) stays ignored.
    step = "status update failed"
    try:
        if current_status and current_status != session["status"]:
            update_session_status(session["folder"], current_status)
            logger.debug(
                "Updated session status for #%d: %s -> %s",
                issue_number,
                session["status"],
                current_status,
            )

        step = "branch check failed"
        branch_result = _prepare_restart_branch(
            folder_path=Path(session["folder"]),
            current_status=current_status,
            branch_cache=run.branch_cache(repo_full_name),
            issue=issue,
        )
        if not branch_result.should_proceed:
            logger.warning(
                "Skipping restart for issue #%d: %s",
                issue_number,
                branch_result.skip_reason,
            )
            return f"branch check: {branch_result.skip_reason}"

        step = "session files not updated"
        regenerate_session_files(session, issue)
    except Exception as e:  # pylint: disable=broad-exception-caught  # any step error skips the session
        raise_if_rate_limited(e)
        logger.warning("Skipping restart for issue #%d: %s: %s", issue_number, step, e)
        return f"{step}: {e}"
    return None


def launch_session_window(session: VSCodeClaudeSession) -> str | None:
    """Open the session's VS Code window and store the new PID.

    Returns:
        The failure reason, or None when the window was opened and the PID
        stored.
    """
    folder_path = Path(session["folder"])
    workspace_file = get_workspace_file_path(str(folder_path.parent), folder_path.name)
    if not workspace_file.exists():
        logger.warning(
            "Workspace file missing for session #%d: %s",
            session["issue_number"],
            workspace_file,
        )
        return "workspace file missing"

    try:
        new_pid = launch_vscode(workspace_file, folder_path)
    except Exception as e:  # pylint: disable=broad-exception-caught  # any launch error skips the session
        logger.error(
            "Failed to restart session for issue #%d: %s",
            session["issue_number"],
            str(e),
        )
        return f"launch failed: {e}"

    try:
        update_session_pid(
            session["folder"],
            new_pid,
            restarted_at=datetime.now(UTC).isoformat(),
        )
    except Exception as e:  # pylint: disable=broad-exception-caught  # the window is open either way
        logger.error(
            "Opened VSCode for issue #%d, but failed to store the session: %s",
            session["issue_number"],
            e,
        )
        return SESSION_NOT_SAVED
    return None


def _stored_session(folder: str) -> VSCodeClaudeSession | None:
    """Reload one session from the store.

    Returns:
        The stored session, or None when it is not stored.
    """
    return next((s for s in load_sessions()["sessions"] if s["folder"] == folder), None)


def _restart_session(session: VSCodeClaudeSession, run: _RestartRun) -> _RestartResult:
    """Prepare, launch and reload one session.

    Returns:
        The restarted session as stored, or the skip reason.
    """
    reason = _prepare_restart(session, run) or launch_session_window(session)
    if reason:
        return _RestartResult(skip_reason=reason)

    # update_session_pid() wrote the PID and its create time atomically;
    # reloading makes the returned dict match the persisted store.
    try:
        stored = _stored_session(session["folder"])
    except Exception as e:  # pylint: disable=broad-exception-caught  # the window is open either way
        logger.error(
            "Opened VSCode for issue #%d, but failed to reload the session: %s",
            session["issue_number"],
            e,
        )
        return _RestartResult(skip_reason=SESSION_NOT_SAVED)
    if stored is None:
        logger.error(
            "Opened VSCode for issue #%d, but the session is no longer stored",
            session["issue_number"],
        )
        return _RestartResult(skip_reason=SESSION_NOT_SAVED)

    logger.debug(
        "Restarted VSCode for issue #%d (PID: %s)",
        session["issue_number"],
        stored.get("vscode_pid"),
    )
    return _RestartResult(session=stored)


def restart_closed_sessions(
    assessments: dict[str, SessionAssessment],
    cached_issues_by_repo: dict[str, dict[int, IssueData]],
    restarted: list[VSCodeClaudeSession] | None = None,
    outcomes: list[LaunchOutcome] | None = None,
    skip_reasons: dict[str, str] | None = None,
) -> list[VSCodeClaudeSession]:
    """Restart sessions where VSCode was closed.

    Restart is the 4th consumer of the assessment pipeline: it reads each
    session's prebuilt :class:`SessionAssessment` (verdict + decision) instead of
    re-deriving liveness, and branches on it:

    - ``verdict.active`` (``KEEP_ACTIVE`` or zombie ``INVESTIGATE_ZOMBIE``) -> skip
      (a zombie is kept tracked and warned, never restarted).
    - ``decision.action`` is ``REMOVE_MISSING`` -> remove the orphaned session
      (the folder-missing path, now gated by the assessment).
    - ``decision.action`` is ``RESTART`` -> proceed with the branch-verify +
      relaunch flow below.
    - ``SKIP`` / ``DELETE`` -> skip (cleanup owns deletion).
    - ``HOLD`` -> skip (open native blocker: the session is kept, neither
      restarted nor cleaned up).

    The rules on whether a session may restart (issue closed, status needing
    no session, ignore label, open native blocker, no status label, unknown
    issue facts) live in the assessment; a ``RESTART`` decision is trusted and
    not checked again here. The launch-time git checks inside the restart flow
    (``No branch`` / ``Multi-branch`` / ``Dirty``) stay local: they still gate
    the actual relaunch.

    Args:
        assessments: Folder-path -> :class:`SessionAssessment` map built once per
            run by ``build_assessments``.
        cached_issues_by_repo: Issues by repo full name, then issue number.
            Read only: restart never fetches issues and never writes to it.
        restarted: Optional list that relaunched sessions are appended to as
            they restart, so the caller keeps them when a rate limit raises
            ``GitHubRateLimitError`` partway through.
        outcomes: Optional caller-owned sink; gets one ``restarted`` outcome
            per relaunch and one ``removed_missing`` outcome per orphaned
            session removed here.
        skip_reasons: Optional caller-owned sink; gets ``folder -> reason`` for
            each RESTART candidate skipped after the RESTART check (repo not
            in config, ``issue data missing``, branch check, workspace file
            missing, launch error). An unexpected error in a preparation step
            skips the session without a launch: ``status update failed: …``,
            ``branch check failed: …`` or ``session files not updated: …``.
            A window opened whose PID could not be stored or whose session
            could not be reloaded gets ``window opened, session not saved``.
            Not mirrored into ``outcomes``.

    Before restarting, regenerates the session files from the cached issue.

    Returns:
        List of restarted sessions (``restarted`` itself when given)
    """
    if restarted is None:
        restarted = []
    if skip_reasons is None:
        skip_reasons = {}

    store = load_sessions()

    # Early return if no sessions
    if not store["sessions"]:
        logger.debug("No sessions to restart")
        return restarted

    # Configured repos are read fresh on each run
    configured_repos = _get_configured_repos()
    logger.debug("Configured repos from config: %s", configured_repos)

    run = _RestartRun(configured_repos, cached_issues_by_repo)

    try:
        for session in store["sessions"]:
            folder = session["folder"]
            if _skip_non_restart(session, assessments.get(folder), outcomes):
                continue
            result = _restart_session(session, run)
            if result.session is None:
                skip_reasons[folder] = result.skip_reason
                continue
            restarted.append(result.session)
            record_outcome(
                outcomes,
                result.session["repo"],
                result.session["issue_number"],
                "restarted",
                result.session["status"],
            )
    finally:
        for cache in run.branch_caches.values():
            cache.save()

    return restarted
