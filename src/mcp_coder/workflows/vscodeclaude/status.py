"""Status display and staleness checking for vscodeclaude feature."""

import logging
from pathlib import Path

from ...config.label_config import load_label_catalogue
from ...mcp_workspace_git import (
    get_working_tree_status,
    git_branch,
    git_status,
    is_git_repository,
)
from ...mcp_workspace_github import IssueData, IssueManager
from ...workflow_utils.issue_helpers import get_issue_status
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .helpers import load_to_be_deleted
from .issues import is_status_eligible_for_session, status_requires_linked_branch
from .types import (
    ISSUE_YOUR_TURN_ID,
    DirtyReason,
    SessionAction,
    SessionAssessment,
    StatusRow,
    StatusRowKind,
    VSCodeClaudeSession,
)

logger = logging.getLogger(__name__)

DIRTY_REASON_TEXT: dict[DirtyReason, str] = {
    "uncommitted": "uncommitted changes",
    "unpushed": "unpushed commits",
    "stash": "stashed changes",
}

# Static mapping from a decided ``SessionAction`` to its status-table label.
# ``SKIP`` is excluded: it renders ``!! <reason>`` from ``decision.reason`` so the
# specific skip cause (dirty / unverified non-empty) is surfaced.
ACTION_DISPLAY: dict[SessionAction, str] = {
    SessionAction.KEEP_ACTIVE: "(active)",
    SessionAction.RESTART: "-> Restart",
    SessionAction.DELETE: "-> Delete (with --cleanup)",
    SessionAction.REMOVE_MISSING: "-> Remove",
    SessionAction.INVESTIGATE_ZOMBIE: "-> Investigate zombie",
    SessionAction.HOLD: "Blocked (dependency)",
}

YOUR_TURN_ACTION = "(your turn: answer or approve on GitHub)"
"""Action of an ``status-11q`` issue without a session; no session starts for it."""


def get_issue_current_status(
    issue_number: int,
    cached_issues: dict[int, IssueData] | None = None,
    issue_manager: IssueManager | None = None,
) -> tuple[str | None, bool | None]:
    """Get current status label and open/closed state for an issue.

    Args:
        issue_number: GitHub issue number
        cached_issues: Pre-fetched issues dict (preferred, avoids API call)
        issue_manager: IssueManager for fallback API call (required if cached_issues missing)

    Returns:
        Tuple of (status_label, is_open) where:
        - status_label: Current status label or None if no status found
        - is_open: True if issue is open, False if closed, None if unknown
          (the live fetch failed)

    Raises:
        ValueError: If neither cached_issues nor issue_manager is provided.
        GitHubRateLimitError: If the live fetch hits a GitHub rate limit.
    """  # noqa: DOC502 - raised via raise_if_rate_limited
    # Try cache first
    if cached_issues is not None and issue_number in cached_issues:
        issue = cached_issues[issue_number]
        is_open = issue["state"] == "open"
        return get_issue_status(issue) or None, is_open

    # Fallback to API call
    if issue_manager is None:
        raise ValueError("Either cached_issues or issue_manager must be provided")

    try:
        found = issue_manager.find_issue(issue_number)
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        raise_if_rate_limited(e)
        logger.warning("Failed to get issue #%d status: %s", issue_number, e)
        return None, None
    if found is None:
        logger.warning("Issue #%d not found", issue_number)
        return None, None
    issue = found

    is_open = issue["state"] == "open"
    return get_issue_status(issue) or None, is_open


def is_issue_closed(
    session: VSCodeClaudeSession,
    cached_issues: dict[int, IssueData] | None = None,
) -> bool:
    """Check if session's issue is closed.

    Args:
        session: Session to check
        cached_issues: Pre-fetched issues dict (avoids API call if provided)

    Returns:
        True if issue is closed
    """
    repo_full_name = session["repo"]
    issue_number = session["issue_number"]

    logger.debug(
        "is_issue_closed: checking #%d in repo %s",
        issue_number,
        repo_full_name,
    )

    # Use cache if available, otherwise create manager for fallback
    if cached_issues is not None:
        _, is_open = get_issue_current_status(issue_number, cached_issues=cached_issues)
    else:
        repo_url = f"https://github.com/{repo_full_name}"
        issue_manager = IssueManager(repo_url=repo_url)
        _, is_open = get_issue_current_status(issue_number, issue_manager=issue_manager)

    if is_open is None:
        logger.warning(
            "State of issue #%d unknown, not treating it as closed", issue_number
        )
        return False
    return not is_open


