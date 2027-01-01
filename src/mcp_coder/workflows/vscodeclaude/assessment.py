"""IO side of the vscodeclaude session assessment.

:func:`_known_issue` finds the session's issue in the caller's cache (nothing
is fetched) and decides when the facts are unknown.
:func:`_issue_facts` then derives the facts from a loaded
issue with the cached-issue eligibility logic of ``get_stale_sessions``, so the
pure issue-state layer classifies issues identically to the cleanup path.
"""

import logging
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ...config.label_config import (
    LabelCatalogue,
    load_label_catalogue,
    status_labels,
)
from ...mcp_workspace_github import IssueData
from ...workflow_utils.issue_helpers import has_open_blocker
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .assessment_layers import (
    IssueFacts,
    assess_liveness,
    assess_session,
    decision_after_wait,
)
from .audit import append_run, assessment_to_record
from .config import get_github_username
from .detection import (
    DetectionSnapshot,
    capture_detection_snapshot,
    gather_signals,
    title_matches,
)
from .issues import (
    is_status_eligible_for_session,
)
from .macos_windows import (
    ASK_AGAIN_SECONDS,
    Answer,
    CodeStatus,
    check_window,
    forget,
    read_code_status,
    recall,
    remember,
)
from .sessions import load_sessions, save_sessions
from .status import get_folder_git_state, is_session_stale
from .types import (
    Decision,
    DetectionSignals,
    DirtyReason,
    SessionAction,
    SessionAssessment,
    VSCodeClaudeSession,
)
from .workspace import get_workspace_file_path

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


_ACTING = (SessionAction.DELETE, SessionAction.RESTART)
_STATUS_REUSE_SECONDS = 60.0
FAILED_ACTION_REASON = (
    f"waiting {int(ASK_AGAIN_SECONDS // 60)} min after a failed delete or restart"
)


class WindowAsker:
    """Asks VS Code for its windows before a session is acted on (macOS).

    ``code --status`` is started only through this class. Use one object per
    run: it reuses an answer for :data:`_STATUS_REUSE_SECONDS`.
    """

    def __init__(
        self,
        may_act: (Callable[[VSCodeClaudeSession, SessionAction], bool] | None) = None,
        *,
        force: bool = False,
    ) -> None:
        """Create the asker of one run.

        Args:
            may_act: Whether the run may do this action to the session; None
                allows every action.
            force: Ask for every "possibly open" session that isn't active,
                whatever its decision says and whatever is remembered: the user
                asked for the delete. ``may_act`` is not consulted.
        """
        self._may_act = may_act
        self._force = force
        self._cached: tuple[CodeStatus | None, float] | None = None

    def wants(
        self, session: VSCodeClaudeSession, assessment: SessionAssessment
    ) -> bool:
        """Whether this session's window has to be asked about now.

        True for a "possibly open" window about to be deleted or restarted: one
        with nothing remembered whose decision says so, or one last listed
        :data:`ASK_AGAIN_SECONDS` ago that would be acted on if it were gone.
        A forcing asker wants every "possibly open" window of an inactive
        session.

        Returns:
            Whether :meth:`ask` is needed for this session.
        """
        if assessment.signals.window_check != "possibly_open":
            return False
        if self._force:
            return not assessment.verdict.active
        remembered = recall(assessment.folder)
        if remembered is None:
            action = assessment.decision.action
        elif remembered[0] == Answer.LISTED and remembered[1] >= ASK_AGAIN_SECONDS:
            signals = replace(
                assessment.signals, title_match=False, window_remembered=False
            )
            unlisted = replace(
                assessment, signals=signals, verdict=assess_liveness(signals)
            )
            action = decision_after_wait(unlisted).action
        else:
            return False
        return action in _ACTING and (
            self._may_act is None or self._may_act(session, action)
        )

    def ask(self, snapshot: DetectionSnapshot) -> None:
        """Remember an answer for every stored "possibly open" session.

        A "not listed" answer never removes a failed-action wait: the question
        may be about another session.

        Args:
            snapshot: The run's snapshot, holding the macOS scan.
        """
        scan = snapshot.open_workspaces
        if scan is None:
            return
        for session in load_sessions()["sessions"]:
            folder = session["folder"]
            path = Path(folder)
            workspace_file = get_workspace_file_path(str(path.parent), path.name)
            if check_window(scan, workspace_file) != "possibly_open":
                continue
            # Without its workspace file a window can't be expected in the list.
            status = (
                self._status(scan.code_app) if _is_readable(workspace_file) else None
            )
            if status is not None and any(
                title_matches(title, session["issue_number"], session["repo"])
                for title in status.window_titles
            ):
                remember(folder, Answer.LISTED)
            elif status is not None and status.has_process_list:
                remembered = recall(folder)
                if remembered is None or remembered[0] != Answer.FAILED:
                    forget(folder)
            else:
                remember(folder, Answer.CANT_TELL)

    def _status(self, code_app: Path | None) -> CodeStatus | None:
        if (
            self._cached is None
            or time.monotonic() - self._cached[1] > _STATUS_REUSE_SECONDS
        ):
            status = read_code_status(code_app)
            self._cached = (status, time.monotonic())
        return self._cached[0]


