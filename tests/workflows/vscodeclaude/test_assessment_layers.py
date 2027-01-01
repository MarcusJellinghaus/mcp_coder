"""Tests for the pure assessment layers and serializer.

Full rule matrix, no Windows — the #38 de-risker. The liveness rule order is
the contract: a title match always wins; past grace with an authoritative
title a miss is decisive (NO_WINDOW when only pid/cmdline still reference the
folder); otherwise pid -> cmdline -> folder-existence.
"""

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    INACTIVE_CONFIRM_SECONDS,
    _ineligibility_reasons,
    assess_issue_state,
    assess_liveness,
    assess_session,
    assess_transition,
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
    make_active,
    make_inactive,
    make_issue_facts,
    make_sample_assessment,
    make_session,
    make_signals,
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

    def test_setup_wins_over_authoritative_title_miss(self) -> None:
        """A running setup process is active even when no window title binds."""
        verdict = assess_liveness(
            make_signals(setup_match=True, title_authoritative=True)
        )
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.SETUP)

    def test_title_wins_over_setup(self) -> None:
        verdict = assess_liveness(make_signals(title_match=True, setup_match=True))
        assert verdict == LivenessVerdict(active=True, rule=LivenessRule.TITLE)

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


class TestSerializer:
    """The single serializer feeding audit / Next Action tooltip."""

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
        assert record["signals"]["setup_match"] is False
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
