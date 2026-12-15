"""Unit tests for the set-status epilog module."""

from typing import Any
from unittest.mock import MagicMock, patch

from mcp_coder.cli.set_status_epilog import (
    build_set_status_epilog,
    format_status_labels,
)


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


@patch("mcp_coder.cli.set_status_epilog.load_labels_config")
def test_build_set_status_epilog_load_failure_returns_neutral_message(
    mock_load_config: MagicMock,
) -> None:
    """A labels load failure yields the neutral fallback text, not an exception."""
    mock_load_config.side_effect = ValueError("broken")
    assert "Status labels could not be loaded." in build_set_status_epilog()
