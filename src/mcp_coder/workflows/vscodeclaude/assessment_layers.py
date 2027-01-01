"""Assessment layers for vscodeclaude session state.

This module is the ``assess`` stage of the detect -> assess -> decide ->
render/apply pipeline. The layer functions (:func:`assess_liveness`,
:func:`assess_issue_state`, :func:`assess_transition`, :func:`decide`,
:func:`assess_session`) are PURE: they import only ``types`` (no
``sessions``/``psutil``/``win32``), so the rule matrix is unit-testable without
Windows.
"""

from dataclasses import dataclass

from ...workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY
from .types import (
    Decision,
    DetectionSignals,
    DirtyReason,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
)


@dataclass(frozen=True)
class IssueFacts:
    """Immutable issue inputs injected into the pure issue-state layer.

    Produced at the IO boundary (Step 5 ``_issue_facts``); kept separate from
    :class:`IssueState` so :func:`assess_issue_state` stays pure and unit-testable.
    """

    is_closed: bool
    is_stale: bool
    is_blocked: bool
    is_unassigned: bool
    is_ineligible: bool
    stale_target: str | None = None  # e.g. "status-05:bot-pickup" for the reason
    blocked_label: str | None = None  # matching ignore label, as written on the issue
    dependency_blocked: bool = False  # open native "blocked by" issue
    # The issue could not be loaded, on every path: no or empty cache, failed
    # or empty single fetch, empty issue, or unknown state.
    unknown: bool = False
    no_status_label: bool = False  # the issue has no ``status-*`` label at all


UNKNOWN_FACTS_REASON = "issue facts unknown"
NO_STATUS_LABEL_REASON = "no status label"


def assess_liveness(signals: DetectionSignals) -> LivenessVerdict:
    """Pure liveness verdict. Returns a frozen ``LivenessVerdict(active, rule)``.

    Ordering is the contract:

    - A title match always wins (``TITLE``).
    - A running setup process for the folder is next (``SETUP``), ahead of any
      title miss: it proves the session is open where titles cannot.
    - Past launch grace with an authoritative title, a title miss is decisive:
      ``NO_ARTIFACTS`` when the folder is gone, ``NO_WINDOW`` when only VSCode's
      shared main process still references the folder (pid/cmdline), else
      ``NO_MATCH``.
    - Otherwise pid -> cmdline -> folder-existence fallback. There is no
      folder-gone short-circuit before the title/pid checks, so a live process
      for a deleted folder stays reachable as the zombie precursor.

    Returns:
        A frozen :class:`LivenessVerdict` carrying ``active`` and the winning
        :class:`LivenessRule`.
    """
    if signals.title_match:
        return LivenessVerdict(active=True, rule=LivenessRule.TITLE)
    if signals.setup_match:
        return LivenessVerdict(active=True, rule=LivenessRule.SETUP)
    if signals.title_authoritative and not signals.within_grace:
        if not signals.folder_exists:
            return LivenessVerdict(active=False, rule=LivenessRule.NO_ARTIFACTS)
        if signals.pid_alive or signals.cmdline_match:
            return LivenessVerdict(active=False, rule=LivenessRule.NO_WINDOW)
        return LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH)
    if signals.pid_alive:
        return LivenessVerdict(active=True, rule=LivenessRule.PID)
    if signals.cmdline_match:
        return LivenessVerdict(active=True, rule=LivenessRule.CMDLINE)
    if not signals.folder_exists:
        return LivenessVerdict(active=False, rule=LivenessRule.NO_ARTIFACTS)
    return LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH)


def only_remembered_window(signals: DetectionSignals) -> bool:
    """Whether a remembered "listed" answer is all that makes the session active.

    Such a session may be force-deleted: the answer can be outdated, so the
    delete asks VS Code anew.

    Returns:
        True for a remembered window without a setup process, stored PID or
        command-line match.
    """
    return signals.window_remembered and not (
        signals.setup_match or signals.pid_alive or signals.cmdline_match
    )


