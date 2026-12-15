"""Unit tests for set_status CLI command module.

Tests cover:
- Helper functions (status label validation, config loading)
- Label computation logic (compute_new_labels)
"""

from typing import Any

from mcp_coder.cli.commands.set_status import (
    compute_new_labels,
    validate_status_label,
)

# Note: full_labels_config fixture is defined in tests/cli/conftest.py


# Test data constants
VALID_STATUS_LABELS = [
    "status-01:created",
    "status-02:awaiting-planning",
    "status-03:planning",
    "status-04:plan-review",
    "status-05:plan-ready",
    "status-06:implementing",
    "status-07:code-review",
    "status-08:ready-pr",
    "status-09:pr-creating",
    "status-10:pr-created",
    "status-03f:planning-failed",
    "status-06f:implementing-failed",
    "status-06f-ci:ci-fix-needed",
    "status-06f-timeout:llm-timeout",
    "status-09f:pr-creating-failed",
]


class TestSetStatusHelpers:
    """Test helper functions."""

    def test_validate_status_label_valid(
        self, full_labels_config: dict[str, Any]
    ) -> None:
        """Test validation accepts valid status labels."""
        # Test each valid label
        for label_name in VALID_STATUS_LABELS:
            is_valid, error = validate_status_label(label_name, full_labels_config)
            assert is_valid is True, f"Label '{label_name}' should be valid"
            assert error is None

    def test_validate_status_label_invalid(
        self, full_labels_config: dict[str, Any]
    ) -> None:
        """Test validation rejects invalid labels with descriptive error."""
        # Test invalid labels
        invalid_labels = [
            "invalid-label",
            "status-99:nonexistent",
            "bug",
            "enhancement",
            "",
        ]

        for label_name in invalid_labels:
            is_valid, error = validate_status_label(label_name, full_labels_config)
            assert is_valid is False, f"Label '{label_name}' should be invalid"
            assert error is not None
            # Error should contain label descriptions (from format_status_labels)
            first_label = full_labels_config["workflow_labels"][0]
            assert first_label["description"] in error


class TestComputeNewLabels:
    """Test label computation logic."""

    def test_compute_replaces_status_label(
        self, full_labels_config: dict[str, Any]
    ) -> None:
        """Test that existing status-* labels are replaced."""
        current_labels = {"status-03:planning", "bug", "enhancement"}
        new_status = "status-05:plan-ready"
        all_status_names = {
            label["name"] for label in full_labels_config["workflow_labels"]
        }

        result = compute_new_labels(current_labels, new_status, all_status_names)

        # Verify old status label removed and new one added
        assert "status-05:plan-ready" in result
        assert "status-03:planning" not in result
        # Verify non-status labels preserved
        assert "bug" in result
        assert "enhancement" in result

    def test_compute_preserves_non_status_labels(
        self, full_labels_config: dict[str, Any]
    ) -> None:
        """Test that non-status labels are preserved."""
        current_labels = {
            "status-06:implementing",
            "bug",
            "high-priority",
            "documentation",
        }
        new_status = "status-08:ready-pr"
        all_status_names = {
            label["name"] for label in full_labels_config["workflow_labels"]
        }

        result = compute_new_labels(current_labels, new_status, all_status_names)

        # Verify all non-status labels preserved
        assert "bug" in result
        assert "high-priority" in result
        assert "documentation" in result
        # Verify new status applied
        assert "status-08:ready-pr" in result
        # Verify old status removed
        assert "status-06:implementing" not in result

    def test_compute_with_no_existing_status(
        self, full_labels_config: dict[str, Any]
    ) -> None:
        """Test adding status when none exists."""
        current_labels = {"bug", "enhancement"}
        new_status = "status-01:created"
        all_status_names = {
            label["name"] for label in full_labels_config["workflow_labels"]
        }

        result = compute_new_labels(current_labels, new_status, all_status_names)

        # Verify new status added
        assert "status-01:created" in result
        # Verify existing labels preserved
        assert "bug" in result
        assert "enhancement" in result