def is_session_stale(
    session: VSCodeClaudeSession,
    cached_issues: dict[int, IssueData] | None = None,
) -> bool:
    """Check if session's issue status has changed.

    Args:
        session: Session to check
        cached_issues: Pre-fetched issues dict (avoids API call if provided)

    Returns:
        True if issue status differs from session status

    Note:
        Closed issues should be filtered out before calling this function.
        Open issues without status labels log a warning but are NOT marked stale.
    """
    repo_full_name = session["repo"]
    issue_number = session["issue_number"]
    session_status = session["status"]

    logger.debug(
        "is_session_stale: checking #%d in repo %s",
        issue_number,
        repo_full_name,
    )

    # Use cache if available, otherwise create manager for fallback
    if cached_issues is not None:
        current_status, is_open = get_issue_current_status(
            issue_number, cached_issues=cached_issues
        )
    else:
        repo_url = f"https://github.com/{repo_full_name}"
        issue_manager = IssueManager(repo_url=repo_url)
        current_status, is_open = get_issue_current_status(
            issue_number, issue_manager=issue_manager
        )

    if is_open is None:
        logger.warning("State of issue #%d unknown, not marking stale", issue_number)
        return False

    # Closed issues should be filtered out before this function is called
    if not is_open:
        logger.warning(
            "is_session_stale called on closed issue #%d - filter these out first",
            issue_number,
        )
        return True

    # If no status found on open issue, log warning but don't mark as stale
    if current_status is None:
        logger.warning(
            "Issue #%d is open but has no status label",
            issue_number,
        )
        return False

    return current_status != session_status


def get_folder_git_state(folder_path: Path) -> tuple[str, DirtyReason | None]:
    """Get the folder's git status and, when dirty, the first reason found.

    Local work that exists nowhere else makes a folder Dirty: uncommitted
    changes, commits not on any remote branch, or a non-empty stash. The
    reasons are checked in that order and the first hit wins. No network.

    Args:
        folder_path: Path to check

    Returns:
        ``(status, reason)``: status is one of "Clean", "Dirty", "Missing",
        "No Git", "Error"; reason is set only when the status is "Dirty".
    """
    if not folder_path.exists():
        return "Missing", None

    if not is_git_repository(folder_path):
        return "No Git", None

    status = get_working_tree_status(folder_path)
    if not status["success"]:
        # Never read a git failure as clean
        return "Error", None
    if not status["clean"]:
        return "Dirty", "uncommitted"

    try:
        reason = _local_work(folder_path)
    except Exception as e:  # pylint: disable=broad-exception-caught  # GitPython errors are not importable here
        logger.debug("Branch/stash check failed for %s: %s", folder_path, e)
        return "Error", None
    if reason is not None:
        return "Dirty", reason
    return "Clean", None


def _local_work(folder_path: Path) -> DirtyReason | None:
    """Return "unpushed" or "stash" for committed local work, else None.

    A gone upstream (``# branch.upstream`` without ``# branch.ab``) counts
    as pushed: the branch was merged and deleted on the remote.

    Args:
        folder_path: Path to a git repository with a clean working tree

    Returns:
        The dirty reason, or None when nothing is local only.
    """
    lines = git_status(
        folder_path, ["--porcelain=v2", "--branch", "--show-stash"]
    ).splitlines()
    ahead_behind = next((ln for ln in lines if ln.startswith("# branch.ab ")), None)
    has_upstream = any(ln.startswith("# branch.upstream ") for ln in lines)
    if ahead_behind is not None and ahead_behind.split()[2] != "+0":
        return "unpushed"
    if not has_upstream and (
        git_branch(folder_path, ["-r", "--contains", "HEAD"]) == "No branches found."
    ):
        return "unpushed"
    if any(ln.startswith("# stash ") for ln in lines):
        return "stash"
    return None


def get_folder_git_status(folder_path: Path) -> str:
    """Get git working directory status for display.

    Args:
        folder_path: Path to check

    Returns:
        One of: "Clean", "Dirty", "Missing", "No Git", "Error"
    """
    return get_folder_git_state(folder_path)[0]


def check_folder_dirty(folder_path: Path) -> bool:
    """Check if folder has uncommitted changes.

    Args:
        folder_path: Path to git repository

    Returns:
        True if there are uncommitted changes OR if status cannot be determined
        (conservative approach for backward compatibility)
    """
    status = get_folder_git_status(folder_path)
    # Only "Clean" means definitely not dirty
    # All other states (Dirty, Missing, No Git, Error) return True
    return status != "Clean"


