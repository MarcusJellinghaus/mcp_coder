"""Tests for the pure assessment layers and serializer.

Full rule matrix, no Windows — the #38 de-risker. The liveness rule order is
the contract: a title match always wins; past grace with an authoritative
title a miss is decisive (NO_WINDOW when only pid/cmdline still reference the
folder); otherwise pid -> cmdline -> folder-existence. The decide layer owns
the full git-status safety matrix and is the ONLY place a destructive DELETE
can be produced.
"""

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    CONFIRMING_REASON,
    INACTIVE_CONFIRM_SECONDS,
    NO_WINDOW_REASON,
    _ineligibility_reasons,
    assess_issue_state,
    assess_liveness,
    assess_session,
    assess_transition,
    decide,
    guard_reason,
    would_delete,
)
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
)
from tests.workflows.vscodeclaude.conftest import (
    NO_FLIP,
    make_active,
    make_eligible_state,
    make_inactive,
    make_issue_facts,
    make_sample_assessment,
    make_session,
    make_signals,
    make_stale_state,
    make_transition,
)


class TestAssessLiveness:
    """Full rule matrix for the pure liveness verdict."""

    def test_title_hit_cmdline_miss_restores_38(self) -> None:
        """Title positive wins even when cmdline misses (the #38 restore case)."""
        verdict = assess_liveness(
            make_signals(title_match=True, cmdline_match=False, pid_alive=False)
        )
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.TITLE)

    def test_bare_folder_cmdline_fallthrough(self) -> None:
        """Title miss + cmdline hit falls through to CMDLINE."""
        verdict = assess_liveness(
            make_signals(title_match=False, pid_alive=False, cmdline_match=True)
        )
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.CMDLINE)

    def test_pid_alive_only(self) -> None:
        """PID alive (title not authoritative, cmdline miss) yields ACTIVE(PID)."""
        verdict = assess_liveness(
            make_signals(title_match=False, pid_alive=True, cmdline_match=False)
        )
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.PID)

    def test_all_miss_folder_exists(self) -> None:
        """Everything misses but folder exists -> INACTIVE(NO_MATCH)."""
        verdict = assess_liveness(make_signals(folder_exists=True))
        assert verdict == LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH)

    def test_all_miss_folder_gone(self) -> None:
        """Everything misses and folder gone -> INACTIVE(NO_ARTIFACTS)."""
        verdict = assess_liveness(make_signals(folder_exists=False))
        assert verdict == LivenessVerdict(active=False, rule=LivenessRule.NO_ARTIFACTS)

    def test_zombie_precursor_folder_gone_pid_alive(self) -> None:
        """Folder gone but PID alive -> ACTIVE(PID): no folder-gone short-circuit."""
        verdict = assess_liveness(make_signals(folder_exists=False, pid_alive=True))
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.PID)

    def test_title_wins_over_pid_and_cmdline(self) -> None:
        """Title is authoritative even when pid and cmdline also match."""
        verdict = assess_liveness(
            make_signals(title_match=True, pid_alive=True, cmdline_match=True)
        )
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.TITLE)

    def test_pid_wins_over_cmdline(self) -> None:
        """PID precedes cmdline in the rule order."""
        verdict = assess_liveness(
            make_signals(title_match=False, pid_alive=True, cmdline_match=True)
        )
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.PID)

    def test_returns_frozen_verdict(self) -> None:
        """The verdict is a LivenessVerdict instance."""
        verdict = assess_liveness(make_signals(title_match=True))
        assert isinstance(verdict, LivenessVerdict)

    @pytest.mark.parametrize(
        ("authoritative", "within_grace", "signals", "expected"),
        [
            (True, False, {"pid_alive": True}, (False, LivenessRule.NO_WINDOW)),
            (True, False, {"cmdline_match": True}, (False, LivenessRule.NO_WINDOW)),
            (
                True,
                False,
                {"pid_alive": True, "folder_exists": False},
                (False, LivenessRule.NO_ARTIFACTS),
            ),
            (True, False, {}, (False, LivenessRule.NO_MATCH)),
            (True, True, {"pid_alive": True}, (True, LivenessRule.PID)),
            (True, True, {"cmdline_match": True}, (True, LivenessRule.CMDLINE)),
            (False, False, {"pid_alive": True}, (True, LivenessRule.PID)),
            (False, False, {"cmdline_match": True}, (True, LivenessRule.CMDLINE)),
            (
                True,
                False,
                {"title_match": True, "pid_alive": True},
                (True, LivenessRule.TITLE),
            ),
        ],
        ids=[
            "auth_past_grace_pid_is_no_window",
            "auth_past_grace_cmdline_is_no_window",
            "auth_past_grace_folder_missing_is_no_artifacts",
            "auth_past_grace_nothing_is_no_match",
            "auth_within_grace_pid_active",
            "auth_within_grace_cmdline_active",
            "not_auth_pid_active",
            "not_auth_cmdline_active",
            "auth_past_grace_title_match_active",
        ],
    )
    def test_title_authoritative_matrix(
        self,
        authoritative: bool,
        within_grace: bool,
        signals: dict[str, bool],
        expected: tuple[bool, LivenessRule],
    ) -> None:
        """Past grace an authoritative title miss is decisive; else fallback."""
        verdict = assess_liveness(
            make_signals(
                title_authoritative=authoritative,
                within_grace=within_grace,
                **signals,
            )
        )
        assert verdict == LivenessVerdict(active=expected[0], rule=expected[1])


