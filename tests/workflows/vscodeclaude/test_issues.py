"""Test issue selection and filtering for VSCode Claude."""

import pytest

from mcp_coder.workflows.vscodeclaude.issues import (
    is_status_eligible_for_session,
    status_requires_linked_branch,
)


class TestNumericPriorityExtraction:
    """Test numeric priority extraction from status labels."""

    def test_extracts_priority_from_standard_labels(self) -> None:
        """Extracts numeric priority from status-NN:name format."""
        from mcp_coder.workflows.vscodeclaude.issues import _get_status_priority

        assert _get_status_priority("status-10:pr-created") == 10
        assert _get_status_priority("status-07:code-review") == 7
        assert _get_status_priority("status-04:plan-review") == 4
        assert _get_status_priority("status-01:created") == 1

    def test_returns_zero_for_non_status_labels(self) -> None:
        """Returns 0 for labels that don't match pattern."""
        from mcp_coder.workflows.vscodeclaude.issues import _get_status_priority

        assert _get_status_priority("bug") == 0
        assert _get_status_priority("priority-high") == 0
        assert _get_status_priority("Overview") == 0
        assert _get_status_priority("") == 0


class TestIsStatusEligibleForSession:
    """Tests for is_status_eligible_for_session function."""

    @pytest.mark.parametrize(
        "status,expected",
        [
            # Eligible statuses (have commands)
            ("status-01:created", True),
            ("status-04:plan-review", True),
            ("status-07:code-review", True),
            # Ineligible - bot_pickup (no vscodeclaude config)
            ("status-02:awaiting-planning", False),
            ("status-05:plan-ready", False),
            ("status-08:ready-pr", False),
            # Ineligible - bot_busy (no vscodeclaude config)
            ("status-03:planning", False),
            ("status-06:implementing", False),
            ("status-09:pr-creating", False),
            # Ineligible - pr-created (has config but no commands)
            ("status-10:pr-created", False),
            # Edge cases
            ("", False),
            ("invalid-status", False),
            ("status-99:unknown", False),
        ],
    )
    def test_status_eligibility(self, status: str, expected: bool) -> None:
        """Check if status should have a VSCodeClaude session."""
        result = is_status_eligible_for_session(status)
        assert result == expected, f"Expected {expected} for status '{status}'"


class TestStatusRequiresLinkedBranch:
    """Tests for status_requires_linked_branch()."""

    def test_status_01_does_not_require_branch(self) -> None:
        """status-01:created allows fallback to main."""
        assert status_requires_linked_branch("status-01:created") is False

    def test_status_04_requires_branch(self) -> None:
        """status-04:plan-review requires linked branch."""
        assert status_requires_linked_branch("status-04:plan-review") is True

    def test_status_07_requires_branch(self) -> None:
        """status-07:code-review requires linked branch."""
        assert status_requires_linked_branch("status-07:code-review") is True

    def test_bot_statuses_do_not_require_branch(self) -> None:
        """Bot statuses don't require linked branch."""
        assert status_requires_linked_branch("status-02:bot-pickup") is False
        assert status_requires_linked_branch("status-05:bot-pickup") is False
        assert status_requires_linked_branch("status-08:bot-pickup") is False

    def test_pr_created_does_not_require_branch(self) -> None:
        """status-10:pr-created doesn't require linked branch."""
        assert status_requires_linked_branch("status-10:pr-created") is False

    def test_empty_string_returns_false(self) -> None:
        """Empty string returns False."""
        assert status_requires_linked_branch("") is False

    def test_invalid_status_returns_false(self) -> None:
        """Invalid status string returns False."""
        assert status_requires_linked_branch("invalid") is False
        assert status_requires_linked_branch("status-99:unknown") is False
