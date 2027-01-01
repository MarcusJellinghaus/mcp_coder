"""Tests for the pure decide layer.

Covers ``decide``, ``guard_reason``, ``decision_after_wait`` and ``would_delete``.

The decide layer owns the full git-status safety matrix and is the ONLY place
a destructive DELETE can be produced.
"""

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    CANT_CHECK_REASON,
    CONFIRMING_REASON,
    INACTIVE_CONFIRM_SECONDS,
    NO_STATUS_LABEL_REASON,
    NO_WINDOW_REASON,
    UNKNOWN_FACTS_REASON,
    IssueFacts,
    assess_issue_state,
    assess_session,
    decide,
    decision_after_wait,
    guard_reason,
    would_delete,
)
from mcp_coder.workflows.vscodeclaude.types import (
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
)
from tests.workflows.vscodeclaude.conftest import (
    NO_FLIP,
    make_active,
    make_eligible_state,
    make_inactive,
    make_issue_facts,
    make_signals,
    make_stale_state,
    make_transition,
)

_NO_WINDOW = make_inactive(LivenessRule.NO_WINDOW)
_LONG = INACTIVE_CONFIRM_SECONDS
_SHORT = INACTIVE_CONFIRM_SECONDS - 1


class TestDecideGuards:
    """Override (NO_WINDOW) and time guards on DELETE/RESTART."""

    @pytest.mark.parametrize(
        ("verdict", "eligible", "git_status", "inactive", "action", "reason"),
        [
            (make_inactive(), False, "Clean", _LONG, SessionAction.DELETE, None),
            (
                make_inactive(),
                False,
                "Clean",
                _SHORT,
                SessionAction.SKIP,
                CONFIRMING_REASON,
            ),
            (
                make_inactive(),
                False,
                "Clean",
                None,
                SessionAction.SKIP,
                CONFIRMING_REASON,
            ),
            (_NO_WINDOW, False, "Clean", _LONG, SessionAction.SKIP, NO_WINDOW_REASON),
            (make_inactive(), True, "Clean", _LONG, SessionAction.RESTART, None),
            (
                make_inactive(),
                True,
                "Clean",
                _SHORT,
                SessionAction.SKIP,
                CONFIRMING_REASON,
            ),
            (
                make_inactive(),
                True,
                "Clean",
                None,
                SessionAction.SKIP,
                CONFIRMING_REASON,
            ),
            (_NO_WINDOW, True, "Clean", _LONG, SessionAction.RESTART, None),
            (_NO_WINDOW, True, "Clean", None, SessionAction.SKIP, CONFIRMING_REASON),
            (make_inactive(), True, "Dirty", None, SessionAction.SKIP, "dirty"),
            (make_inactive(), False, "Dirty", None, SessionAction.SKIP, "dirty"),
            (_NO_WINDOW, True, "Dirty", None, SessionAction.SKIP, "dirty"),
            (_NO_WINDOW, False, "Dirty", None, SessionAction.SKIP, "dirty"),
            (
                make_inactive(LivenessRule.NO_ARTIFACTS),
                True,
                "Missing",
                None,
                SessionAction.REMOVE_MISSING,
                None,
            ),
            (
                make_inactive(LivenessRule.NO_ARTIFACTS),
                False,
                "Missing",
                None,
                SessionAction.REMOVE_MISSING,
                None,
            ),
        ],
    )
    def test_guard_matrix(
        self,
        verdict: LivenessVerdict,
        eligible: bool,
        git_status: str,
        inactive: float | None,
        action: SessionAction,
        reason: str | None,
    ) -> None:
        state = make_eligible_state() if eligible else make_stale_state()
        transition = make_transition(False, inactive)
        decision = decide(verdict, state, transition, git_status, False)
        assert decision.action == action
        assert decision.destructive is (action == SessionAction.DELETE)
        if reason is not None:
            assert decision.reason == reason

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (None, CONFIRMING_REASON),
            (0.0, CONFIRMING_REASON),
            (_SHORT, CONFIRMING_REASON),
            (_LONG, None),
            (_LONG * 10, None),
        ],
    )
    @pytest.mark.parametrize("action", [SessionAction.DELETE, SessionAction.RESTART])
    def test_time_guard(
        self, seconds: float | None, expected: str | None, action: SessionAction
    ) -> None:
        transition = make_transition(False, seconds)
        assert guard_reason(make_inactive(), transition, action) == expected

    @pytest.mark.parametrize("prior", [True, False, None])
    def test_prior_baseline_does_not_pass_the_guard(self, prior: bool | None) -> None:
        """Without a stamp the guard holds, whatever the prior baseline says."""
        transition = make_transition(prior, None)
        assert (
            guard_reason(make_inactive(), transition, SessionAction.DELETE)
            == CONFIRMING_REASON
        )

    def test_guard_reason_allows_long_inactive_no_match_delete(self) -> None:
        assert (
            guard_reason(
                make_inactive(), make_transition(False, _LONG), SessionAction.DELETE
            )
            is None
        )

    def test_no_window_delete_holds_even_when_user_requested(self) -> None:
        reason = guard_reason(
            _NO_WINDOW,
            make_transition(False, _LONG),
            SessionAction.DELETE,
            skip_time_guard=True,
        )
        assert reason == NO_WINDOW_REASON

    @pytest.mark.parametrize("action", [SessionAction.DELETE, SessionAction.RESTART])
    def test_skip_time_guard(self, action: SessionAction) -> None:
        transition = make_transition(None, None)
        assert (
            guard_reason(make_inactive(), transition, action, skip_time_guard=True)
            is None
        )

    @pytest.mark.parametrize(
        ("eligible", "action"),
        [(True, SessionAction.RESTART), (False, SessionAction.DELETE)],
    )
    def test_decide_skip_time_guard_acts_without_stamp(
        self, eligible: bool, action: SessionAction
    ) -> None:
        state = make_eligible_state() if eligible else make_stale_state()
        decision = decide(
            make_inactive(),
            state,
            make_transition(None, None),
            "Clean",
            False,
            skip_time_guard=True,
        )
        assert decision.action == action