def get_next_action(
    is_stale: bool,
    is_dirty: bool,
    is_vscode_running: bool,
    blocked_label: str | None = None,
    skip_reason: str | None = None,
) -> str:
    """Determine next action for a session.

    Args:
        is_stale: Whether issue status changed
        is_dirty: Whether folder has uncommitted changes
        is_vscode_running: Whether VSCode is still running
        blocked_label: If set, the ignore label blocking this issue (e.g., "blocked", "wait")
        skip_reason: If set, reason session cannot restart:
                     "No branch", "Dirty", "Git error", "Multi-branch"

    Returns:
        Action string like "(active)", "-> Restart", "!! No branch"
    """
    if is_vscode_running:
        return "(active)"

    # Check for skip reason (takes priority over blocked and stale)
    if skip_reason:
        return f"!! {skip_reason}"

    # Check for blocked label (takes priority over stale)
    if blocked_label is not None:
        if is_dirty:
            return "!! Manual"
        return f"Blocked ({blocked_label})"

    if is_stale:
        if is_dirty:
            return "!! Manual cleanup"
        return "-> Delete (with --cleanup)"

    return "-> Restart"


def display_status_table(
    sessions: list[VSCodeClaudeSession],
    eligible_issues: list[tuple[str, IssueData]],
    workspace_base: str,
    assessments: dict[str, SessionAssessment],
    repo_filter: str | None = None,
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
    issues_without_branch: set[tuple[str, int]] | None = None,
    untrusted_keys: set[tuple[str, int]] | None = None,
) -> None:
    """Print status table to stdout.

    Status is the always-on transparency surface and the 5th consumer of the
    assessment pipeline. Each session row renders its prebuilt
    :class:`SessionAssessment` (verdict + decision) instead of recomputing
    liveness / staleness / closed / next-action (R1), so the enriched
    ``VSCode``/``Next Action`` columns cannot drift from cleanup, restart, audit,
    or ``--explain``. WRITE-FREE: this path performs no ``sessions.json`` writes
    (the ``last_active`` advance lives in ``apply_assessments``).

    Args:
        sessions: Current sessions from JSON
        eligible_issues: Eligible issues not yet in sessions (repo_name, issue)
        workspace_base: Path to workspace directory (for soft-delete filtering)
        assessments: Folder-path -> :class:`SessionAssessment` map built once per
            run by ``build_assessments``. Session rows read this; the eligible
            issues below have no assessment and keep using ``get_next_action``.
        repo_filter: Optional repo name filter
        cached_issues_by_repo: Dict mapping repo_full_name to issues dict.
                               If provided, avoids API calls for staleness checks.
        issues_without_branch: Set of (repo_full_name, issue_number) tuples
                               for issues that require but lack a linked branch.
                               Used to show "-> Needs branch" indicator.
        untrusted_keys: Set of (repo_full_name, issue_number) tuples for
                        launchable issues whose body is not trusted. Marks
                        "-> Create and start" rows as review-only. No GitHub
                        calls are made here.

    Columns:
    - Repo
    - Issue
    - Status
    - Folder
    - Git (Clean/Dirty/Missing/No Git/Error)
    - VSCode (enriched with the winning liveness rule)
    - Next Action
    """
    # Load soft-delete registry to filter out deleted sessions
    to_be_deleted = load_to_be_deleted(workspace_base)

    rows = status_rows(
        sessions,
        assessments,
        eligible_issues,
        issues_without_branch or set(),
        untrusted_keys or set(),
        to_be_deleted,
        repo_filter=repo_filter,
    )

    headers = ["Repo", "Issue", "Status", "Folder", "Git", "VSCode", "Next Action"]
    table = [
        [
            row.repo_full_name.split("/")[-1],
            f"#{row.number}",
            row.status,
            Path(row.folder).name if row.folder else "-",
            row.git,
            row.vscode,
            row.action,
        ]
        for row in rows
    ]

    # Print table
    if table:
        widths = [max(map(len, column)) for column in zip(headers, *table, strict=True)]
        for line in [headers, ["-" * width for width in widths], *table]:
            cells = [c.ljust(w) for c, w in zip(line, widths, strict=True)]
            print("  ".join(cells).rstrip())
    else:
        print("No sessions or eligible issues found.")


