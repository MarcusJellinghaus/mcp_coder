"""Tests for unknown issue facts and ``decision_log_level``.

An issue that can't be loaded from the cache gets unknown facts: no or empty
cache, issue missing from the cache, empty issue, unknown state. Nothing is
fetched and the caller's cache is left as it was. ``decide`` never deletes,
restarts or holds on unknown facts.
"""

import copy
import logging
from dataclasses import replace
from typing import Any
from unittest.mock import Mock, patch

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.assessment import build_assessments
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    UNKNOWN_FACTS_REASON,
    decide,
)
from mcp_coder.workflows.vscodeclaude.types import SessionAction
from tests.github_factories import make_issue_data
from tests.label_data import minimal_labels_config
from tests.workflows.vscodeclaude.conftest import (
    NO_FLIP,
    make_active,
    make_eligible_state,
    make_inactive,
    make_sample_assessment,
    make_session_at,
    make_signals,
    make_stale_state,
    make_transition,
)

_SNAP = "mcp_coder.workflows.vscodeclaude.assessment.capture_detection_snapshot"
_GATHER = "mcp_coder.workflows.vscodeclaude.assessment.gather_signals"
_GIT_STATUS = "mcp_coder.workflows.vscodeclaude.assessment.get_folder_git_state"
_IGNORE = "mcp_coder.workflows.vscodeclaude.assessment.load_label_catalogue"
_NO_IGNORE = catalogue_from_config({**minimal_labels_config(), "ignore_labels": []})
_USERNAME = "mcp_coder.workflows.vscodeclaude.assessment.get_github_username"
_STATUS_ISSUE_MANAGER = "mcp_coder.workflows.vscodeclaude.status.IssueManager"


