"""Tests for label_category: the category comes from the label catalogue."""

from unittest.mock import patch

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.services.issue_timeline.timeline import label_category
from tests.label_data import minimal_labels_config


def test_label_category_reads_the_label_catalogue() -> None:
    """The category comes from the catalogue ``load_label_catalogue`` returns."""
    catalogue = catalogue_from_config(minimal_labels_config())
    with patch(
        "mcp_coder.services.issue_timeline.timeline.load_label_catalogue",
        return_value=catalogue,
    ):
        assert label_category("status-01:created") == "human_action"
        assert label_category("status-06:implementing") is None
