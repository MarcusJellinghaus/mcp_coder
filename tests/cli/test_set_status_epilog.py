"""Unit tests for the set-status epilog module."""

from unittest.mock import MagicMock, patch

from mcp_coder.cli.set_status_epilog import (
    build_set_status_epilog,
    format_status_labels,
)
from mcp_coder.config.label_config import catalogue_from_config, load_label_catalogue
from tests.label_data import minimal_labels_config


class TestSetStatusHelpers:
    """Test helper functions."""

    def test_format_status_labels_output(self) -> None:
        """The table has the header, every shipped label and its description."""
        labels = load_label_catalogue()
        result = format_status_labels(labels)

        assert result.startswith("Available status labels:")
        for info in labels.statuses.values():
            assert info.name in result, f"Label '{info.name}' missing"
            assert info.description in result, f"Description for '{info.name}' missing"

        label_lines = [line for line in result.split("\n") if line.startswith("  ")]
        assert len(label_lines) == len(labels.statuses)

    def test_format_status_labels_aligns_to_longest_name(self) -> None:
        """Descriptions start two columns after the longest name, in file order."""
        labels = catalogue_from_config(minimal_labels_config())
        lines = format_status_labels(labels).split("\n")

        width = max(len(name) for name in labels.statuses) + 2
        assert lines[1:] == [
            f"  {info.name:<{width}} {info.description}"
            for info in labels.statuses.values()
        ]
        columns = {
            line.index(info.description)
            for line, info in zip(lines[1:], labels.statuses.values(), strict=True)
        }
        assert columns == {2 + width + 1}


@patch("mcp_coder.cli.set_status_epilog.load_label_catalogue")
def test_build_set_status_epilog_load_failure_returns_neutral_message(
    mock_load_catalogue: MagicMock,
) -> None:
    """A labels load failure yields the neutral fallback text, not an exception."""
    mock_load_catalogue.side_effect = ValueError("broken")
    assert "Status labels could not be loaded." in build_set_status_epilog()


@patch("mcp_coder.cli.set_status_epilog.load_label_catalogue")
def test_build_set_status_epilog_lists_catalogue_labels(
    mock_load_catalogue: MagicMock,
) -> None:
    """The epilog is the formatted table of the catalogue's statuses."""
    labels = catalogue_from_config(minimal_labels_config())
    mock_load_catalogue.return_value = labels
    assert build_set_status_epilog() == format_status_labels(labels)
