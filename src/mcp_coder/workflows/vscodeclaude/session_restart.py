"""Session restart and recovery operations for VSCodeClaude workflow."""

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from ...config.label_config import LabelCatalogue, load_label_catalogue
from ...mcp_workspace_git import checkout_branch, fetch_remote, pull
from ...mcp_workspace_github import (
    BranchLookupCache,
    IssueBranchManager,
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.issue_helpers import (
    get_issue_status,
    ignore_reason,
    lookup_branch,
)
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import _get_configured_repos
from .issues import (
    is_status_eligible_for_session,
    status_requires_linked_branch,
)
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
    labels: LabelCatalogue
    # The caller's dict: fetched issues are written back into it.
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


def _build_cached_issues_by_repo(
    sessions: list[VSCodeClaudeSession],
) -> dict[str, dict[int, IssueData]]:
    """Build cached issues dict for all repos with sessions.

    Fetches issues from cache with additional_issues parameter to ensure
    closed issues from existing sessions are included.

    Args:
        sessions: List of all sessions

    Returns:
        Dict mapping repo_full_name to dict of issues (issue_number -> IssueData)
        Returns empty dict if GitHub token is not configured (e.g., in test contexts)
    """
    # Early return if no sessions
    if not sessions:
        logger.debug("No sessions to build cache for")
        return {}

    logger.debug(
        "Building cache for %d sessions",
        len(sessions),
    )

    # Group sessions by repo
    sessions_by_repo: dict[str, list[int]] = defaultdict(list)
    for session in sessions:
        sessions_by_repo[session["repo"]].append(session["issue_number"])

    logger.debug(
        "Grouped sessions into %d repos: %s",
        len(sessions_by_repo),
        {repo: len(issues) for repo, issues in sessions_by_repo.items()},
    )

    # Fetch cached issues for each repo with session issue numbers
    cached_issues_by_repo: dict[str, dict[int, IssueData]] = {}
    for repo_full_name, issue_numbers in sessions_by_repo.items():
        logger.debug(
            "Fetching cache for %s with additional_issues=%s",
            repo_full_name,
            issue_numbers,
        )
        try:
            repo_url = f"https://github.com/{repo_full_name}"
            issue_manager = IssueManager(repo_url=repo_url)

            # Fetch with additional_issues to include closed session issues
            all_issues = get_all_cached_issues(
                RepoIdentifier.from_full_name(repo_full_name),
                issue_manager=issue_manager,
                force_refresh=False,
                cache_refresh_minutes=get_cache_refresh_minutes(),
                additional_issues=issue_numbers,  # ← KEY CHANGE
            )

            logger.debug(
                "Retrieved %d total issues for %s (including session issues)",
                len(all_issues),
                repo_full_name,
            )

            # Convert to dict for fast lookup
            cached_issues_by_repo[repo_full_name] = {
                issue["number"]: issue for issue in all_issues
            }
        except ValueError as e:
            # GitHub token not configured - return empty dict for this repo
            # This is expected in test contexts where token may not be set
            logger.warning(
                "Failed to build cache for %s (likely missing GitHub token): %s",
                repo_full_name,
                e,
            )
            # Return empty dict - tests will provide cached_issues_by_repo parameter
            return {}

    logger.debug(
        "Built cache for %d repos with session issues",
        len(cached_issues_by_repo),
    )

    return cached_issues_by_repo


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


def _fetch_missing_issue(
    session: VSCodeClaudeSession, run: _RestartRun
) -> IssueData | None:
    """Fetch an issue missing from the cache through the caching layer.

    Replaces the repo's entry in ``run.cached_issues_by_repo`` with all fetched
    issues, also when the requested issue is not among them: the caller's
    launch phase reads the whole entry.

    Returns:
        The issue, or None when the fetch failed or did not return it.
    """
    repo_full_name = session["repo"]
    issue_number = session["issue_number"]
    # Unexpected, since _build_cached_issues_by_repo uses additional_issues to
    # include all session issues.
    logger.warning(
        "Issue #%d missing from cache for %s, fetching individually",
        issue_number,
        repo_full_name,
    )
    # The manager is built inside the try: a constructor error (e.g. a missing
    # token) is a failed fetch, not a failed restart preparation.
    try:
        issue_manager = IssueManager(repo_url=f"https://github.com/{repo_full_name}")
        fetched = get_all_cached_issues(
            RepoIdentifier.from_full_name(repo_full_name),
            issue_manager=issue_manager,
            additional_issues=[issue_number],
        )
    except Exception as e:  # pylint: disable=broad-exception-caught  # any fetch error skips the session
        raise_if_rate_limited(e)
        logger.warning(
            "Failed to fetch issue #%d, skipping restart: %s", issue_number, e
        )
        return None
    fetched_dict: dict[int, IssueData] = {i["number"]: i for i in fetched}
    run.cached_issues_by_repo[repo_full_name] = fetched_dict
    if issue_number not in fetched_dict:
        logger.warning("Failed to fetch issue #%d, skipping restart", issue_number)
        return None
    return fetched_dict[issue_number]


def _restart_issue(
    session: VSCodeClaudeSession, run: _RestartRun
) -> tuple[IssueData, str] | str:
    """Look up the session's issue and check that it still needs a session.

    Returns:
        ``(issue, current_status)``, or the skip reason.
    """
    issue_number = session["issue_number"]
    repo_cached_issues = run.cached_issues_by_repo.get(session["repo"])
    if repo_cached_issues and issue_number in repo_cached_issues:
        issue: IssueData | None = repo_cached_issues[issue_number]
    else:
        issue = _fetch_missing_issue(session, run)
    if issue is None:
        return "issue fetch failed"

    if issue["number"] == 0:
        logger.warning(
            "Failed to fetch issue #%d, skipping file regeneration", issue_number
        )
        return "issue fetch failed"

    # Closed issues are not restarted, but still appear in the status display
    # with a (Closed) marker.
    if issue["state"] != "open":
        logger.info("Skipping closed issue #%d for restart", issue_number)
        return "issue closed"

    current_status = get_issue_status(issue)
    if not is_status_eligible_for_session(current_status):
        logger.info(
            "Skipping issue #%d: status %s doesn't need session",
            issue_number,
            current_status,
        )
        return f"status {current_status} needs no session"

    # Ignore label (blocked/wait) or an open native blocker
    blocked_reason = ignore_reason(issue, run.labels)
    if blocked_reason:
        logger.info(
            "Skipping blocked session for issue #%d (%s)",
            issue_number,
            blocked_reason,
        )
        return f"on hold: {blocked_reason}"

    return issue, current_status


def _prepare_restart(session: VSCodeClaudeSession, run: _RestartRun) -> str | None:
    """Prepare the session folder for the relaunch.

    Checks the repo and the issue, stores a changed status, prepares the
    branch and rewrites the session files. An unexpected error skips the
    session with a reason naming the failed step; a rate limit is re-raised.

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

    step = "restart preparation failed"
    try:
        checked = _restart_issue(session, run)
        if isinstance(checked, str):
            return checked
        issue, current_status = checked

        # The status is stored before the branch check, so a failed reopen
        # does not leave the session with a stale status (the next cleanup
        # could delete the folder). This matters mainly for the user-requested
        # reopen; in a normal cycle a changed status already leads to deletion.
        # A False return (session no longer stored) stays ignored here.
        step = "status update failed"
        if current_status != session["status"]:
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
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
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

    The launch-time git checks inside the restart flow (``No branch`` /
    ``Multi-branch`` / ``Dirty``) stay local: the assessment only decides whether a
    session is a restart candidate; those branch checks still gate the actual
    relaunch.

    Args:
        assessments: Folder-path -> :class:`SessionAssessment` map built once per
            run by ``build_assessments``.
        cached_issues_by_repo: Dict mapping repo_full_name to issues dict.
                               If provided, avoids API calls for staleness checks
                               and file regeneration.
        restarted: Optional list that relaunched sessions are appended to as
            they restart, so the caller keeps them when a rate limit raises
            ``GitHubRateLimitError`` partway through.
        outcomes: Optional caller-owned sink; gets one ``restarted`` outcome
            per relaunch and one ``removed_missing`` outcome per orphaned
            session removed here.
        skip_reasons: Optional caller-owned sink; gets ``folder -> reason`` for
            each RESTART candidate skipped after the RESTART check (repo not
            configured, issue fetch failed, issue closed, status needs no
            session, on hold, branch check, workspace file missing, launch
            error). An unexpected error in a preparation step skips the
            session without a launch: ``status update failed: …``,
            ``branch check failed: …``, ``session files not updated: …`` or
            ``restart preparation failed: …``. A window opened whose PID
            could not be stored or whose session could not be reloaded gets
            ``window opened, session not saved``. Not mirrored into
            ``outcomes``.

    Before restarting, regenerates all session files with fresh issue data.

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

    # Build cache with session issues if not provided
    if cached_issues_by_repo is None:
        cached_issues_by_repo = _build_cached_issues_by_repo(store["sessions"])

    # Configured repos are read fresh on each run
    configured_repos = _get_configured_repos()
    logger.debug("Configured repos from config: %s", configured_repos)

    run = _RestartRun(configured_repos, load_label_catalogue(), cached_issues_by_repo)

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