def assess_issue_state(issue_facts: IssueFacts) -> IssueState:
    """Pure: classify the issue (open/stale/blocked/unassigned/eligible).

    Eligible means none of the disqualifiers (closed/stale/blocked/unassigned/
    ineligible) are set, i.e. the issue is a candidate for keep/restart rather
    than a destruction candidate. ``dependency_blocked`` is carried through but
    does not affect eligibility: a natively blocked session is kept, not deleted.

    Returns:
        A frozen :class:`IssueState` with the per-flag classification and the
        derived ``is_eligible``.
    """
    is_eligible = not (
        issue_facts.is_closed
        or issue_facts.is_stale
        or issue_facts.is_blocked
        or issue_facts.is_unassigned
        or issue_facts.is_ineligible
    )
    return IssueState(
        is_open=not issue_facts.is_closed,
        is_stale=issue_facts.is_stale,
        is_blocked=issue_facts.is_blocked,
        is_unassigned=issue_facts.is_unassigned,
        is_eligible=is_eligible,
        stale_target=issue_facts.stale_target,
        blocked_label=issue_facts.blocked_label,
        dependency_blocked=issue_facts.dependency_blocked,
        unknown=issue_facts.unknown,
        is_ineligible=issue_facts.is_ineligible,
        no_status_label=issue_facts.no_status_label,
    )


def assess_transition(
    prior_last_active: bool | None,
    verdict: LivenessVerdict,
    inactive_seconds: float | None = None,
) -> Transition:
    """Pure: the active->inactive flip flag plus the inactive duration.

    A ``None`` prior (never observed under the new system, e.g. a backfilled
    session) is a blind spot, so it can never be a flip. The flip and the
    prior baseline are for logs and the audit only; the time guard reads
    ``inactive_seconds``.

    Returns:
        A frozen :class:`Transition` whose ``flipped_to_inactive`` marks an
        active->inactive flip, carrying the ``prior_last_active`` baseline and
        the seconds since the session was first assessed inactive (``None``
        when not stamped).
    """
    flipped = prior_last_active is True and not verdict.active
    return Transition(
        flipped_to_inactive=flipped,
        prior_last_active=prior_last_active,
        inactive_seconds=inactive_seconds,
    )


def _ineligibility_reasons(issue_state: IssueState) -> str:
    """Join the reasons an issue is ineligible into one human/audit string.

    Returns:
        Comma-separated reason string (e.g. ``"stale, blocked (label: wait)"``),
        defaulting to ``"ineligible"`` when no specific reason applies.
    """
    reasons: list[str] = []
    if issue_state.is_stale:
        if issue_state.stale_target:
            reasons.append(f"stale ({issue_state.stale_target})")
        else:
            reasons.append("stale")
    if not issue_state.is_open:
        reasons.append("closed")
    if issue_state.is_blocked:
        if issue_state.blocked_label:
            reasons.append(f"blocked (label: {issue_state.blocked_label})")
        else:
            reasons.append("blocked")
    if issue_state.is_unassigned:
        reasons.append("unassigned")
    if not reasons:
        reasons.append("ineligible")
    return ", ".join(reasons)


NO_WINDOW_REASON = (
    "no window, but VSCode main process still references folder"
    " — close all VSCode windows to release it"
)
INACTIVE_CONFIRM_SECONDS = 300.0
"""Seconds a session must have been inactive before it is restarted/deleted."""

CONFIRMING_REASON = (
    f"inactive less than {int(INACTIVE_CONFIRM_SECONDS // 60)} min,"
    " waiting before acting"
)


CANT_CHECK_REASON = "can't check for an open window"


def _waited(transition: Transition) -> bool:
    """Whether the session has been inactive long enough for the time guard.

    Returns:
        ``False`` while ``inactive_seconds`` is not stamped or below
        :data:`INACTIVE_CONFIRM_SECONDS`.
    """
    seconds = transition.inactive_seconds
    return seconds is not None and seconds >= INACTIVE_CONFIRM_SECONDS


def guard_reason(
    verdict: LivenessVerdict,
    transition: Transition,
    action: SessionAction,
    *,
    skip_time_guard: bool = False,
) -> str | None:
    """Reason to hold back a DELETE/RESTART, or None if it may proceed.

    Two guards, shared by :func:`decide` and the ``.to_be_deleted`` retry loop:

    - Override guard: a ``NO_WINDOW`` verdict never deletes (the VSCode main
      process may still hold the folder). Applies even to user requests.
    - Time guard: DELETE/RESTART only once the session has been inactive for
      at least :data:`INACTIVE_CONFIRM_SECONDS` (``transition.inactive_seconds``;
      ``None`` = not stamped yet, held). ``skip_time_guard`` skips this guard.

    Returns:
        The SKIP reason, or ``None`` when the action may proceed.
    """
    if action == SessionAction.DELETE and verdict.rule == LivenessRule.NO_WINDOW:
        return NO_WINDOW_REASON
    if skip_time_guard or _waited(transition):
        return None
    return CONFIRMING_REASON


