"""Tests for ignore-label sync in define_labels.

Tests cover:
- calculate_ignore_label_changes pure function
- apply_labels with ignore_labels (create missing only, never update/delete)
"""

import logging
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from mcp_coder.cli.commands.define_labels_sync import (
    apply_labels,
    calculate_ignore_label_changes,
)

_WAIT = ("wait", "fbca04", "Parked")


class TestCalculateIgnoreLabelChanges:
    """Test the calculate_ignore_label_changes pure function."""

    @pytest.mark.parametrize(
        ("existing", "expected_key"),
        [
            ([], "ignore_created"),
            ([("wait", "fbca04", "Parked")], "ignore_unchanged"),
            ([("wait", "#FBCA04", "Parked")], "ignore_unchanged"),
            ([("Wait", "fbca04", "Parked")], "ignore_differs"),
            ([("wait", "000000", "Parked")], "ignore_differs"),
            ([("wait", "fbca04", "Other")], "ignore_differs"),
        ],
    )
    def test_classifies_label(
        self, existing: list[tuple[str, str, str]], expected_key: str
    ) -> None:
        """Each case lands in exactly one result key, in configured case."""
        result = calculate_ignore_label_changes(existing, [_WAIT])

        assert set(result) == {"ignore_created", "ignore_unchanged", "ignore_differs"}
        for key, names in result.items():
            assert names == (["wait"] if key == expected_key else [])

    def test_differs_logs_one_info_line(self, caplog: pytest.LogCaptureFixture) -> None:
        """A differing label logs one INFO line naming the label."""
        with caplog.at_level(logging.INFO):
            calculate_ignore_label_changes([("wait", "000000", "Parked")], [_WAIT])

        records = [
            r
            for r in caplog.records
            if r.levelno == logging.INFO and "wait" in r.getMessage()
        ]
        assert len(records) == 1


class TestApplyLabelsIgnore:
    """Test apply_labels with ignore_labels and a mocked LabelsManager."""

    @pytest.fixture
    def mock_labels_manager(self) -> MagicMock:
        """LabelsManager mock: one differing ignore label, one obsolete status label."""
        mock = MagicMock()
        mock.get_labels.return_value = [
            {"name": "blocked", "color": "000000", "description": "x"},
            {"name": "status-99:obsolete", "color": "abcdef", "description": "Old"},
        ]
        mock.create_label.return_value = {"name": "created"}
        mock.update_label.return_value = {"name": "updated"}
        mock.delete_label.return_value = True
        return mock

    _WORKFLOW = [("status-01:created", "10b981", "Fresh")]
    _IGNORE = [
        ("blocked", "d73a4a", "Blocked"),
        ("wait", "fbca04", "Parked"),
    ]

    @patch("mcp_coder.cli.commands.define_labels_sync.LabelsManager")
    def test_creates_only_missing_ignore_labels(
        self,
        mock_manager_class: MagicMock,
        mock_labels_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Missing ignore labels are created after workflow deletes; others untouched."""
        mock_manager_class.return_value = mock_labels_manager

        result = apply_labels(tmp_path, self._WORKFLOW, ignore_labels=self._IGNORE)

        mock_labels_manager.get_labels.assert_called_once()
        create_calls = mock_labels_manager.create_label.call_args_list
        assert call("wait", "fbca04", "Parked") in create_calls
        assert all(c.args[0] != "blocked" for c in create_calls)
        ignore_names = {"blocked", "wait"}
        for c in mock_labels_manager.update_label.call_args_list:
            assert c.args[0] not in ignore_names
        for c in mock_labels_manager.delete_label.call_args_list:
            assert c.args[0] not in ignore_names

        calls = mock_labels_manager.mock_calls
        delete_index = calls.index(call.delete_label("status-99:obsolete"))
        ignore_create_index = calls.index(call.create_label("wait", "fbca04", "Parked"))
        assert delete_index < ignore_create_index

        assert result["ignore_created"] == ["wait"]
        assert result["ignore_unchanged"] == []
        assert result["ignore_differs"] == ["blocked"]

    @patch("mcp_coder.cli.commands.define_labels_sync.LabelsManager")
    def test_empty_create_result_raises(
        self,
        mock_manager_class: MagicMock,
        mock_labels_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An empty create_label result is an error."""
        mock_labels_manager.create_label.return_value = {}
        mock_manager_class.return_value = mock_labels_manager

        with pytest.raises(RuntimeError, match="Failed to create label 'wait'"):
            apply_labels(tmp_path, [], ignore_labels=[_WAIT])

    @patch("mcp_coder.cli.commands.define_labels_sync.LabelsManager")
    def test_dry_run_does_not_create(
        self,
        mock_manager_class: MagicMock,
        mock_labels_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Dry run reports ignore changes without creating labels."""
        mock_manager_class.return_value = mock_labels_manager

        result = apply_labels(
            tmp_path, self._WORKFLOW, dry_run=True, ignore_labels=self._IGNORE
        )

        mock_labels_manager.create_label.assert_not_called()
        assert result["ignore_created"] == ["wait"]

    @patch("mcp_coder.cli.commands.define_labels_sync.LabelsManager")
    def test_ignore_labels_omitted_has_no_ignore_keys(
        self,
        mock_manager_class: MagicMock,
        mock_labels_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Without ignore_labels the result has only the workflow keys."""
        mock_manager_class.return_value = mock_labels_manager

        result = apply_labels(tmp_path, self._WORKFLOW)

        assert not any(key.startswith("ignore_") for key in result)