class TestAssessIssueState:
    """Per-fact-combo mapping for the pure issue-state layer."""

    def test_eligible_when_all_clear(self) -> None:
        state = assess_issue_state(make_issue_facts())
        assert state.is_eligible is True
        assert state.is_open is True
        assert state.is_stale is False

    def test_closed_is_not_open_and_ineligible(self) -> None:
        state = assess_issue_state(make_issue_facts(is_closed=True))
        assert state.is_open is False
        assert state.is_eligible is False

    def test_stale_carries_target_and_is_ineligible(self) -> None:
        state = assess_issue_state(
            make_issue_facts(is_stale=True, stale_target="status-05:bot-pickup")
        )
        assert state.is_stale is True
        assert state.stale_target == "status-05:bot-pickup"
        assert state.is_eligible is False

    def test_blocked_is_ineligible(self) -> None:
        assert (
            assess_issue_state(make_issue_facts(is_blocked=True)).is_eligible is False
        )

    def test_unassigned_is_ineligible(self) -> None:
        assert (
            assess_issue_state(make_issue_facts(is_unassigned=True)).is_eligible
            is False
        )

    def test_ineligible_flag_is_ineligible(self) -> None:
        assert (
            assess_issue_state(make_issue_facts(is_ineligible=True)).is_eligible
            is False
        )

    def test_ineligible_flag_is_carried(self) -> None:
        """The status-ineligible fact is copied onto the issue state."""
        assert assess_issue_state(make_issue_facts(is_ineligible=True)).is_ineligible
        assert not assess_issue_state(make_issue_facts()).is_ineligible

    def test_dependency_blocked_stays_eligible(self) -> None:
        """An open native blocker alone does not make the issue ineligible."""
        state = assess_issue_state(make_issue_facts(dependency_blocked=True))
        assert state.is_eligible is True
        assert state.dependency_blocked is True

    def test_blocked_label_names_the_label_in_the_reason(self) -> None:
        state = assess_issue_state(
            make_issue_facts(is_blocked=True, blocked_label="wait")
        )
        assert state.blocked_label == "wait"
        assert _ineligibility_reasons(state) == "blocked (label: wait)"

    def test_blocked_without_label_keeps_plain_reason(self) -> None:
        state = assess_issue_state(make_issue_facts(is_blocked=True))
        assert _ineligibility_reasons(state) == "blocked"


class TestAssessTransition:
    """The active->inactive flip flag."""

    def test_prior_active_now_inactive_flips(self) -> None:
        transition = assess_transition(True, make_inactive())
        assert transition.flipped_to_inactive is True

    def test_prior_active_still_active_no_flip(self) -> None:
        transition = assess_transition(True, make_active())
        assert transition.flipped_to_inactive is False

    def test_prior_inactive_no_flip(self) -> None:
        transition = assess_transition(False, make_inactive())
        assert transition.flipped_to_inactive is False

    def test_none_prior_blind_spot_no_flip(self) -> None:
        transition = assess_transition(None, make_inactive())
        assert transition.flipped_to_inactive is False

    @pytest.mark.parametrize("prior", [True, False, None])
    def test_carries_prior_last_active(self, prior: bool | None) -> None:
        transition = assess_transition(prior, make_inactive())
        assert transition.prior_last_active is prior
        assert transition == make_transition(prior)

    @pytest.mark.parametrize("seconds", [None, 0.0, 120.0, INACTIVE_CONFIRM_SECONDS])
    def test_carries_inactive_seconds(self, seconds: float | None) -> None:
        transition = assess_transition(False, make_inactive(), seconds)
        assert transition.inactive_seconds == seconds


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
            user_requested=True,
        )
        assert reason == NO_WINDOW_REASON

    @pytest.mark.parametrize("action", [SessionAction.DELETE, SessionAction.RESTART])
    def test_user_requested_skips_time_guard(self, action: SessionAction) -> None:
        transition = make_transition(None, None)
        assert (
            guard_reason(make_inactive(), transition, action, user_requested=True)
            is None
        )

    @pytest.mark.parametrize(
        ("eligible", "action"),
        [(True, SessionAction.RESTART), (False, SessionAction.DELETE)],
    )
    def test_decide_user_requested_acts_without_stamp(
        self, eligible: bool, action: SessionAction
    ) -> None:
        state = make_eligible_state() if eligible else make_stale_state()
        decision = decide(
            make_inactive(),
            state,
            make_transition(None, None),
            "Clean",
            False,
            user_requested=True,
        )
        assert decision.action == action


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