def _is_readable(path: Path) -> bool:
    try:
        with path.open("rb"):
            return True
    except OSError:
        return False


def _hold_after_failure(assessment: SessionAssessment) -> SessionAssessment:
    """Turn a DELETE / RESTART into a SKIP while a failed action is remembered.

    Returns:
        The assessment, with the SKIP decision while the wait lasts.
    """
    if (
        assessment.signals.window_check is None
        or assessment.decision.action not in _ACTING
    ):
        return assessment
    remembered = recall(assessment.folder)
    if remembered is None or remembered[0] != Answer.FAILED:
        return assessment
    return replace(
        assessment,
        decision=Decision(
            action=SessionAction.SKIP, reason=FAILED_ACTION_REASON, destructive=False
        ),
    )


def build_assessments(
    sessions: list[VSCodeClaudeSession],
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
    *,
    decision_log_level: int = logging.INFO,
    user_requested: bool = False,
    window_asker: WindowAsker | None = None,
) -> dict[str, SessionAssessment]:
    """Snapshot once, then gather + assess each session.

    Captures a single :class:`DetectionSnapshot` (R4: all detection caches at
    one instant, no age-skew), then per session: gathers signals, derives frozen
    :class:`IssueFacts` from the cache, reads
    the git status, and composes a frozen :class:`SessionAssessment`. The prior
    ``last_active`` baseline is read from the session dict and threaded into the
    transition layer. Performs NO disk writes — every mutation lives in
    :func:`apply_assessments`, so read-only consumers (the hub) can call this
    safely. No issue is fetched and ``cached_issues_by_repo`` is not modified.

    Args:
        sessions: Sessions to assess (typically ``load_sessions()["sessions"]``).
        cached_issues_by_repo: Optional pre-fetched issues for issue-state facts.
            The facts are unknown (and :func:`decide` never deletes, restarts
            or holds on them) for no cache, an empty cache, an issue missing
            from it, an empty issue (``number`` 0), or a state other than
            ``open`` / ``closed``.
        decision_log_level: Log level of the per-session decision line and the
            active->inactive flip line.
        user_requested: When True, the decisions skip the inactivity time
            guard (a user asked for the action), and a RESTART is not held
            where windows can't be checked; the ``NO_WINDOW`` override still
            applies.
        window_asker: Passed by callers that act on the result. VS Code is
            asked about "possibly open" windows first, all sessions are
            assessed again with the answers, and a DELETE or RESTART after a
            failed action is held. None never asks.

    Returns:
        Mapping of each session's folder path to its :class:`SessionAssessment`.
    """
    snapshot = capture_detection_snapshot()

    labels = load_label_catalogue()
    # Without a cache, issue facts are not derived, so skip the GET /user call.
    github_username = _github_username() if cached_issues_by_repo else None

    # Read once per session; only the signals change when VS Code has answered.
    facts: dict[str, tuple[IssueFacts, str, DirtyReason | None]] = {}
    for session in sessions:
        found = _known_issue(session, cached_issues_by_repo)
        issue_facts = (
            _UNKNOWN_FACTS
            if found is None
            else _issue_facts(
                session, *found, github_username=github_username, labels=labels
            )
        )

        git_status, dirty_reason = get_folder_git_state(Path(session["folder"]))
        facts[session["folder"]] = (issue_facts, git_status, dirty_reason)

    def assess(session: VSCodeClaudeSession) -> SessionAssessment:
        signals = gather_signals(session, snapshot)
        issue_facts, git_status, dirty_reason = facts[session["folder"]]
        return assess_session(
            folder=session["folder"],
            signals=signals,
            issue_facts=issue_facts,
            git_status=git_status,
            directory_empty=signals.directory_empty,
            prior_last_active=session.get("last_active"),
            dirty_reason=dirty_reason,
            user_requested=user_requested,
        )

    assessments = {s["folder"]: assess(s) for s in sessions}
    if window_asker is not None:
        if any(window_asker.wants(s, assessments[s["folder"]]) for s in sessions):
            window_asker.ask(snapshot)
            assessments = {s["folder"]: assess(s) for s in sessions}
        assessments = {
            folder: _hold_after_failure(a) for folder, a in assessments.items()
        }
    for session in sessions:
        result = assessments[session["folder"]]
        _log_assessment(session, result.signals, result, decision_log_level)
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
        "window_count=%s title_authoritative=%s setup_match=%s "
        "windows_uncheckable=%s window_check=%s window_remembered=%s",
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
        signals.setup_match,
        signals.windows_uncheckable,
        signals.window_check,
        signals.window_remembered,
    )
    if assessment.transition.flipped_to_inactive:
        logger.log(
            level,
            "Session #%s flipped active->inactive (was rule=%s)",
            session["issue_number"],
            session.get("last_active_rule"),
        )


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
    one within grace is left unstamped. An inactive one whose window check is
    "can't tell" is left untouched, so time in which its window may be open
    does not count as inactive.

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
        if not active and assessment.signals.window_check == "cant_tell":
            continue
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