def status_rows(  # noqa: C901  # complexity baseline, #1893
    sessions: list[VSCodeClaudeSession],
    assessments: dict[str, SessionAssessment],
    eligible_issues: list[tuple[str, IssueData]],
    issues_without_branch: set[tuple[str, int]],
    untrusted_keys: set[tuple[str, int]],
    to_be_deleted: set[str],
    *,
    repo_filter: str | None,
) -> list[StatusRow]:
    """Decide which status rows are listed and what each row's action is.

    No git or GitHub access and no writes. Session rows render their prebuilt
    :class:`SessionAssessment`; eligible issues without a session follow.

    Args:
        sessions: Current sessions from JSON
        assessments: Folder-path -> :class:`SessionAssessment` map. A session
            without an assessment is not listed.
        eligible_issues: Eligible issues (repo_full_name, issue)
        issues_without_branch: Keys of issues that require but lack a linked
            branch ("-> Needs branch")
        untrusted_keys: Keys of launchable issues whose body is not trusted
            ("-> Create and start" rows are marked review-only)
        to_be_deleted: Folder names in the soft-delete registry; their
            sessions are not listed
        repo_filter: Optional short repo name filter

    Returns:
        Session rows first, then eligible issues without a session.
    """
    rows: list[StatusRow] = []

    # Track session issue keys to identify eligible issues not in sessions
    session_keys: set[tuple[str, int]] = set()

    for session in sessions:
        folder_path = Path(session["folder"])

        # Skip soft-deleted sessions
        if folder_path.name in to_be_deleted:
            continue

        # Read the prebuilt assessment; never recompute liveness/staleness here.
        assessment = assessments.get(session["folder"])
        if assessment is None:
            # No assessment was built for this session (e.g. status was invoked
            # without one) - nothing to render.
            continue

        is_open = assessment.issue_state.is_open
        is_running = assessment.verdict.active
        folder_exists = assessment.signals.folder_exists

        # Skip closed issues with missing folder UNLESS the session is still live
        # (zombie state: an open window or a live process for a missing folder -
        # surface it for diagnosis).
        if not is_open and not is_running and not folder_exists:
            logger.debug(
                "Skipping closed issue #%d with missing folder",
                session["issue_number"],
            )
            continue

        repo_full = session["repo"]
        repo_short = repo_full.split("/")[-1] if "/" in repo_full else repo_full

        # Apply repo filter
        if repo_filter and repo_short != repo_filter:
            continue

        status = session["status"]

        # Status column: (Closed) prefix for closed issues, else show the current
        # GitHub status when the stored status is stale (status changed).
        if not is_open:
            status = f"(Closed) {status}"
        elif assessment.issue_state.is_stale:
            status = f"-> {assessment.issue_state.stale_target or status}"

        # Git column reads the status captured on the assessment at build time
        # (the SAME snapshot that fed ``decide``) instead of re-running git here,
        # so the table cannot drift from the decision and stays TOCTOU-free.
        git_status = assessment.git_status

        decided_action = assessment.decision.action

        # VSCode column: enrich with the winning liveness rule.
        if decided_action == SessionAction.INVESTIGATE_ZOMBIE:
            vscode_status = f"Running (zombie: {assessment.verdict.rule.value})"
        elif is_running:
            vscode_status = f"Running ({assessment.verdict.rule.value})"
        else:
            vscode_status = f"Closed ({assessment.verdict.rule.value})"

        # Next Action column: derived from the decided action; SKIP surfaces its
        # reason so the user sees why the session was held back.
        if decided_action == SessionAction.SKIP:
            next_action = f"!! {assessment.decision.reason}"
        else:
            next_action = ACTION_DISPLAY[decided_action]

        rows.append(
            StatusRow(
                repo_full_name=repo_full,
                number=session["issue_number"],
                folder=session["folder"],
                kind=decided_action,
                status=status,
                git=git_status,
                vscode=vscode_status,
                action=next_action,
            )
        )

        session_keys.add((session["repo"], session["issue_number"]))

    # Print eligible issues not in sessions
    for repo_name, issue in eligible_issues:
        # Skip if session exists for this issue
        # Use repo_name from the tuple since IssueData doesn't include repo
        if (repo_name, issue["number"]) in session_keys:
            continue

        # Extract short repo name for display
        repo_short = repo_name.split("/")[-1] if "/" in repo_name else repo_name

        # Apply repo filter
        if repo_filter and repo_short != repo_filter:
            continue

        key = (repo_name, issue["number"])
        status = get_issue_status(issue)

        # Check if issue needs branch but doesn't have one
        # Must check BOTH: status requires branch AND issue lacks one
        needs_branch = (
            status_requires_linked_branch(status) and key in issues_without_branch
        )

        kind: StatusRowKind
        if needs_branch:
            kind, action = "needs_branch", "-> Needs branch"
        elif not is_status_eligible_for_session(status):
            kind = "awaiting_merge"
            info = load_label_catalogue().status(status)
            action = (
                YOUR_TURN_ACTION
                if info is not None and info.internal_id == ISSUE_YOUR_TURN_ID
                else "(awaiting merge)"
            )
        elif key in untrusted_keys:
            kind = "create_untrusted"
            action = "-> Create and start (untrusted body: review-only)"
        else:
            kind, action = "create", "-> Create and start"

        rows.append(
            StatusRow(
                repo_full_name=repo_name,
                number=issue["number"],
                folder=None,
                kind=kind,
                status=status,
                git="-",
                vscode="-",
                action=action,
            )
        )

    return rows