class TestAssessSession:
    """The pure composer aggregating the four layers."""

    def test_transition_flips_via_composer(self) -> None:
        signals = make_signals(title_match=False, folder_exists=True)
        assessment = assess_session(
            folder="C:/work/issue-42",
            signals=signals,
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=True,
        )
        assert assessment.transition.flipped_to_inactive is True

    def test_none_prior_no_flip_via_composer(self) -> None:
        signals = make_signals(title_match=False, folder_exists=True)
        assessment = assess_session(
            folder="C:/work/issue-42",
            signals=signals,
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )
        assert assessment.transition.flipped_to_inactive is False

    @pytest.mark.parametrize("seconds", [None, 42.0])
    def test_copies_inactive_seconds_into_transition(
        self, seconds: float | None
    ) -> None:
        assessment = assess_session(
            folder="C:/work/issue-42",
            signals=make_signals(inactive_seconds=seconds),
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=False,
        )
        assert assessment.transition.inactive_seconds == seconds

    def test_user_requested_restarts_without_stamp(self) -> None:
        kwargs: dict[str, Any] = {
            "folder": "C:/work/issue-42",
            "signals": make_signals(),
            "issue_facts": make_issue_facts(),
            "git_status": "Clean",
            "directory_empty": False,
            "prior_last_active": None,
        }
        assert assess_session(**kwargs).decision.action == SessionAction.SKIP
        requested = assess_session(**kwargs, user_requested=True)
        assert requested.decision.action == SessionAction.RESTART

    def test_embeds_all_four_sub_results(self) -> None:
        assessment = assess_session(
            folder="C:/work/issue-42",
            signals=make_signals(title_match=True),
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )
        assert isinstance(assessment, SessionAssessment)
        assert isinstance(assessment.verdict, LivenessVerdict)
        assert isinstance(assessment.issue_state, IssueState)
        assert isinstance(assessment.transition, Transition)
        assert isinstance(assessment.decision, Decision)


def _closed_session(
    *,
    git_status: str = "Clean",
    no_window: bool = False,
    eligible: bool = False,
    unknown: bool = False,
) -> SessionAssessment:
    """A closed session: past grace, no title match, folder present."""
    signals = make_signals(
        title_authoritative=True, pid_alive=no_window, within_grace=False
    )
    facts = make_issue_facts() if eligible else make_issue_facts(is_closed=True)
    if unknown:
        facts = replace(facts, unknown=True)
    return assess_session(
        folder="C:/work/issue-42",
        signals=signals,
        issue_facts=facts,
        git_status=git_status,
        directory_empty=False,
        prior_last_active=None,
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


class TestSerializer:
    """The single serializer feeding audit / --explain / VSCode column."""

    def test_to_audit_record_flattens(self) -> None:
        assessment = assess_session(
            folder="C:/work/issue-42",
            signals=make_signals(title_match=True, found_pid=99),
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )
        record = assessment.to_audit_record(make_session())
        assert record["verdict"]["rule"] == "title"
        assert record["decision"]["action"] == SessionAction.KEEP_ACTIVE.value
        assert record["signals"]["found_pid"] == 99
        assert record["repo"] == "owner/repo"
        assert record["issue_number"] == 42

    def test_to_explain_contains_rule_and_action(self) -> None:
        assessment = assess_session(
            folder="C:/work/issue-42",
            signals=make_signals(title_match=True),
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )
        text = assessment.to_explain()
        assert "title" in text
        assert SessionAction.KEEP_ACTIVE.value in text

    def test_flatten_and_explain_show_blocker_fields(self) -> None:
        sample = make_sample_assessment()
        assessment = replace(
            sample,
            issue_state=replace(
                sample.issue_state, dependency_blocked=True, blocked_label="wait"
            ),
        )
        issue_state = assessment._flatten()["issue_state"]
        assert issue_state["dependency_blocked"] is True
        assert issue_state["blocked_label"] == "wait"
        assert "dependency_blocked: True" in assessment.to_explain()
