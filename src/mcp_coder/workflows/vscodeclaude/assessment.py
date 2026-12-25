"""IO side of the vscodeclaude session assessment.

The IssueFacts producer (:func:`_issue_facts`) is the one issue-data IO boundary
here: it reuses the cached-issue eligibility logic of ``get_stale_sessions`` so the
pure issue-state layer classifies issues identically to today's cleanup path.
"""

import logging
from collections.abc import Collection, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ...config.label_config import (
    LabelCatalogue,
    load_label_catalogue,
    status_labels,
)
from ...mcp_workspace_github import (
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...workflow_utils.issue_helpers import has_open_blocker
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .assessment_layers import IssueFacts, assess_session
from .audit import append_run, assessment_to_record
from .config import get_github_username
from .detection import capture_detection_snapshot, gather_signals
from .issues import (
    is_status_eligible_for_session,
)
from .sessions import load_sessions, save_sessions
from .status import get_folder_git_state, is_session_stale
from .types import (
    DetectionSignals,
    SessionAssessment,
    VSCodeClaudeSession,
)

logger = logging.getLogger(__name__)


_UNKNOWN_FACTS = IssueFacts(
    is_closed=False,
    is_stale=False,
    is_blocked=False,
    is_unassigned=False,
    is_ineligible=False,
    unknown=True,
)


def _github_username() -> str | None:
    """Return the GitHub username, or None if it is not configured."""
    try:
        return get_github_username()
    except ValueError as exc:
        raise_if_rate_limited(exc)
        logger.debug("GitHub username not configured, skipping assignment checks")
        return None


def build_assessments(
    sessions: list[VSCodeClaudeSession],
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
    *,
    fetch_missing: bool = True,
    decision_log_level: int = logging.INFO,
    user_requested: bool = False,
) -> dict[str, SessionAssessment]:
    """READ-ONLY builder: snapshot once, then gather + assess each session.

    Captures a single :class:`DetectionSnapshot` (R4: all detection caches at
    one instant, no age-skew), then per session: gathers signals, derives frozen
    :class:`IssueFacts` from the cache (with the individual-issue fallback), reads
    the git status, and composes a frozen :class:`SessionAssessment`. The prior
    ``last_active`` baseline is read from the session dict and threaded into the
    transition layer. Performs NO disk writes — every mutation lives in
    :func:`apply_assessments`, so read-only consumers (status) can call this
    safely.

    Args:
        sessions: Sessions to assess (typically ``load_sessions()["sessions"]``).
        cached_issues_by_repo: Optional pre-fetched issues for issue-state facts.
        fetch_missing: When True (default), an issue missing from the cache is
            fetched individually; without a cache the facts default to
            all-clear. When False, nothing is fetched: an issue missing from
            the cache gets unknown facts, which :func:`decide` never deletes,
            restarts or holds on.
        decision_log_level: Log level of the per-session decision line and the
            active->inactive flip line.
        user_requested: When True, the decisions skip the inactivity time
            guard (a user asked for the action); the ``NO_WINDOW`` override
            still applies.

    Returns:
        Mapping of each session's folder path to its :class:`SessionAssessment`.
    """
    snapshot = capture_detection_snapshot()

    labels = load_label_catalogue()
    # Without a cache, issue facts are not derived, so skip the GET /user call.
    github_username = _github_username() if cached_issues_by_repo else None

    assessments: dict[str, SessionAssessment] = {}
    for session in sessions:
        signals = gather_signals(session, snapshot)

        repo_issues = (cached_issues_by_repo or {}).get(session["repo"], {})
        cached_issue = repo_issues.get(session["issue_number"])
        # Mirror get_stale_sessions: issue-state facts (and the individual-issue
        # API fallback inside _issue_facts) are derived ONLY when a cache is
        # available. Without one, default to an all-clear (eligible) IssueFacts
        # so the read-only liveness projection stays network-free. Without
        # fetch_missing, a cache miss is unknown rather than fetched.
        if not fetch_missing and cached_issue is None:
            issue_facts = _UNKNOWN_FACTS
        elif cached_issues_by_repo:
            cached_for_stale_check = repo_issues if cached_issue is not None else None
            issue_facts = _issue_facts(
                session,
                cached_issue,
                github_username=github_username,
                labels=labels,
                cached_for_stale_check=cached_for_stale_check,
            )
        else:
            issue_facts = IssueFacts(
                is_closed=False,
                is_stale=False,
                is_blocked=False,
                is_unassigned=False,
                is_ineligible=False,
                stale_target=None,
            )

        git_status, dirty_reason = get_folder_git_state(Path(session["folder"]))

        assessment = assess_session(
            folder=session["folder"],
            signals=signals,
            issue_facts=issue_facts,
            git_status=git_status,
            directory_empty=signals.directory_empty,
            prior_last_active=session.get("last_active"),
            dirty_reason=dirty_reason,
            user_requested=user_requested,
        )
        assessments[session["folder"]] = assessment
        _log_assessment(session, signals, assessment, decision_log_level)
    return assessments


def _log_assessment(
    session: VSCodeClaudeSession,
    signals: DetectionSignals,
    assessment: SessionAssessment,
    level: int,
) -> None:
    """Emit the per-session decision line + per-signal debug + transition log.

    The one-glance post-mortem (#38): a single line at ``level`` carries the
    winning rule, the resolved action, the destructive bit, and the reason; the
    per-signal breakdown stays at ``logger.debug``. A true active->inactive flip
    is logged once at ``level`` (a ``None`` prior baseline is a blind spot,
    never a flip).
    """
    logger.log(
        level,
        "assess #%s: verdict=%s rule=%s -> action=%s destructive=%s reason=%s",
        session["issue_number"],
        assessment.verdict.active,
        assessment.verdict.rule.value,
        assessment.decision.action.value,
        assessment.decision.destructive,
        assessment.decision.reason,
    )
    logger.debug(
        "assess #%s signals: folder_exists=%s title=%s cmdline=%s pid_alive=%s "
        "found_pid=%s age=%.0fs within_grace=%s directory_empty=%s "
        "window_count=%s title_authoritative=%s",
        session["issue_number"],
        signals.folder_exists,
        signals.title_match,
        signals.cmdline_match,
        signals.pid_alive,
        signals.found_pid,
        signals.age_seconds,
        signals.within_grace,
        signals.directory_empty,
        signals.window_count,
        signals.title_authoritative,
    )
    if assessment.transition.flipped_to_inactive:
        logger.log(
            level,
            "Session #%s flipped active->inactive (was rule=%s)",
            session["issue_number"],
            session.get("last_active_rule"),
        )


def build_active_session_set(
    sessions: list[VSCodeClaudeSession],
) -> dict[str, bool]:
    """Build active-set snapshot (thin read-only wrapper over build_assessments).

    Computes one ``DetectionSnapshot`` and assesses every session, projecting the
    result onto the legacy ``dict[folder, bool]`` contract that the cleanup,
    restart, and status consumers still read. READ-ONLY: unlike the apply path
    this performs no ``sessions.json`` writes — the ``last_active`` advance lives
    in :func:`apply_assessments`.

    Returns:
        Mapping of each session's folder path to its liveness ``active`` bool.
    """
    return {
        folder: assessment.verdict.active
        for folder, assessment in build_assessments(sessions).items()
    }


def render_explain(assessments: dict[str, SessionAssessment]) -> str:
    """Render full per-session explanation blocks (on-demand transparency).

    One block per session, produced by the shared
    :meth:`SessionAssessment.to_explain` serializer (the same source feeding the
    audit trail and the enriched VSCode column, so the three surfaces cannot
    drift). Each block dumps the full ``DetectionSignals``, the winning liveness
    rule, the issue-state, transition flip, and the decision/action.

    Pure and READ-ONLY: it consumes the already-built assessments and performs no
    writes — consistent with status being write-free. It must NOT trigger
    :func:`apply_assessments`.

    Args:
        assessments: Folder -> assessment map from :func:`build_assessments`.

    Returns:
        Newline-separated explanation blocks (empty string when no sessions).
    """
    return "\n\n".join(assessment.to_explain() for assessment in assessments.values())


def _in_exclude(folder: str, exclude: Collection[str]) -> bool:
    """Tell whether ``folder`` is in ``exclude``.

    Returns:
        True when ``folder`` is in ``exclude`` as given or as ``str(Path(folder))``.
    """
    return folder in exclude or str(Path(folder)) in exclude


def stamp_inactive_since(
    assessments: Mapping[str, SessionAssessment],
    *,
    exclude: Collection[str] = frozenset(),
) -> bool:
    """Advance ``last_active``/``last_active_rule`` and write/clear ``inactive_since``.

    Loads the session store once and applies each assessment over the LIVE
    store — only surviving sessions are mutated (sessions deleted by
    cleanup/restart are gone from the store). The store is saved in ONE atomic
    write, and only when something in it changed.

    ``inactive_since`` drives the restart/delete time guard: an active session
    loses the stamp; an inactive one outside launch grace gets it once (an
    existing stamp is kept, so the inactive time keeps growing); an inactive
    one within grace is left unstamped.

    Args:
        assessments: Folder -> assessment map from :func:`build_assessments`.
        exclude: Folders left untouched, compared as given or normalised by
            ``str(Path(folder))``. A folder restarted in this run belongs here:
            its assessment predates the restart, which cleared the stamp.

    Returns:
        Whether any ``inactive_since`` was written or removed.
    """
    store = load_sessions()
    stamped = False
    dirty = False
    for session in store["sessions"]:
        assessment = assessments.get(session["folder"])
        if assessment is None or _in_exclude(session["folder"], exclude):
            continue
        active = assessment.verdict.active
        rule = assessment.verdict.rule.value
        if (
            session.get("last_active") != active
            or session.get("last_active_rule") != rule
        ):
            session["last_active"] = active
            session["last_active_rule"] = rule
            dirty = True
        if active and "inactive_since" in session:
            session.pop("inactive_since")
            stamped = dirty = True
        elif (
            not active
            and not assessment.signals.within_grace
            and "inactive_since" not in session
        ):
            session["inactive_since"] = datetime.now(UTC).isoformat()
            stamped = dirty = True
    if dirty:
        save_sessions(store)
    return stamped


def append_assessment_audit(
    assessments: Mapping[str, SessionAssessment],
    sessions: list[VSCodeClaudeSession],
) -> None:
    """Append one audit run block (records for sessions present in ``sessions``).

    The audit is sourced from ``assessments`` — the FULL set assessed at build
    time, threaded with the original ``sessions`` for repo/issue/status
    context — NOT from the reloaded store: cleanup/restart persist their
    deletions first, so sourcing it from the store would drop exactly the
    destructive ``delete``/``remove_missing`` records the trail exists to
    capture.

    Args:
        assessments: Folder -> assessment map from :func:`build_assessments`.
        sessions: The sessions assessed at build time (BEFORE cleanup/restart
            removed any).
    """
    sessions_by_folder = {s["folder"]: s for s in sessions}
    audit_records: list[dict[str, Any]] = [
        assessment_to_record(assessment, sessions_by_folder[folder])
        for folder, assessment in assessments.items()
        if folder in sessions_by_folder
    ]
    append_run(audit_records)


def apply_assessments(
    assessments: Mapping[str, SessionAssessment],
    sessions: list[VSCodeClaudeSession],
    *,
    write_audit: bool,
    exclude: Collection[str] = frozenset(),
) -> bool:
    """Apply-only: stamp the store, then append the audit when the run changed state.

    The single mutation point of the pipeline: :func:`stamp_inactive_since`,
    then :func:`append_assessment_audit` when the caller acted
    (``write_audit``) or a stamp was written or cleared. The audit keeps a
    fixed number of runs, so runs that changed nothing leave no block. The
    audit covers every assessment, ``exclude`` folders included. Read-only
    consumers (status) must NOT call this.

    Args:
        assessments: Folder -> assessment map from :func:`build_assessments`.
        sessions: The original sessions list assessed at build time (BEFORE
            cleanup/restart removed any). Supplies repo/issue/status for the audit
            records so deleted sessions still appear in the trail.
        write_audit: True when the caller acted (deleted, removed, restarted);
            the audit run block is then appended even without a stamp change.
        exclude: Folders the stamping leaves untouched (see
            :func:`stamp_inactive_since`).

    Returns:
        Whether a stamp was written or cleared.
    """
    stamped = stamp_inactive_since(assessments, exclude=exclude)
    if write_audit or stamped:
        append_assessment_audit(assessments, sessions)
    return stamped


def occupied_count(assessments: Mapping[str, SessionAssessment]) -> int:
    """Count the sessions holding a slot: active, or inactive but within launch grace.

    A just-launched session can assess as inactive during grace (its stored PID
    is the short-lived launcher), so it still holds its slot.

    Returns:
        The number of occupied session slots.
    """
    return sum(
        1
        for assessment in assessments.values()
        if assessment.verdict.active or assessment.signals.within_grace
    )


def _fetch_issue_individually(
    repo_full_name: str,
    issue_number: int,
) -> dict[int, IssueData] | None:
    """Individual-issue API fallback when a session issue is missing from cache.

    Mirrors ``get_stale_sessions``' fallback (cleanup.py): fetches through the
    caching layer with ``additional_issues=[issue_number]`` so the missing issue
    is populated without a double API round-trip.

    Returns:
        The fetched issues keyed by issue number, or ``None`` when the fetch
        fails.
    """
    try:
        repo_url = f"https://github.com/{repo_full_name}"
        issue_manager = IssueManager(repo_url=repo_url)
        fetched = get_all_cached_issues(
            RepoIdentifier.from_full_name(repo_full_name),
            issue_manager=issue_manager,
            additional_issues=[issue_number],
        )
        return {issue["number"]: issue for issue in fetched}
    except Exception as exc:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        raise_if_rate_limited(exc)
        logger.debug(
            "Failed to fetch issue #%d individually; skipping eligibility checks",
            issue_number,
        )
        return None


def _issue_facts(
    session: VSCodeClaudeSession,
    cached_issue: IssueData | None,
    *,
    github_username: str | None,
    labels: LabelCatalogue,
    cached_for_stale_check: dict[int, IssueData] | None,
) -> IssueFacts:
    """Derive frozen :class:`IssueFacts` from cached issue data.

    Replicates the eligibility logic of ``get_stale_sessions`` (cleanup.py):
    closed/blocked/ineligible/unassigned, plus ``is_session_stale`` — the inputs
    :func:`assess_issue_state` classifies. Reuses the existing helpers rather than
    re-implementing them.

    When ``cached_issue`` is ``None`` (the issue is missing from the cache) the
    individual-issue API fallback is invoked to populate it. Staleness is computed
    ONLY when the issue is not closed/blocked/unassigned/ineligible — calling
    ``is_session_stale`` on such an issue triggers a spurious staleness warning the
    current code explicitly guards against (cleanup.py short-circuit).

    Returns:
        A frozen :class:`IssueFacts` with the closed/stale/blocked/unassigned/
        ineligible flags and the optional stale target.
    """
    issue = cached_issue
    stale_cache = cached_for_stale_check

    # Individual-issue API fallback when the issue is missing from the cache.
    if issue is None:
        fetched_dict = _fetch_issue_individually(
            session["repo"], session["issue_number"]
        )
        if fetched_dict is not None:
            issue = fetched_dict.get(session["issue_number"])
            if issue is not None:
                stale_cache = fetched_dict

    is_closed = False
    is_blocked = False
    is_ineligible = False
    is_unassigned = False
    blocked_label: str | None = None
    dependency_blocked = False
    statuses: list[str] = []

    if issue is not None:
        # Issue is closed?
        is_closed = issue["state"] == "closed"
        # Has a blocked/ignore label?
        blocked_label = next(iter(labels.ignore_labels_on(issue["labels"])), None)
        is_blocked = blocked_label is not None
        # Kept out of the is_unassigned / is_stale guards below on purpose, so a
        # natively blocked session that is stale or unassigned is still deleted.
        dependency_blocked = has_open_blocker(issue)
        # Current status eligible for a session?
        statuses = status_labels(issue["labels"])
        if statuses:
            current_status = statuses[0]
            is_ineligible = not is_status_eligible_for_session(current_status)
            # Assignment only matters for open, eligible statuses — if the issue
            # is closed, blocked, or ineligible, assignment is irrelevant.
            if (
                github_username is not None
                and not is_closed
                and not is_blocked
                and not is_ineligible
                and is_status_eligible_for_session(current_status)
            ):
                is_unassigned = github_username not in issue["assignees"]

    # Short-circuit: compute staleness ONLY when the issue is otherwise eligible.
    # The ``and``-chain stops before ``is_session_stale`` for closed/blocked/
    # unassigned/ineligible issues, preserving the cleanup.py guard.
    is_stale = (
        not is_closed
        and not is_blocked
        and not is_unassigned
        and not is_ineligible
        and is_session_stale(session, cached_issues=stale_cache)
    )

    # Stale target for the reason string, derived exactly as cleanup.py does.
    stale_target: str | None = None
    if stale_cache is not None and statuses:
        stale_target = statuses[0]

    return IssueFacts(
        is_closed=is_closed,
        is_stale=is_stale,
        is_blocked=is_blocked,
        is_unassigned=is_unassigned,
        is_ineligible=is_ineligible,
        stale_target=stale_target,
        blocked_label=blocked_label,
        dependency_blocked=dependency_blocked,
        no_status_label=issue is not None and not statuses,
    )
