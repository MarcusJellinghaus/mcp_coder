"""Tests for the IO-boundary IssueFacts producer (``_issue_facts``).

Cached issue data -> frozen IssueFacts. Mirrors ``get_stale_sessions``
eligibility incl. the staleness short-circuit (closed/blocked/unassigned/
ineligible never reach ``is_session_stale``) and the individual-issue API
fallback when the issue is missing from the cache.
"""

from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.assessment import (
    _issue_facts as _produce_issue_facts,
)
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    IssueFacts,
    assess_issue_state,
    decide,
)
from mcp_coder.workflows.vscodeclaude.types import SessionAction, VSCodeClaudeSession
from tests.github_factories import BLOCKER_CASES, make_issue_data
from tests.workflows.vscodeclaude.conftest import NO_FLIP, make_inactive, make_session

_STALE = "mcp_coder.workflows.vscodeclaude.assessment.is_session_stale"
_GET_ALL = "mcp_coder.workflows.vscodeclaude.assessment.get_all_cached_issues"
_ISSUE_MANAGER = "mcp_coder.workflows.vscodeclaude.assessment.IssueManager"
_REPO_ID = "mcp_coder.workflows.vscodeclaude.assessment.RepoIdentifier"


def _make_issue(
    *,
    number: int = 42,
    state: str = "open",
    labels: list[str] | None = None,
    assignees: list[str] | None = None,
) -> IssueData:
    """Build a minimal IssueData for the IssueFacts producer tests."""
    return make_issue_data(
        number=number,
        title="Test issue",
        state=state,
        labels=labels if labels is not None else [],
        assignees=assignees if assignees is not None else [],
        url="",
    )


