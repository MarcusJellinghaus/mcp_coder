"""Tests that define-labels passes the issue_conversation repo flag on."""

import argparse
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.define_labels import execute_define_labels

_MODULE = "mcp_coder.cli.commands.define_labels"


@pytest.mark.parametrize("flag", [True, False])
@patch(f"{_MODULE}.get_repo_flag")
@patch(f"{_MODULE}.write_github_actions")
@patch(f"{_MODULE}.validate_labels_config")
@patch(f"{_MODULE}.apply_labels")
@patch(f"{_MODULE}.load_labels_config")
@patch(f"{_MODULE}.get_labels_config_path")
@patch(f"{_MODULE}.resolve_project_dir")
def test_generate_actions_passes_issue_conversation_flag(
    mock_resolve_dir: MagicMock,
    mock_get_config_path: MagicMock,
    mock_load_config: MagicMock,
    mock_apply_labels: MagicMock,
    _mock_validate_config: MagicMock,
    mock_write_actions: MagicMock,
    mock_get_repo_flag: MagicMock,
    flag: bool,
    tmp_path: Path,
) -> None:
    """--generate-github-actions hands the repo's flag to write_github_actions."""
    mock_resolve_dir.return_value = tmp_path
    mock_get_config_path.return_value = tmp_path / "labels.json"
    mock_load_config.return_value = {
        "workflow_labels": [
            {
                "internal_id": "created",
                "name": "status-01:created",
                "color": "10b981",
                "description": "Test",
                "category": "human_action",
                "default": True,
            }
        ]
    }
    mock_apply_labels.return_value = {
        "created": [],
        "updated": [],
        "deleted": [],
        "unchanged": ["status-01:created"],
    }
    mock_write_actions.return_value = []
    mock_get_repo_flag.return_value = flag

    args = argparse.Namespace(
        project_dir=str(tmp_path),
        dry_run=False,
        init=False,
        validate=False,
        all=False,
        generate_github_actions=True,
    )
    result = execute_define_labels(args)

    assert result == 0
    mock_get_repo_flag.assert_called_once_with(tmp_path, "issue_conversation")
    mock_write_actions.assert_called_once()
    assert mock_write_actions.call_args.kwargs["issue_conversation"] is flag
