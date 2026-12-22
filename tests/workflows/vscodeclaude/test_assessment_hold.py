"""Tests for the HOLD decision: an eligible session with an open native blocker.

A RESTART for a natively blocked issue becomes HOLD after the guard; every other
decision (guard SKIP, DELETE, KEEP_ACTIVE, SKIP dirty, ...) is unchanged.
"""

from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY
from mcp_coder.workflows.vscodeclaude.assessment import _issue_facts
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    CONFIRMING_REASON,
    INACTIVE_CONFIRM_SECONDS,
    assess_issue_state,
    decide,
)
from mcp_coder.workflows.vscodeclaude.types import Decision, IssueState, SessionAction
from tests.github_factories import BLOCKER_CASES, make_issue_data
from tests.workflows.vscodeclaude.conftest import (
    NO_FLIP,
    make_active,
    make_inactive,
    make_issue_facts,
    make_session,
    make_transition,
)

_STALE = "mcp_coder.workflows.vscodeclaude.assessment.is_session_stale"


def _dependency_blocked_state(**overrides: Any) -> IssueState:
    """IssueState for an issue with an open native blocker plus ``overrides``."""
    return assess_issue_state(make_issue_facts(dependency_blocked=True, **overrides))


class TestDecideHold:
    """``decide()`` turns a natively blocked RESTART into HOLD."""

    def test_eligible_dependency_blocked_is_hold(self) -> None:
        """Inactive, clean, eligible and natively blocked -> HOLD, not destructive."""
        decision = decide(
            make_inactive(), _dependency_blocked_state(), NO_FLIP, "Clean", False
        )
        assert decision == Decision(
            action=SessionAction.HOLD,
            reason="blocked by dependency",
            destructive=False,
        )

    @pytest.mark.parametrize("seconds", [None, INACTIVE_CONFIRM_SECONDS - 1])
    def test_guard_skip_wins_over_hold(self, seconds: float | None) -> None:
        """Not inactive long enough -> the guard's SKIP, not HOLD."""
        decision = decide(
            make_inactive(),
            _dependency_blocked_state(),
            make_transition(False, seconds),
            "Clean",
            False,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == CONFIRMING_REASON

    @pytest.mark.parametrize(
        "overrides",
        [
            pytest.param({"is_blocked": True, "blocked_label": "blocked"}, id="label"),
            pytest.param({"is_stale": True}, id="stale"),
            pytest.param({"is_closed": True}, id="closed"),
            pytest.param({"is_unassigned": True}, id="unassigned"),
        ],
    )
    def test_ineligible_dependency_blocked_is_still_deleted(
        self, overrides: dict[str, Any]
    ) -> None:
        """A natively blocked but otherwise ineligible session is deleted."""
        decision = decide(
            make_inactive(),
            _dependency_blocked_state(**overrides),
            NO_FLIP,
            "Clean",
            False,
        )
        assert decision.action == SessionAction.DELETE
        assert decision.destructive is True

    def test_label_blocked_delete_reason_names_label(self) -> None:
        """The label case's DELETE reason names the label."""
        decision = decide(
            make_inactive(),
            _dependency_blocked_state(is_blocked=True, blocked_label="blocked"),
            NO_FLIP,
            "Clean",
            False,
        )
        assert decision.reason == "blocked (label: blocked)"

    def test_active_is_keep_active(self) -> None:
        """An active session is kept active."""
        decision = decide(
            make_active(), _dependency_blocked_state(), NO_FLIP, "Clean", False
        )
        assert decision.action == SessionAction.KEEP_ACTIVE

    def test_dirty_is_skip(self) -> None:
        """A dirty folder is skipped as dirty."""
        decision = decide(
            make_inactive(), _dependency_blocked_state(), NO_FLIP, "Dirty", False
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == "dirty"

    def test_missing_is_remove_missing(self) -> None:
        """A missing folder is removed from tracking."""
        decision = decide(
            make_inactive(), _dependency_blocked_state(), NO_FLIP, "Missing", False
        )
        assert decision.action == SessionAction.REMOVE_MISSING

    def test_active_missing_is_investigate_zombie(self) -> None:
        """An active session with a missing folder is a zombie."""
        decision = decide(
            make_active(), _dependency_blocked_state(), NO_FLIP, "Missing", False
        )
        assert decision.action == SessionAction.INVESTIGATE_ZOMBIE

    def test_ineligible_no_git_non_empty_is_skip_unverified(self) -> None:
        """Weak git evidence on a non-empty folder is never deleted."""
        decision = decide(
            make_inactive(),
            _dependency_blocked_state(is_stale=True),
            NO_FLIP,
            "No Git",
            False,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == "unverified git status (No Git), non-empty"

    def test_not_dependency_blocked_is_restart(self) -> None:
        """Without a native blocker the eligible session restarts."""
        decision = decide(
            make_inactive(),
            assess_issue_state(make_issue_facts()),
            NO_FLIP,
            "Clean",
            False,
        )
        assert decision.action == SessionAction.RESTART


@pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
@patch(_STALE, return_value=False)
def test_issue_data_to_decision(
    mock_stale: object,
    extra_labels: list[str],
    fields: dict[str, Any],
    reason: str | None,
) -> None:
    """Issue data -> facts -> state -> decision for every blocker case."""
    issue = make_issue_data(
        number=42,
        labels=["status-07:code-review", *extra_labels],
        assignees=["testuser"],
        url="",
        **fields,
    )
    facts = _issue_facts(
        make_session(),
        issue,
        github_username="testuser",
        labels=load_label_catalogue(),
        cached_for_stale_check={42: issue},
    )
    decision = decide(
        make_inactive(), assess_issue_state(facts), NO_FLIP, "Clean", False
    )

    if extra_labels:
        expected = SessionAction.DELETE
    elif reason == BLOCKED_BY_DEPENDENCY:
        expected = SessionAction.HOLD
    else:
        expected = SessionAction.RESTART
    assert decision.action == expected