class TestIssueFacts:
    """The IO-boundary producer: cached issue data -> frozen IssueFacts.

    Mirrors ``get_stale_sessions`` eligibility incl. the staleness short-circuit
    (closed/blocked/unassigned/ineligible never reach ``is_session_stale``) and
    the individual-issue API fallback when the issue is missing from the cache.
    """

    @patch(_STALE)
    def test_closed_issue_short_circuits_stale(self, mock_stale: object) -> None:
        """Closed issue maps to is_closed and never calls is_session_stale."""
        issue = _make_issue(state="closed", labels=["status-07:code-review"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_closed is True
        assert facts.is_stale is False
        mock_stale.assert_not_called()  # type: ignore[attr-defined]

    @patch(_STALE)
    def test_blocked_short_circuits_stale(self, mock_stale: object) -> None:
        """A matching ignore label sets is_blocked and short-circuits staleness."""
        issue = _make_issue(labels=["status-07:code-review", "blocked"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_blocked is True
        assert facts.is_stale is False
        mock_stale.assert_not_called()  # type: ignore[attr-defined]

    @patch(_STALE)
    def test_ineligible_status_short_circuits_stale(self, mock_stale: object) -> None:
        """A bot/ineligible status sets is_ineligible and short-circuits staleness."""
        issue = _make_issue(labels=["status-02:awaiting-planning"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_ineligible is True
        assert facts.is_stale is False
        mock_stale.assert_not_called()  # type: ignore[attr-defined]

    @patch(_STALE)
    def test_unassigned_short_circuits_stale(self, mock_stale: object) -> None:
        """An eligible open issue with the user removed sets is_unassigned."""
        issue = _make_issue(labels=["status-07:code-review"], assignees=[])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_unassigned is True
        assert facts.is_stale is False
        mock_stale.assert_not_called()  # type: ignore[attr-defined]

    @patch(_STALE, return_value=True)
    def test_eligible_issue_calls_stale(self, mock_stale: object) -> None:
        """Eligible, assigned, open issue reaches is_session_stale; result flows."""
        issue = _make_issue(labels=["status-07:code-review"], assignees=["testuser"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        mock_stale.assert_called_once()  # type: ignore[attr-defined]
        assert facts.is_stale is True
        assert facts.stale_target == "status-07:code-review"

    @patch(_STALE, return_value=False)
    def test_eligible_not_stale_carries_through(self, mock_stale: object) -> None:
        """When is_session_stale returns False the facts are all-clear (eligible)."""
        issue = _make_issue(labels=["status-07:code-review"], assignees=["testuser"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        mock_stale.assert_called_once()  # type: ignore[attr-defined]
        assert facts.is_stale is False
        assert facts == IssueFacts(
            is_closed=False,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_ineligible=False,
            stale_target="status-07:code-review",
        )

    @patch(_STALE, return_value=False)
    @patch(_REPO_ID)
    @patch(_ISSUE_MANAGER)
    @patch(_GET_ALL)
    def test_missing_from_cache_triggers_fallback(
        self,
        mock_get_all: object,
        mock_issue_manager: object,
        mock_repo_id: object,
        mock_stale: object,
    ) -> None:
        """Issue missing from cache -> individual-issue API fallback is invoked."""
        issue = _make_issue(labels=["status-07:code-review"], assignees=["testuser"])
        mock_get_all.return_value = [issue]  # type: ignore[attr-defined]
        facts = _produce_issue_facts(
            make_session(),
            None,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check=None,
        )
        mock_get_all.assert_called_once()  # type: ignore[attr-defined]
        _, kwargs = mock_get_all.call_args  # type: ignore[attr-defined]
        assert kwargs["additional_issues"] == [42]
        # The fetched issue flows through into the facts.
        assert facts.is_closed is False
        assert facts.stale_target == "status-07:code-review"

    @patch(_STALE, return_value=False)
    @patch(_REPO_ID)
    @patch(_ISSUE_MANAGER)
    @patch(_GET_ALL, side_effect=RuntimeError("network down"))
    def test_fallback_failure_leaves_facts_clear(
        self,
        mock_get_all: object,
        mock_issue_manager: object,
        mock_repo_id: object,
        mock_stale: object,
    ) -> None:
        """A failed fallback skips eligibility checks (all flags default False)."""
        facts = _produce_issue_facts(
            make_session(),
            None,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check=None,
        )
        assert facts == IssueFacts(
            is_closed=False,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_ineligible=False,
            stale_target=None,
        )

    @patch(_STALE)
    def test_closed_round_trips_to_issue_state(self, mock_stale: object) -> None:
        """Closed facts classify to an ineligible, not-open IssueState (Step 3)."""
        issue = _make_issue(state="closed", labels=["status-07:code-review"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        state = assess_issue_state(facts)
        assert state.is_open is False
        assert state.is_eligible is False

    @patch(_STALE, return_value=False)
    def test_eligible_round_trips_to_eligible_state(self, mock_stale: object) -> None:
        """Eligible facts classify to an eligible, open IssueState (Step 3)."""
        issue = _make_issue(labels=["status-07:code-review"], assignees=["testuser"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        state = assess_issue_state(facts)
        assert state.is_open is True
        assert state.is_eligible is True


class TestIssueFactsNoStatusLabel:
    """``no_status_label`` is set only when the issue has no ``status-*`` label."""

    @pytest.mark.parametrize(
        ("labels", "expected"),
        [
            ([], True),
            (["status-07:code-review", "status-08:ready-pr"], False),
            (["status-xx:foo"], False),
            (["status-07:code-review"], False),
        ],
        ids=["no labels", "two status labels", "unknown status", "one status"],
    )
    @patch(_STALE, return_value=False)
    def test_flag(self, mock_stale: object, labels: list[str], expected: bool) -> None:
        issue = _make_issue(labels=labels, assignees=["testuser"])
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.no_status_label is expected

    @patch(_STALE, return_value=False)
    @patch(_REPO_ID)
    @patch(_ISSUE_MANAGER)
    @patch(_GET_ALL, side_effect=RuntimeError("network down"))
    def test_no_issue_is_not_flagged(
        self,
        mock_get_all: object,
        mock_issue_manager: object,
        mock_repo_id: object,
        mock_stale: object,
    ) -> None:
        """Without an issue there are no labels to judge, so no flag."""
        facts = _produce_issue_facts(
            make_session(),
            None,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check=None,
        )
        assert facts.no_status_label is False


class TestIssueFactsBlockers:
    """Label blockers and open native blockers are recorded separately.

    The native flag never short-circuits the staleness or assignment checks, so a
    natively blocked session that is stale or unassigned is still a destruction
    candidate.
    """

    @pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
    @patch(_STALE, return_value=False)
    def test_records_blocked_label_and_dependency_blocked(
        self,
        mock_stale: object,
        extra_labels: list[str],
        fields: dict[str, Any],
        reason: str | None,
    ) -> None:
        """The label sets is_blocked/blocked_label; the native field sets the flag."""
        issue = make_issue_data(
            number=42,
            labels=["status-07:code-review", *extra_labels],
            assignees=["testuser"],
            url="",
            **fields,
        )
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_blocked is bool(extra_labels)
        assert facts.blocked_label == ("blocked" if extra_labels else None)
        assert facts.dependency_blocked is ((fields.get("blocked_by_open") or 0) > 0)

    @patch(_STALE, return_value=True)
    def test_native_blocker_does_not_short_circuit_stale(
        self, mock_stale: object
    ) -> None:
        """A natively blocked issue still reaches is_session_stale."""
        issue = make_issue_data(
            number=42,
            labels=["status-07:code-review"],
            assignees=["testuser"],
            url="",
            blocked_by_open=1,
        )
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        mock_stale.assert_called_once()  # type: ignore[attr-defined]
        assert facts.is_stale is True
        assert facts.dependency_blocked is True

    @patch(_STALE, return_value=False)
    def test_native_blocker_does_not_short_circuit_unassigned(
        self, mock_stale: object
    ) -> None:
        """A natively blocked issue without the user assigned is unassigned."""
        issue = make_issue_data(
            number=42,
            labels=["status-07:code-review"],
            assignees=[],
            url="",
            blocked_by_open=1,
        )
        facts = _produce_issue_facts(
            make_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_unassigned is True
        assert facts.dependency_blocked is True


class TestCreatedSessionAfterApproval:
    """A 01 session is cleaned up whichever status approval sets.

    Uses the real ``is_session_stale``; ``cached_for_stale_check`` avoids API calls.
    """

    @staticmethod
    def _created_session() -> VSCodeClaudeSession:
        session = make_session()
        session["status"] = "status-01:created"
        return session

    def test_parked_at_awaiting_blocker_deletes_via_stale(self) -> None:
        """01 -> 01b keeps the issue eligible, so the stale check deletes it."""
        issue = make_issue_data(
            number=42,
            labels=["status-01b:analysed-awaiting-blocker"],
            assignees=["testuser"],
            url="",
            blocked_by_open=1,
        )
        facts = _produce_issue_facts(
            self._created_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_ineligible is False
        assert facts.is_stale is True

        decision = decide(
            make_inactive(), assess_issue_state(facts), NO_FLIP, "Clean", False
        )
        assert decision.action == SessionAction.DELETE
        assert "stale (status-01b:analysed-awaiting-blocker)" in decision.reason

    def test_promoted_to_awaiting_planning_deletes_via_ineligible(self) -> None:
        """01 -> 02 makes the issue ineligible, which also deletes the session."""
        issue = make_issue_data(
            number=42,
            labels=["status-02:awaiting-planning"],
            assignees=["testuser"],
            url="",
        )
        facts = _produce_issue_facts(
            self._created_session(),
            issue,
            github_username="testuser",
            labels=load_label_catalogue(),
            cached_for_stale_check={42: issue},
        )
        assert facts.is_ineligible is True

        decision = decide(
            make_inactive(), assess_issue_state(facts), NO_FLIP, "Clean", False
        )
        assert decision.action == SessionAction.DELETE
