"""Tests for define_labels stale timeout configuration.

Tests cover:
- Stale timeout configuration validation
- Expected timeout values match requirements
"""

from mcp_coder.config.label_config import load_label_catalogue


class TestStaleTimeoutConfiguration:
    """Test stale_timeout_minutes field in labels configuration."""

    def test_bot_busy_labels_have_positive_stale_timeout(self) -> None:
        """Every bot_busy label has a positive stale_timeout_minutes."""
        bot_busy_labels = [
            label
            for label in load_label_catalogue().statuses.values()
            if label.category == "bot_busy"
        ]

        # Ensure we have bot_busy labels to test
        assert len(bot_busy_labels) > 0, "Should have at least one bot_busy label"

        for label in bot_busy_labels:
            timeout = label.stale_timeout_minutes
            assert timeout is not None, (
                f"bot_busy label '{label.name}' should have stale_timeout_minutes field"
            )
            assert timeout > 0, (
                f"stale_timeout_minutes for '{label.name}' should be positive"
            )

    def test_expected_timeout_values(self) -> None:
        """Test specific timeout values match requirements."""
        labels = load_label_catalogue()

        # Expected timeout values per spec
        expected_timeouts = {
            "planning": 15,
            "implementing": 120,
            "pr_creating": 30,
            "fixing_merge_conflict": 60,
        }

        for internal_id, expected_timeout in expected_timeouts.items():
            actual_timeout = labels.by_id(internal_id).stale_timeout_minutes
            assert actual_timeout == expected_timeout, (
                f"stale_timeout_minutes for '{internal_id}' should be {expected_timeout}, "
                f"got {actual_timeout}"
            )


class TestMergeConflictLabels:
    """Test the merge-conflict label family configuration."""

    def test_fixing_merge_conflict_description_not_mechanical(self) -> None:
        """status-72 no longer describes the rebase as mechanical-only."""
        labels = load_label_catalogue()

        assert "Mechanical" not in labels.by_id("fixing_merge_conflict").description

    def test_merge_conflict_vscodeclaude_commands(self) -> None:
        """status-74 offers /rebase; status-73 keeps /check_branch_status only."""
        labels = load_label_catalogue()

        assert labels.by_id("pr_merge_conflict").commands == (
            "/rebase",
            "/check_branch_status",
        )
        assert labels.by_id("merge_conflict_failed").commands == (
            "/check_branch_status",
        )