def decide(
    verdict: LivenessVerdict,
    issue_state: IssueState,
    transition: Transition,
    git_status: str,  # "Clean"|"Dirty"|"Missing"|"No Git"|"Error"
    directory_empty: bool,
    *,
    user_requested: bool = False,
    skip_time_guard: bool = False,
    windows_uncheckable: bool = False,
) -> Decision:
    """Pure: the decision matrix of :func:`_decide_unguarded`, then the checks.

    A DELETE or RESTART from :func:`_decide_unguarded` goes through these
    checks, in order:

    1. Unknown issue facts turn it into a SKIP with
       :data:`UNKNOWN_FACTS_REASON`.
    2. A RESTART for an issue without any ``status-*`` label and without an
       open native blocker becomes a SKIP with :data:`NO_STATUS_LABEL_REASON`,
       also with ``user_requested``. A DELETE is unchanged.
    3. With ``windows_uncheckable`` it becomes a SKIP with
       :data:`CANT_CHECK_REASON`: a DELETE always, a RESTART unless
       ``user_requested``. A natively blocked RESTART that has waited (or
       skips the time guard) is left to the HOLD below.
    4. :func:`guard_reason` may hold it back as a SKIP: the ``NO_WINDOW``
       override, or the time guard (inactive for less than
       :data:`INACTIVE_CONFIRM_SECONDS`), which ``skip_time_guard`` skips.
    5. A RESTART that passes the guards becomes HOLD when the issue has an
       open native blocker: the session is kept but not restarted until the
       blocker closes.

    Every other decision is unchanged, so a natively blocked session that is
    stale, closed, unassigned or label-blocked is still deleted. Existing SKIP
    reasons (dirty, unverified git status) keep precedence because those
    branches never return DELETE or RESTART. DELETE is still produced only in
    :func:`_decide_unguarded`.

    Returns:
        A frozen :class:`Decision` carrying the resolved :class:`SessionAction`,
        a human reason, and the ``destructive`` flag.
    """
    decision = _decide_unguarded(
        verdict, issue_state, transition, git_status, directory_empty
    )
    if decision.action not in (SessionAction.DELETE, SessionAction.RESTART):
        return decision
    if issue_state.unknown:
        return Decision(
            action=SessionAction.SKIP, reason=UNKNOWN_FACTS_REASON, destructive=False
        )
    if (
        decision.action == SessionAction.RESTART
        and issue_state.no_status_label
        and not issue_state.dependency_blocked
    ):
        return Decision(
            action=SessionAction.SKIP, reason=NO_STATUS_LABEL_REASON, destructive=False
        )
    hold_wins = (
        decision.action == SessionAction.RESTART
        and issue_state.dependency_blocked
        and (skip_time_guard or _waited(transition))
    )
    if (
        windows_uncheckable
        and not hold_wins
        and (decision.action == SessionAction.DELETE or not user_requested)
    ):
        return Decision(
            action=SessionAction.SKIP, reason=CANT_CHECK_REASON, destructive=False
        )
    reason = guard_reason(
        verdict, transition, decision.action, skip_time_guard=skip_time_guard
    )
    if reason is not None:
        return Decision(action=SessionAction.SKIP, reason=reason, destructive=False)
    if decision.action == SessionAction.RESTART and issue_state.dependency_blocked:
        return Decision(
            action=SessionAction.HOLD, reason=BLOCKED_BY_DEPENDENCY, destructive=False
        )
    return decision


