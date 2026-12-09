"""Tests for define_labels execute function exit codes.

Tests cover:
- Exit code 0 on success
- Exit code 1 on errors
- Exit code 2 on warnings only
- Error precedence over warnings
"""

import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.define_labels import execute_define_labels
from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from tests.github_factories import make_issue_data


def _make_namespace(**kwargs: object) -> argparse.Namespace:
    """Build an argparse.Namespace with all define-labels flags."""
    defaults: dict[str, object] = {
        "project_dir": None,
        "dry_run": False,
        "init": False,
        "validate": False,
        "all": False,
        "generate_github_actions": False,
    }
    defaults.update(kwargs)
    return argparse.Namespace(**defaults)


class TestExecuteDefineLabelsExitCodes:
    """Test exit codes from execute_define_labels."""

    @patch("mcp_coder.cli.commands.define_labels.validate_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch("mcp_coder.cli.commands.define_labels.load_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.get_labels_config_path")
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_returns_zero_on_success(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_validate_config: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test successful execution returns 0."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = {
            "workflow_labels": [
                {
                    "name": "status-01:created",
                    "internal_id": "created",
                    "category": "human_action",
                    "color": "10b981",
                    "description": "Test",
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

        # Setup mock issue manager to return no issues
        mock_issue_manager = MagicMock()
        mock_issue_manager.list_issues.return_value = []
        mock_issue_manager_class.return_value = mock_issue_manager

        args = _make_namespace(
            project_dir=str(project_dir),
            init=True,
            validate=True,
        )

        result = execute_define_labels(args)

        assert result == 0

    @patch("mcp_coder.cli.commands.define_labels.validate_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch("mcp_coder.cli.commands.define_labels.load_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.get_labels_config_path")
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_returns_one_on_errors(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_validate_config: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test execution with errors returns 1."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = {
            "workflow_labels": [
                {
                    "name": "status-01:created",
                    "internal_id": "created",
                    "category": "human_action",
                    "color": "10b981",
                    "description": "Test",
                    "default": True,
                },
                {
                    "name": "status-03:planning",
                    "internal_id": "planning",
                    "category": "bot_busy",
                    "color": "a7f3d0",
                    "description": "Planning",
                    "stale_timeout_minutes": 15,
                },
            ]
        }
        mock_apply_labels.return_value = {
            "created": [],
            "updated": [],
            "deleted": [],
            "unchanged": ["status-01:created", "status-03:planning"],
        }

        # Setup mock issue manager to return an issue with multiple labels (error)
        mock_issue_manager = MagicMock()
        mock_issue_manager.list_issues.return_value = [
            make_issue_data(
                number=45,
                title="Issue with multiple labels",
                labels=["status-01:created", "status-03:planning"],
                url="",
            )
        ]
        mock_issue_manager_class.return_value = mock_issue_manager

        args = _make_namespace(
            project_dir=str(project_dir),
            validate=True,
        )

        result = execute_define_labels(args)

        assert result == 1

    @patch("mcp_coder.cli.commands.define_labels.validate_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch("mcp_coder.cli.commands.define_labels.load_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.get_labels_config_path")
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_returns_two_on_warnings_only(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_validate_config: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test execution with warnings only returns 2."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = {
            "workflow_labels": [
                {
                    "name": "status-06:implementing",
                    "internal_id": "implementing",
                    "category": "bot_busy",
                    "color": "bfdbfe",
                    "description": "Implementing",
                    "stale_timeout_minutes": 120,
                    "default": True,
                },
            ]
        }
        mock_apply_labels.return_value = {
            "created": [],
            "updated": [],
            "deleted": [],
            "unchanged": ["status-06:implementing"],
        }

        # Create stale timestamp (150 minutes ago, over 120 min threshold)
        stale_timestamp = (datetime.now(UTC) - timedelta(minutes=150)).isoformat()

        # Setup mock issue manager to return an issue with stale bot_busy label
        mock_issue_manager = MagicMock()
        mock_issue_manager.list_issues.return_value = [
            make_issue_data(
                number=78,
                title="Stale implementing issue",
                labels=["status-06:implementing"],
                url="",
            )
        ]
        mock_issue_manager.get_issue_events.return_value = [
            {
                "event": "labeled",
                "label": "status-06:implementing",
                "created_at": stale_timestamp,
                "actor": "bot",
            }
        ]
        mock_issue_manager_class.return_value = mock_issue_manager

        args = _make_namespace(
            project_dir=str(project_dir),
            validate=True,
        )

        result = execute_define_labels(args)

        assert result == 2

    @patch("mcp_coder.cli.commands.define_labels.validate_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch("mcp_coder.cli.commands.define_labels.load_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.get_labels_config_path")
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_errors_take_precedence_over_warnings(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_validate_config: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test that errors (exit code 1) take precedence over warnings (exit code 2)."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = {
            "workflow_labels": [
                {
                    "name": "status-01:created",
                    "internal_id": "created",
                    "category": "human_action",
                    "color": "10b981",
                    "description": "Test",
                    "default": True,
                },
                {
                    "name": "status-03:planning",
                    "internal_id": "planning",
                    "category": "bot_busy",
                    "color": "a7f3d0",
                    "description": "Planning",
                    "stale_timeout_minutes": 15,
                },
                {
                    "name": "status-06:implementing",
                    "internal_id": "implementing",
                    "category": "bot_busy",
                    "color": "bfdbfe",
                    "description": "Implementing",
                    "stale_timeout_minutes": 120,
                },
            ]
        }
        mock_apply_labels.return_value = {
            "created": [],
            "updated": [],
            "deleted": [],
            "unchanged": [
                "status-01:created",
                "status-03:planning",
                "status-06:implementing",
            ],
        }

        # Create stale timestamp for warning
        stale_timestamp = (datetime.now(UTC) - timedelta(minutes=150)).isoformat()

        # Setup mock issue manager with both error and warning issues
        mock_issue_manager = MagicMock()
        mock_issue_manager.list_issues.return_value = [
            # Issue with multiple labels (error)
            make_issue_data(
                number=45,
                title="Issue with multiple labels",
                labels=["status-01:created", "status-03:planning"],
                url="",
            ),
            # Stale issue (warning)
            make_issue_data(
                number=78,
                title="Stale implementing issue",
                labels=["status-06:implementing"],
                url="",
            ),
        ]
        mock_issue_manager.get_issue_events.return_value = [
            {
                "event": "labeled",
                "label": "status-06:implementing",
                "created_at": stale_timestamp,
                "actor": "bot",
            }
        ]
        mock_issue_manager_class.return_value = mock_issue_manager

        args = _make_namespace(
            project_dir=str(project_dir),
            validate=True,
        )

        result = execute_define_labels(args)

        # Errors take precedence, so should return 1 not 2
        assert result == 1


class TestExecuteDefineLabelsIgnoreLabels:
    """Test that execute_define_labels passes ignore labels to apply_labels."""

    _WORKFLOW_LABEL = {
        "name": "status-01:created",
        "internal_id": "created",
        "category": "human_action",
        "color": "10b981",
        "description": "Test",
        "default": True,
    }

    @pytest.mark.parametrize(
        ("extra_config", "expected_ignore"),
        [
            (
                {
                    "ignore_labels": [
                        {"name": "wait", "color": "fbca04", "description": "Parked"}
                    ]
                },
                [("wait", "fbca04", "Parked")],
            ),
            (
                {
                    "ignore_labels": [
                        {"name": "wait", "color": "fbca04", "description": "Parked"}
                    ],
                    "hub_labels": [
                        {
                            "name": "favourite",
                            "color": "fbca04",
                            "description": "Fav",
                            "favourite": True,
                        }
                    ],
                },
                [("wait", "fbca04", "Parked"), ("favourite", "fbca04", "Fav")],
            ),
            ({}, []),
        ],
    )
    @patch("mcp_coder.cli.commands.define_labels.validate_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch("mcp_coder.cli.commands.define_labels.load_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.get_labels_config_path")
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_passes_ignore_labels(  # pylint: disable=too-many-positional-arguments
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_apply_labels: MagicMock,
        mock_validate_config: MagicMock,
        extra_config: dict[str, object],
        expected_ignore: list[tuple[str, str, str]],
        tmp_path: Path,
    ) -> None:
        """Ignore then hub labels reach apply_labels as tuples; [] when absent."""
        mock_resolve_dir.return_value = tmp_path
        mock_get_config_path.return_value = tmp_path / "labels.json"
        mock_load_config.return_value = {
            "workflow_labels": [self._WORKFLOW_LABEL],
            **extra_config,
        }
        mock_apply_labels.return_value = {
            "created": [],
            "updated": [],
            "deleted": [],
            "unchanged": ["status-01:created"],
        }

        result = execute_define_labels(_make_namespace(project_dir=str(tmp_path)))

        assert result == 0
        assert mock_apply_labels.call_args.kwargs["ignore_labels"] == expected_ignore

    @patch("mcp_coder.cli.commands.define_labels.validate_labels_config")
    @patch("mcp_coder.cli.commands.define_labels_sync.LabelsManager")
    @patch("mcp_coder.cli.commands.define_labels.load_labels_config")
    @patch("mcp_coder.cli.commands.define_labels.get_labels_config_path")
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_failed_ignore_label_create_returns_one(  # pylint: disable=too-many-positional-arguments
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_manager_class: MagicMock,
        mock_validate_config: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An empty create_label result for an ignore label exits with 1."""
        mock_resolve_dir.return_value = tmp_path
        mock_get_config_path.return_value = tmp_path / "labels.json"
        mock_load_config.return_value = {
            "workflow_labels": [self._WORKFLOW_LABEL],
            "ignore_labels": [
                {"name": "wait", "color": "fbca04", "description": "Parked"}
            ],
        }
        mock_manager = MagicMock()
        mock_manager.get_labels.return_value = [
            {"name": "status-01:created", "color": "10b981", "description": "Test"}
        ]
        mock_manager.create_label.return_value = {}
        mock_manager_class.return_value = mock_manager

        result = execute_define_labels(_make_namespace(project_dir=str(tmp_path)))

        assert result == 1
        mock_manager.create_label.assert_called_once_with("wait", "fbca04", "Parked")

    @patch("mcp_coder.cli.commands.define_labels_sync.LabelsManager")
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_bundled_config_creates_missing_epic(
        self,
        mock_resolve_dir: MagicMock,
        mock_manager_class: MagicMock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """With the bundled labels.json, a repo lacking Epic gets it created."""
        mock_resolve_dir.return_value = tmp_path
        config = load_labels_config(get_labels_config_path())
        existing = [
            {
                "name": label["name"],
                "color": label["color"],
                "description": label["description"],
            }
            for label in [
                *config["workflow_labels"],
                *config["ignore_labels"],
                *config["hub_labels"],
            ]
            if label["name"] != "Epic"
        ]
        epic = next(
            label for label in config["ignore_labels"] if label["name"] == "Epic"
        )
        mock_manager = MagicMock()
        mock_manager.get_labels.return_value = existing
        mock_manager_class.return_value = mock_manager

        result = execute_define_labels(_make_namespace(project_dir=str(tmp_path)))

        assert result == 0
        mock_manager.create_label.assert_called_once_with(
            "Epic", "d4c5f9", epic["description"]
        )
        mock_manager.update_label.assert_not_called()
        mock_manager.delete_label.assert_not_called()
        assert (
            "Create-only labels: Created=1, Unchanged=4, Differs=0"
            in capsys.readouterr().out
        )


class TestExecuteDefineLabelsHubLabels:
    """Test that define-labels creates hub labels only when missing."""

    _FAVOURITE = {
        "name": "favourite",
        "color": "fbca04",
        "description": "Fav",
        "favourite": True,
    }

    def _run(
        self, tmp_path: Path, existing: list[dict[str, str]]
    ) -> tuple[int, MagicMock]:
        """Run execute_define_labels with one workflow label and one hub label."""
        workflow = {
            "name": "status-01:created",
            "internal_id": "created",
            "category": "human_action",
            "color": "10b981",
            "description": "Test",
            "default": True,
        }
        config = {"workflow_labels": [workflow], "hub_labels": [self._FAVOURITE]}
        mock_manager = MagicMock()
        mock_manager.get_labels.return_value = [
            {"name": "status-01:created", "color": "10b981", "description": "Test"},
            *existing,
        ]
        mock_manager.create_label.return_value = {"name": "favourite"}
        prefix = "mcp_coder.cli.commands.define_labels"
        with (
            patch(f"{prefix}.resolve_project_dir", return_value=tmp_path),
            patch(f"{prefix}.get_labels_config_path"),
            patch(f"{prefix}.validate_labels_config"),
            patch(f"{prefix}.load_labels_config", return_value=config),
            patch(
                "mcp_coder.cli.commands.define_labels_sync.LabelsManager",
                return_value=mock_manager,
            ),
        ):
            result = execute_define_labels(_make_namespace(project_dir=str(tmp_path)))
        return result, mock_manager

    def test_missing_favourite_is_created(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A favourite label missing on GitHub is created once."""
        result, mock_manager = self._run(tmp_path, [])

        assert result == 0
        mock_manager.create_label.assert_called_once_with("favourite", "fbca04", "Fav")
        assert (
            "Create-only labels: Created=1, Unchanged=0, Differs=0"
            in capsys.readouterr().out
        )

    def test_differing_favourite_is_left_unchanged(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A favourite label with another colour is reported, never updated."""
        existing = [{"name": "favourite", "color": "000000", "description": "Fav"}]

        result, mock_manager = self._run(tmp_path, existing)

        assert result == 0
        mock_manager.create_label.assert_not_called()
        mock_manager.update_label.assert_not_called()
        mock_manager.delete_label.assert_not_called()
        assert (
            "Create-only labels: Created=0, Unchanged=0, Differs=1"
            in capsys.readouterr().out
        )