class TestDecideUnknownFacts:
    """DELETE / RESTART / HOLD on unknown facts become SKIP."""

    def test_restart_path_becomes_skip(self) -> None:
        """An eligible, confirmed-inactive clean session is not restarted."""
        decision = decide(
            make_inactive(),
            replace(make_eligible_state(), unknown=True),
            make_transition(False),
            "Clean",
            False,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == UNKNOWN_FACTS_REASON == "issue facts unknown"
        assert decision.destructive is False

    def test_delete_path_becomes_skip(self) -> None:
        """A stale state with unknown facts is not deleted."""
        decision = decide(
            make_inactive(),
            replace(make_stale_state(), unknown=True),
            make_transition(False),
            "Clean",
            False,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == UNKNOWN_FACTS_REASON
        assert decision.destructive is False

    def test_unknown_reason_wins_over_confirming_guard(self) -> None:
        """With a None prior the reason is still the unknown-facts reason."""
        decision = decide(
            make_inactive(),
            replace(make_eligible_state(), unknown=True),
            make_transition(None),
            "Clean",
            False,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == UNKNOWN_FACTS_REASON

    def test_hold_path_becomes_skip(self) -> None:
        """A natively blocked eligible session is skipped, not held."""
        decision = decide(
            make_inactive(),
            replace(make_eligible_state(), dependency_blocked=True, unknown=True),
            make_transition(False),
            "Clean",
            False,
        )
        assert decision.action == SessionAction.SKIP
        assert decision.reason == UNKNOWN_FACTS_REASON

    def test_keep_active_unchanged(self) -> None:
        """An active session is still kept."""
        decision = decide(
            make_active(),
            replace(make_eligible_state(), unknown=True),
            make_transition(False),
            "Clean",
            False,
        )
        assert decision.action == SessionAction.KEEP_ACTIVE

    def test_investigate_zombie_unchanged(self) -> None:
        """An active session with a missing folder is still a zombie."""
        decision = decide(
            make_active(),
            replace(make_eligible_state(), unknown=True),
            make_transition(False),
            "Missing",
            False,
        )
        assert decision.action == SessionAction.INVESTIGATE_ZOMBIE

    def test_remove_missing_unchanged(self) -> None:
        """An inactive session with a missing folder is still removed."""
        decision = decide(
            make_inactive(),
            replace(make_eligible_state(), unknown=True),
            make_transition(False),
            "Missing",
            False,
        )
        assert decision.action == SessionAction.REMOVE_MISSING

    def test_known_facts_still_restart(self) -> None:
        """Without the flag the RESTART path is unchanged."""
        decision = decide(
            make_inactive(),
            make_eligible_state(),
            NO_FLIP,
            "Clean",
            False,
        )
        assert decision.action == SessionAction.RESTART


def _eligible_issue(number: int = 42, **overrides: Any) -> IssueData:
    """An open, assigned issue whose status matches the session's."""
    fields: dict[str, Any] = {
        "number": number,
        "labels": ["status-07:code-review"],
        "assignees": ["testuser"],
        **overrides,
    }
    return make_issue_data(**fields)


_UNKNOWN_CASES = [
    pytest.param(None, id="cache-none"),
    pytest.param({}, id="cache-empty"),
    pytest.param({"owner/repo": {}}, id="repo-entry-empty"),
    pytest.param({"owner/repo": {5: _eligible_issue(5)}}, id="issue-missing"),
    pytest.param({"other/repo": {1: _eligible_issue(1)}}, id="no-repo-entry"),
    pytest.param({"owner/repo": {42: _eligible_issue(0)}}, id="number-zero"),
    pytest.param({"owner/repo": {42: _eligible_issue(state="")}}, id="state-empty"),
    pytest.param(
        {"owner/repo": {42: _eligible_issue(state="unknown")}}, id="state-unknown"
    ),
]


@patch(_GIT_STATUS, return_value=("Clean", None))
@patch(_GATHER, return_value=make_signals(folder_exists=True))
@patch(_SNAP)
@patch(_USERNAME, return_value="testuser")
@patch(_IGNORE, return_value=_NO_IGNORE)
class TestBuildAssessmentsUnknownIssue:
    """Issue facts come from the cache only; what it can't give is unknown."""

    @pytest.mark.parametrize("cache", _UNKNOWN_CASES)
    def test_unknown_is_skipped_without_github_call(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: object,
        mock_git: object,
        cache: dict[str, dict[int, IssueData]] | None,
    ) -> None:
        """Unknown facts, no live call, and the cache is left as it was."""
        cache = copy.deepcopy(cache)
        before = copy.deepcopy(cache)

        with patch(_STATUS_ISSUE_MANAGER) as issue_manager:
            result = build_assessments(
                [make_session_at("C:/work/a", 42)], cache, user_requested=True
            )

        assessment = result["C:/work/a"]
        assert assessment.issue_state.unknown is True
        assert assessment.decision.action == SessionAction.SKIP
        issue_manager.assert_not_called()
        assert cache == before

    def test_cached_issue_is_known(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: object,
        mock_git: object,
    ) -> None:
        """An issue present in the cache gives known facts."""
        with patch(_STATUS_ISSUE_MANAGER) as issue_manager:
            result = build_assessments(
                [make_session_at("C:/work/a", 42)],
                {"owner/repo": {42: _eligible_issue()}},
            )

        issue_manager.assert_not_called()
        assert result["C:/work/a"].issue_state.unknown is False


@patch(_GIT_STATUS, return_value=("Clean", None))
@patch(_GATHER)
@patch(_SNAP)
@patch(_USERNAME, return_value="testuser")
@patch(_IGNORE, return_value=_NO_IGNORE)
def test_decision_log_level_debug_hides_info_lines(
    mock_ignore: object,
    mock_username: object,
    mock_snap: object,
    mock_gather: Mock,
    mock_git: object,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """At DEBUG level neither the decision nor the flip line shows at INFO."""
    mock_gather.return_value = make_signals(folder_exists=True)  # inactive
    session = make_session_at("C:/work/a", 1)
    session["last_active"] = True
    session["last_active_rule"] = "title"

    with caplog.at_level(logging.INFO):
        result = build_assessments([session], decision_log_level=logging.DEBUG)

    assert result["C:/work/a"].transition.flipped_to_inactive is True
    assert "assess #" not in caplog.text
    assert "flipped active->inactive" not in caplog.text


class TestFlattenUnknown:
    """``unknown`` appears in the serialized issue state only when set."""

    def test_sample_assessment_has_no_unknown(self) -> None:
        """Default output is unchanged: no ``unknown`` key or line."""
        assessment = make_sample_assessment()
        assert (
            "unknown"
            not in assessment.to_audit_record(make_session_at("C:/w", 1))["issue_state"]
        )
        assert "unknown" not in assessment.to_explain()

    def test_unknown_flag_serialized(self) -> None:
        """A set flag shows as ``unknown: True``."""
        sample = make_sample_assessment()
        assessment = replace(
            sample, issue_state=replace(sample.issue_state, unknown=True)
        )
        record = assessment.to_audit_record(make_session_at("C:/w", 1))
        assert record["issue_state"]["unknown"] is True
        assert "  unknown: True" in assessment.to_explain()


class TestFlattenNoStatusLabel:
    """``no_status_label`` appears in the serialized issue state only when set."""

    def test_sample_assessment_has_no_flag(self) -> None:
        """Default output is unchanged: no ``no_status_label`` key or line."""
        assessment = make_sample_assessment()
        record = assessment.to_audit_record(make_session_at("C:/w", 1))
        assert "no_status_label" not in record["issue_state"]
        assert "no_status_label" not in assessment.to_explain()

    def test_flag_serialized(self) -> None:
        """A set flag shows as ``no_status_label: True``."""
        sample = make_sample_assessment()
        assessment = replace(
            sample, issue_state=replace(sample.issue_state, no_status_label=True)
        )
        record = assessment.to_audit_record(make_session_at("C:/w", 1))
        assert record["issue_state"]["no_status_label"] is True
        assert "  no_status_label: True" in assessment.to_explain()