def _decide_unguarded(
    verdict: LivenessVerdict,
    issue_state: IssueState,
    transition: Transition,
    git_status: str,  # "Clean"|"Dirty"|"Missing"|"No Git"|"Error"
    directory_empty: bool,
) -> Decision:
    """Pure: owns the FULL git-status safety matrix + zombie/keep/restart actions.

    DELETE is the ONLY destructive branch, and it requires ``git_status == "Clean"``
    OR ``directory_empty`` — never destruction on weak evidence ("No Git"/"Error"
    on a non-empty folder). This single place is covered by the invariant test.
    :func:`decide` applies the guards on top; this function does not.

    Returns:
        A frozen :class:`Decision` carrying the resolved :class:`SessionAction`,
        a human reason, and the ``destructive`` flag.
    """
    if verdict.active and git_status == "Missing":
        alive = (
            "window still open"
            if verdict.rule == LivenessRule.TITLE
            else "process alive"
        )
        return Decision(
            action=SessionAction.INVESTIGATE_ZOMBIE,
            reason=f"folder missing, {alive}",
            destructive=False,
        )
    if verdict.active:
        return Decision(
            action=SessionAction.KEEP_ACTIVE,
            reason=f"active ({verdict.rule.value})",
            destructive=False,
        )
    if git_status == "Missing":
        return Decision(
            action=SessionAction.REMOVE_MISSING,
            reason="folder missing",
            destructive=False,
        )
    if git_status == "Dirty":
        return Decision(action=SessionAction.SKIP, reason="dirty", destructive=False)
    if not issue_state.is_eligible:
        # Destruction candidate (stale/closed/blocked/unassigned/ineligible).
        if git_status == "Clean" or directory_empty:
            return Decision(
                action=SessionAction.DELETE,
                reason=_ineligibility_reasons(issue_state),
                destructive=True,  # the ONLY destructive branch
            )
        # "No Git"/"Error" on a NON-empty folder -> weak evidence: refuse to delete.
        return Decision(
            action=SessionAction.SKIP,
            reason=f"unverified git status ({git_status}), non-empty",
            destructive=False,
        )
    return Decision(
        action=SessionAction.RESTART, reason="restartable", destructive=False
    )


def decision_after_wait(assessment: SessionAssessment) -> Decision:
    """The decision once the 5-minute time guard has passed.

    Unknown facts, the NO_WINDOW guard, uncheckable windows and HOLD still
    apply; only the time guard is skipped. ``user_requested`` stays unset, so
    no automatic action is announced where it would be held. The hub's Session
    tooltip shows it during the wait, where ``assessment.decision`` is a SKIP
    with ``CONFIRMING_REASON``.

    Returns:
        A frozen :class:`Decision` from :func:`decide` with
        ``skip_time_guard=True``.
    """
    a = assessment
    return decide(
        a.verdict,
        a.issue_state,
        a.transition,
        a.git_status,
        a.signals.directory_empty,
        skip_time_guard=True,
        windows_uncheckable=a.signals.windows_uncheckable,
    )


def would_delete(assessment: SessionAssessment) -> bool:
    """Whether the launch cycle deletes this closed session once its guard passes.

    Returns:
        True when :func:`decision_after_wait` is DELETE; never for unknown
        facts or a ``NO_WINDOW`` verdict.
    """
    return decision_after_wait(assessment).action == SessionAction.DELETE


def assess_session(
    folder: str,
    signals: DetectionSignals,
    issue_facts: IssueFacts,
    git_status: str,
    directory_empty: bool,
    prior_last_active: bool | None,
    dirty_reason: DirtyReason | None = None,
    *,
    user_requested: bool = False,
) -> SessionAssessment:
    """Pure composer: liveness -> issue-state -> transition -> decision.

    Aggregates the four pure layers into one frozen :class:`SessionAssessment`
    that EMBEDS the typed sub-results, so cleanup and status can never disagree
    on the same snapshot. ``dirty_reason`` is carried along for display only;
    the decision reads ``git_status``. ``signals.inactive_seconds`` feeds the
    transition; ``user_requested`` skips the time guard in :func:`decide` and
    lets a RESTART through where windows can't be checked.

    Returns:
        A frozen :class:`SessionAssessment` embedding the verdict, issue-state,
        transition, and decision for the session.
    """
    verdict = assess_liveness(signals)
    issue_state = assess_issue_state(issue_facts)
    transition = assess_transition(prior_last_active, verdict, signals.inactive_seconds)
    decision = decide(
        verdict,
        issue_state,
        transition,
        git_status,
        directory_empty,
        user_requested=user_requested,
        skip_time_guard=user_requested,
        windows_uncheckable=signals.windows_uncheckable,
    )
    return SessionAssessment(
        folder=folder,
        signals=signals,
        verdict=verdict,
        issue_state=issue_state,
        transition=transition,
        decision=decision,
        git_status=git_status,
        dirty_reason=dirty_reason,
    )
