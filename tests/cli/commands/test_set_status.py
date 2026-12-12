"""Unit tests for set_status CLI command module.

Tests cover:
- Helper functions (status label validation, config loading)
- Label computation logic (compute_new_labels)
"""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.set_status import (
    build_set_status_epilog,
    compute_new_labels,
    format_status_labels,
    validate_status_label,
)

# Note: labels_config_path fixture is defined in tests/conftest.py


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


@pytest.fixture
def full_labels_config(labels_config_path: Path) -> dict[str, Any]:
    """Load labels configuration from actual config file.

    Args:
        labels_config_path: Path to labels.json from conftest fixture

    Returns:
        Dict with 'workflow_labels' matching the structure from config/labels.json
    """
    from mcp_coder.config.label_config import load_labels_config

    return load_labels_config(labels_config_path)


class TestSetStatusHelpers:
    """Test helper functions."""

    def test_format_status_labels_output(
        self, full_labels_config: dict[str, Any]
    ) -> None:
        """Test format_status_labels contains header, all labels, and descriptions."""
        result = format_status_labels(full_labels_config)

        # Verify header
        assert result.startswith("Available status labels:")

        # Verify all label names and descriptions are present
        for label in full_labels_config["workflow_labels"]:
            assert label["name"] in result, f"Label '{label['name']}' missing"
            assert label["description"] in result, (
                f"Description for '{label['name']}' missing"
            )

        # Verify alignment: all description starts should be at the same column
        lines = result.split("\n")
        label_lines = [line for line in lines if line.startswith("  ")]
        assert len(label_lines) == len(full_labels_config["workflow_labels"])

    def test_format_status_labels_dynamic_width(
        self,
    ) -> None:
        """Test column width adapts to label name length."""
        short_config = {
            "workflow_labels": [
                {"name": "a", "description": "short"},
                {"name": "bb", "description": "medium"},
            ]
        }
        long_config = {
            "workflow_labels": [
                {"name": "very-long-label-name", "description": "desc1"},
                {"name": "x", "description": "desc2"},
            ]
        }

        short_result = format_status_labels(short_config)
        long_result = format_status_labels(long_config)

        # In short_config, max name length is 2, so width = 4
        # "bb" line should have the name padded to width 4
        short_lines = short_result.split("\n")
        # Find line with "a" - it should be padded to same width as "bb"
        a_line = [line for line in short_lines if "short" in line][0]
        bb_line = [line for line in short_lines if "medium" in line][0]
        # Both descriptions should start at the same column
        assert a_line.index("short") == bb_line.index("medium")

        # In long_config, max name length is 20, so width = 22
        long_lines = long_result.split("\n")
        desc1_line = [line for line in long_lines if "desc1" in line][0]
        desc2_line = [line for line in long_lines if "desc2" in line][0]
        assert desc1_line.index("desc1") == desc2_line.index("desc2")

        # The description column should be further right in long_config
        assert desc1_line.index("desc1") > a_line.index("short")

    def test_format_status_labels_empty_workflow_labels(self) -> None:
        """Test format_status_labels returns fallback for empty workflow_labels."""
        empty_config: dict[str, Any] = {"workflow_labels": []}
        result = format_status_labels(empty_config)
        assert result == "No labels configured."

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


@patch("mcp_coder.cli.commands.set_status.load_labels_config")
def test_build_set_status_epilog_load_failure_returns_neutral_message(
    mock_load_config: MagicMock,
) -> None:
    """A labels load failure yields the neutral fallback text, not an exception."""
    mock_load_config.side_effect = ValueError("broken")
    assert "Status labels could not be loaded." in build_set_status_epilog()