def _known_issue(
    session: VSCodeClaudeSession,
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None,
) -> tuple[IssueData, dict[int, IssueData]] | None:
    """The session's issue and its repo's issues, or None when the facts are unknown.

    The facts are unknown for no cache or an empty one, an issue missing from
    the cache (also when it has no entry for the session's repo), an empty
    issue (``number`` 0), or a state other than ``open`` / ``closed``.

    Returns:
        ``(issue, repo_issues)``, or ``None`` when the issue is not known.
    """
    if not cached_issues_by_repo:
        return None
    repo_issues = cached_issues_by_repo.get(session["repo"], {})
    issue = repo_issues.get(session["issue_number"])
    if (
        issue is None
        or issue["number"] == 0
        or issue["state"] not in ("open", "closed")
    ):
        return None
    return issue, repo_issues


def _issue_facts(
    session: VSCodeClaudeSession,
    issue: IssueData,
    repo_issues: dict[int, IssueData],
    *,
    github_username: str | None,
    labels: LabelCatalogue,
) -> IssueFacts:
    """Derive frozen :class:`IssueFacts` from a loaded issue.

    Replicates the eligibility logic of ``get_stale_sessions`` (cleanup.py):
    closed/blocked/ineligible/unassigned, plus ``is_session_stale`` — the inputs
    :func:`assess_issue_state` classifies. Reuses the existing helpers rather than
    re-implementing them. ``repo_issues`` is passed to ``is_session_stale`` as its
    cache, so it never makes a live call.

    Staleness is computed ONLY when the issue is not closed/blocked/unassigned/
    ineligible — calling ``is_session_stale`` on such an issue triggers a spurious
    staleness warning the cleanup path guards against (cleanup.py short-circuit).

    Returns:
        A frozen :class:`IssueFacts` with the closed/stale/blocked/unassigned/
        ineligible flags and the optional stale target.
    """
    is_ineligible = False
    is_unassigned = False

    is_closed = issue["state"] == "closed"
    blocked_label = next(iter(labels.ignore_labels_on(issue["labels"])), None)
    is_blocked = blocked_label is not None
    # Kept out of the is_unassigned / is_stale guards below on purpose, so a
    # natively blocked session that is stale or unassigned is still deleted.
    dependency_blocked = has_open_blocker(issue)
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
        and is_session_stale(session, cached_issues=repo_issues)
    )

    return IssueFacts(
        is_closed=is_closed,
        is_stale=is_stale,
        is_blocked=is_blocked,
        is_unassigned=is_unassigned,
        is_ineligible=is_ineligible,
        stale_target=statuses[0] if statuses else None,
        blocked_label=blocked_label,
        dependency_blocked=dependency_blocked,
        no_status_label=not statuses,
    )
