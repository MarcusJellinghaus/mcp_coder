"""Tests for the review workflow config instances (Step 6)."""

import dataclasses

import pytest

from mcp_coder.workflows.review.config import (
    REVIEW_IMPLEMENTATION,
    REVIEW_PLAN,
    ReviewConfig,
)


class TestReviewImplementation:
    """Field values for the ``review-implementation`` config."""

    def test_identity_and_naming(self) -> None:
        assert REVIEW_IMPLEMENTATION.name == "review-implementation"
        assert REVIEW_IMPLEMENTATION.display_name == "Implementation Review"
        assert REVIEW_IMPLEMENTATION.log_stem == "implementation"
        assert (
            REVIEW_IMPLEMENTATION.session_dir_name == "review_implementation_sessions"
        )

    def test_prompt_headers(self) -> None:
        assert (
            REVIEW_IMPLEMENTATION.reviewer_prompt_header
            == "Review Implementation Reviewer"
        )
        assert REVIEW_IMPLEMENTATION.supervisor_prompt_header == "Review Supervisor"

    def test_label_ids_match_step_2(self) -> None:
        assert REVIEW_IMPLEMENTATION.busy_label_id == "code_reviewing"
        assert REVIEW_IMPLEMENTATION.success_label_id == "ready_pr"
        assert REVIEW_IMPLEMENTATION.escalate_label_id == "code_review"

    def test_behaviour_flags(self) -> None:
        assert REVIEW_IMPLEMENTATION.inject_base_branch is True
        assert REVIEW_IMPLEMENTATION.run_after_steps is True
        assert REVIEW_IMPLEMENTATION.thread_pr_feedback is True

    def test_enforce_implementation_gates(self) -> None:
        assert REVIEW_IMPLEMENTATION.enforce_implementation_gates is True

    def test_strict_from_round_and_tie_break(self) -> None:
        assert REVIEW_IMPLEMENTATION.strict_from_round == 3
        assert REVIEW_IMPLEMENTATION.tie_break == "default to better code quality"

    def test_failure_labels(self) -> None:
        assert REVIEW_IMPLEMENTATION.failure_labels == {
            "general": "code_review_failed",
            "timeout": "code_review_timeout",
            "mcp_unavailable": "code_review_mcp",
            "ci": "code_review_ci",
            "tasks": "code_review_open_tasks",
            "ci_unknown": "code_review_ci_unknown",
            "branch_moved": "code_review_ci",
        }

    def test_has_ci_failure_key(self) -> None:
        assert REVIEW_IMPLEMENTATION.failure_labels["ci"] == "code_review_ci"

    def test_has_tasks_and_ci_unknown_failure_keys(self) -> None:
        assert REVIEW_IMPLEMENTATION.failure_labels["tasks"] == "code_review_open_tasks"
        assert (
            REVIEW_IMPLEMENTATION.failure_labels["ci_unknown"]
            == "code_review_ci_unknown"
        )


class TestReviewPlan:
    """Field values for the ``review-plan`` config."""

    def test_identity_and_naming(self) -> None:
        assert REVIEW_PLAN.name == "review-plan"
        assert REVIEW_PLAN.display_name == "Plan Review"
        assert REVIEW_PLAN.log_stem == "plan"
        assert REVIEW_PLAN.session_dir_name == "review_plan_sessions"

    def test_prompt_headers(self) -> None:
        assert REVIEW_PLAN.reviewer_prompt_header == "Review Plan Reviewer"
        assert REVIEW_PLAN.supervisor_prompt_header == "Review Supervisor"

    def test_label_ids_match_step_2(self) -> None:
        assert REVIEW_PLAN.busy_label_id == "plan_reviewing"
        assert REVIEW_PLAN.success_label_id == "plan_ready"
        assert REVIEW_PLAN.escalate_label_id == "plan_review"

    def test_behaviour_flags(self) -> None:
        assert REVIEW_PLAN.inject_base_branch is False
        assert REVIEW_PLAN.run_after_steps is False
        assert REVIEW_PLAN.thread_pr_feedback is False

    def test_enforce_implementation_gates(self) -> None:
        assert REVIEW_PLAN.enforce_implementation_gates is False

    def test_strict_from_round_and_tie_break(self) -> None:
        assert REVIEW_PLAN.strict_from_round == 3
        assert REVIEW_PLAN.tie_break == "default to simpler plans"

    def test_failure_labels(self) -> None:
        assert REVIEW_PLAN.failure_labels == {
            "general": "plan_review_failed",
            "timeout": "plan_review_timeout",
            "mcp_unavailable": "plan_review_mcp",
        }

    def test_has_no_ci_failure_key(self) -> None:
        assert "ci" not in REVIEW_PLAN.failure_labels

    def test_has_no_tasks_or_ci_unknown_failure_keys(self) -> None:
        assert "tasks" not in REVIEW_PLAN.failure_labels
        assert "ci_unknown" not in REVIEW_PLAN.failure_labels


class TestReviewConfigDataclass:
    """The dataclass itself is frozen."""

    def test_frozen(self) -> None:
        with pytest.raises(dataclasses.FrozenInstanceError):
            REVIEW_IMPLEMENTATION.name = "other"  # type: ignore[misc]

    def test_shared_supervisor_header(self) -> None:
        assert (
            REVIEW_IMPLEMENTATION.supervisor_prompt_header
            == REVIEW_PLAN.supervisor_prompt_header
        )

    def test_is_review_config_instances(self) -> None:
        assert isinstance(REVIEW_IMPLEMENTATION, ReviewConfig)
        assert isinstance(REVIEW_PLAN, ReviewConfig)


class TestStageLabel:
    """Commit stage labels are separate from the comment display names."""

    def test_stage_labels(self) -> None:
        assert REVIEW_PLAN.stage_label == "Plan review"
        assert REVIEW_IMPLEMENTATION.stage_label == "Code review"

    def test_display_names_unchanged(self) -> None:
        assert REVIEW_PLAN.display_name == "Plan Review"
        assert REVIEW_IMPLEMENTATION.display_name == "Implementation Review"

    def test_round_label_first_run_omits_run_number(self) -> None:
        assert REVIEW_PLAN.round_label(1, 3) == "Plan review round 3"

    def test_round_label_later_run_includes_run_number(self) -> None:
        assert REVIEW_IMPLEMENTATION.round_label(2, 1) == "Code review 2 round 1"