_ELIGIBLE = make_eligible_state()
_BLOCKED = replace(_ELIGIBLE, dependency_blocked=True)


class TestDecideWindowsUncheckable:
    """Automatic DELETE/RESTART are held where windows can't be checked."""

    @pytest.mark.parametrize("inactive", [None, _SHORT, _LONG])
    @pytest.mark.parametrize("user_requested", [False, True])
    def test_delete_is_held(self, inactive: float | None, user_requested: bool) -> None:
        decision = decide(
            make_inactive(),
            make_stale_state(),
            make_transition(False, inactive),
            "Clean",
            False,
            user_requested=user_requested,
            skip_time_guard=user_requested,
            windows_uncheckable=True,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == CANT_CHECK_REASON
        assert decision.destructive is False

    @pytest.mark.parametrize("inactive", [None, _SHORT, _LONG])
    def test_restart_is_held(self, inactive: float | None) -> None:
        decision = decide(
            make_inactive(),
            _ELIGIBLE,
            make_transition(False, inactive),
            "Clean",
            False,
            windows_uncheckable=True,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == CANT_CHECK_REASON

    def test_user_requested_restart_passes(self) -> None:
        decision = decide(
            make_inactive(),
            _ELIGIBLE,
            make_transition(None, None),
            "Clean",
            False,
            user_requested=True,
            skip_time_guard=True,
            windows_uncheckable=True,
        )
        assert decision.action == SessionAction.RESTART

    @pytest.mark.parametrize(
        ("inactive", "action", "reason"),
        [
            (None, SessionAction.SKIP, CANT_CHECK_REASON),
            (_SHORT, SessionAction.SKIP, CANT_CHECK_REASON),
            (_LONG, SessionAction.HOLD, BLOCKED_BY_DEPENDENCY),
        ],
    )
    def test_blocked_restart_holds_after_the_wait(
        self, inactive: float | None, action: SessionAction, reason: str
    ) -> None:
        decision = decide(
            make_inactive(),
            _BLOCKED,
            make_transition(False, inactive),
            "Clean",
            False,
            windows_uncheckable=True,
        )
        assert decision.action == action
        assert decision.reason == reason

    @pytest.mark.parametrize(
        ("state", "git_status", "reason"),
        [
            (replace(_ELIGIBLE, unknown=True), "Clean", UNKNOWN_FACTS_REASON),
            (
                replace(_ELIGIBLE, no_status_label=True),
                "Clean",
                NO_STATUS_LABEL_REASON,
            ),
            (_ELIGIBLE, "Dirty", "dirty"),
        ],
        ids=["unknown facts", "no status label", "dirty"],
    )
    def test_earlier_skip_reasons_win(
        self, state: IssueState, git_status: str, reason: str
    ) -> None:
        decision = decide(
            make_inactive(),
            state,
            NO_FLIP,
            git_status,
            False,
            windows_uncheckable=True,
        )
        assert decision.reason == reason

    @pytest.mark.parametrize("inactive", [None, _LONG])
    @pytest.mark.parametrize("eligible", [True, False])
    def test_nothing_is_announced_while_held(
        self, inactive: float | None, eligible: bool
    ) -> None:
        assessment = _closed_session(
            eligible=eligible,
            inactive_seconds=inactive,
            windows_uncheckable=True,
        )
        assert assessment.decision.reason == CANT_CHECK_REASON
        decision = decision_after_wait(assessment)
        assert decision.action == SessionAction.SKIP
        assert decision.reason == CANT_CHECK_REASON
        assert would_delete(assessment) is False

    def test_blocked_session_announces_hold(self) -> None:
        assessment = _closed_session(
            eligible=True, dependency_blocked=True, windows_uncheckable=True
        )
        assert decision_after_wait(assessment).action == SessionAction.HOLD

    def test_assess_session_user_requested_restarts(self) -> None:
        assessment = _closed_session(
            eligible=True, windows_uncheckable=True, user_requested=True
        )
        assert assessment.decision.action == SessionAction.RESTART


class TestDecide:
    """The full git-status safety matrix + zombie/keep/restart actions."""

    def test_zombie_active_pid_folder_missing(self) -> None:
        decision = decide(
            make_active(LivenessRule.PID),
            make_eligible_state(),
            NO_FLIP,
            "Missing",
            False,
        )
        assert decision.action == SessionAction.INVESTIGATE_ZOMBIE
        assert decision.destructive is False

    @pytest.mark.parametrize(
        "rule,reason",
        [
            (LivenessRule.TITLE, "folder missing, window still open"),
            (LivenessRule.PID, "folder missing, process alive"),
            (LivenessRule.CMDLINE, "folder missing, process alive"),
        ],
    )
    def test_zombie_reason_names_signal(self, rule: LivenessRule, reason: str) -> None:
        decision = decide(
            make_active(rule), make_eligible_state(), NO_FLIP, "Missing", False
        )
        assert decision.action == SessionAction.INVESTIGATE_ZOMBIE
        assert decision.reason == reason

    def test_remove_missing_inactive_folder_missing(self) -> None:
        decision = decide(
            make_inactive(), make_stale_state(), NO_FLIP, "Missing", False
        )
        assert decision.action == SessionAction.REMOVE_MISSING
        assert decision.destructive is False

    def test_delete_inactive_stale_clean(self) -> None:
        decision = decide(make_inactive(), make_stale_state(), NO_FLIP, "Clean", False)
        assert decision.action == SessionAction.DELETE
        assert decision.destructive is True
        assert "status-05:bot-pickup" in decision.reason

    def test_skip_dirty(self) -> None:
        decision = decide(make_inactive(), make_stale_state(), NO_FLIP, "Dirty", False)
        assert decision.action == SessionAction.SKIP
        assert decision.reason == "dirty"
        assert decision.destructive is False

    def test_no_git_non_empty_skips_not_deletes(self) -> None:
        """DECISION 2 fix: weak evidence on a non-empty folder must NOT delete."""
        decision = decide(make_inactive(), make_stale_state(), NO_FLIP, "No Git", False)
        assert decision.action == SessionAction.SKIP
        assert decision.destructive is False

    def test_no_git_empty_deletes(self) -> None:
        decision = decide(make_inactive(), make_stale_state(), NO_FLIP, "No Git", True)
        assert decision.action == SessionAction.DELETE
        assert decision.destructive is True

    def test_error_non_empty_skips(self) -> None:
        decision = decide(make_inactive(), make_stale_state(), NO_FLIP, "Error", False)
        assert decision.action == SessionAction.SKIP
        assert decision.destructive is False

    def test_restart_inactive_clean_eligible(self) -> None:
        decision = decide(
            make_inactive(), make_eligible_state(), NO_FLIP, "Clean", False
        )
        assert decision.action == SessionAction.RESTART
        assert decision.destructive is False

    def test_keep_active_title_hit(self) -> None:
        decision = decide(
            make_active(LivenessRule.TITLE),
            make_eligible_state(),
            NO_FLIP,
            "Clean",
            False,
        )
        assert decision.action == SessionAction.KEEP_ACTIVE
        assert decision.destructive is False
        assert "title" in decision.reason


_NO_STATUS = replace(make_eligible_state(), no_status_label=True)


class TestDecideNoStatusLabel:
    """A RESTART for an issue without any status label becomes a SKIP."""

    def test_confirmed_inactive_clean_skips(self) -> None:
        decision = decide(make_inactive(), _NO_STATUS, NO_FLIP, "Clean", False)
        assert decision.action == SessionAction.SKIP
        assert decision.reason == NO_STATUS_LABEL_REASON
        assert decision.destructive is False

    def test_comes_before_the_time_guard(self) -> None:
        decision = decide(
            make_inactive(), _NO_STATUS, make_transition(None), "Clean", False
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == NO_STATUS_LABEL_REASON

    def test_user_requested_still_skips(self) -> None:
        decision = decide(
            make_inactive(),
            _NO_STATUS,
            make_transition(None),
            "Clean",
            False,
            user_requested=True,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == NO_STATUS_LABEL_REASON

    def test_dependency_blocked_holds_once_the_guard_passes(self) -> None:
        state = replace(_NO_STATUS, dependency_blocked=True)
        waiting = decide(make_inactive(), state, make_transition(None), "Clean", False)
        assert waiting.action == SessionAction.SKIP
        assert waiting.reason == CONFIRMING_REASON
        decision = decide(make_inactive(), state, NO_FLIP, "Clean", False)
        assert decision.action == SessionAction.HOLD
        assert decision.reason == BLOCKED_BY_DEPENDENCY

    @pytest.mark.parametrize(
        "facts",
        [
            make_issue_facts(is_closed=True),
            make_issue_facts(is_blocked=True, blocked_label="wait"),
        ],
        ids=["closed", "label-blocked"],
    )
    def test_delete_stays_delete(self, facts: IssueFacts) -> None:
        state = replace(assess_issue_state(facts), no_status_label=True)
        decision = decide(make_inactive(), state, NO_FLIP, "Clean", False)
        assert decision.action == SessionAction.DELETE
        assert decision.destructive is True

    def test_unknown_wins(self) -> None:
        state = replace(_NO_STATUS, unknown=True)
        decision = decide(make_inactive(), state, NO_FLIP, "Clean", False)
        assert decision.action == SessionAction.SKIP
        assert decision.reason == UNKNOWN_FACTS_REASON

    def test_decision_after_wait_skips(self) -> None:
        decision = decision_after_wait(
            _closed_session(eligible=True, no_status_label=True)
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == NO_STATUS_LABEL_REASON


class TestDestructiveInvariant:
    """No Decision is destructive unless git_status is Clean OR directory_empty."""

    def test_no_destructive_without_clean_or_empty(self) -> None:
        verdicts = [make_active(LivenessRule.PID), make_inactive()]
        states = [
            make_eligible_state(),
            make_stale_state(),
            assess_issue_state(make_issue_facts(is_closed=True)),
        ]
        statuses = ["Clean", "Dirty", "Missing", "No Git", "Error"]
        for verdict in verdicts:
            for state in states:
                for git_status in statuses:
                    for directory_empty in (True, False):
                        decision = decide(
                            verdict, state, NO_FLIP, git_status, directory_empty
                        )
                        if decision.destructive:
                            assert git_status == "Clean" or directory_empty is True, (
                                f"destructive with git_status={git_status} "
                                f"empty={directory_empty}"
                            )
                            assert decision.action == SessionAction.DELETE


def _closed_session(
    *,
    git_status: str = "Clean",
    no_window: bool = False,
    eligible: bool = False,
    unknown: bool = False,
    dependency_blocked: bool = False,
    no_status_label: bool = False,
    inactive_seconds: float | None = None,
    windows_uncheckable: bool = False,
    user_requested: bool = False,
) -> SessionAssessment:
    """A closed session: past grace, no title match, folder present."""
    signals = make_signals(
        title_authoritative=True,
        pid_alive=no_window,
        within_grace=False,
        inactive_seconds=inactive_seconds,
        windows_uncheckable=windows_uncheckable,
    )
    facts = make_issue_facts() if eligible else make_issue_facts(is_closed=True)
    if unknown:
        facts = replace(facts, unknown=True)
    if dependency_blocked:
        facts = replace(facts, dependency_blocked=True)
    if no_status_label:
        facts = replace(facts, no_status_label=True)
    return assess_session(
        folder="C:/work/issue-42",
        signals=signals,
        issue_facts=facts,
        git_status=git_status,
        directory_empty=False,
        prior_last_active=None,
        user_requested=user_requested,
    )


class TestWouldDelete:
    """Whether the launch cycle deletes a closed session once its guard passes."""

    def test_ineligible_clean_session(self) -> None:
        assessment = _closed_session()
        # The time guard holds the delete back until inactive long enough.
        assert assessment.decision.action == SessionAction.SKIP
        assert would_delete(assessment) is True

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"no_window": True},
            {"unknown": True},
            {"git_status": "Dirty"},
            {"eligible": True},
        ],
        ids=["no window", "unknown facts", "dirty", "eligible"],
    )
    def test_not_deleted(self, kwargs: dict[str, Any]) -> None:
        assert would_delete(_closed_session(**kwargs)) is False

    def test_no_window_verdict(self) -> None:
        assert _closed_session(no_window=True).verdict.rule == LivenessRule.NO_WINDOW


class TestDecisionAfterWait:
    """The decision once the time guard has passed; the other guards still apply."""

    def test_closed_clean_session_during_the_wait(self) -> None:
        assessment = _closed_session(inactive_seconds=60.0)
        assert assessment.decision.action == SessionAction.SKIP
        assert assessment.decision.reason == CONFIRMING_REASON
        decision = decision_after_wait(assessment)
        assert decision.action == SessionAction.DELETE
        assert decision.reason == "closed"
        assert decision.destructive is True

    def test_unknown_facts(self) -> None:
        decision = decision_after_wait(_closed_session(unknown=True))
        assert decision.action == SessionAction.SKIP
        assert decision.reason == UNKNOWN_FACTS_REASON

    def test_no_window_delete_candidate(self) -> None:
        decision = decision_after_wait(_closed_session(no_window=True))
        assert decision.action == SessionAction.SKIP
        assert decision.reason == NO_WINDOW_REASON

    def test_eligible_dependency_blocked_holds(self) -> None:
        decision = decision_after_wait(
            _closed_session(eligible=True, dependency_blocked=True)
        )
        assert decision.action == SessionAction.HOLD
        assert decision.reason == BLOCKED_BY_DEPENDENCY
