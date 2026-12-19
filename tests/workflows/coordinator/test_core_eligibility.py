from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflows.coordinator import PRIORITY_ORDER, get_eligible_issues
from mcp_coder.workflows.coordinator.core import _filter_eligible_issues, stage_index
from mcp_coder.workflows.coordinator.park import ParkCandidate
from tests.github_factories import BLOCKER_CASES, make_issue_data

_BLOCKER_LABELS_CONFIG = {
    "workflow_labels": [
        {"name": "status-02:awaiting-planning", "category": "bot_pickup"},
    ],
    "ignore_labels": [{"name": "blocked"}],
}


class TestStageIndex:
    """stage_index ranks issues in reverse pipeline order."""

    @pytest.mark.parametrize(
        ("label", "expected"),
        [
            ("status-81:failing-ci", 0),
            ("status-71:merge-conflict", 1),
            ("status-08:ready-pr", 2),
            ("status-17:code-review-bot", 3),
            ("status-05:plan-ready", 4),
            ("status-14:plan-review-bot", 5),
            ("status-02:awaiting-planning", 6),
            ("status-11a:issue-analysis-auto-bot", 7),
            ("status-11:issue-analysis-bot", 8),
        ],
    )
    def test_stage_label_maps_to_position(self, label: str, expected: int) -> None:
        issue = make_issue_data(labels=["enhancement", label])
        assert stage_index(issue) == expected

    def test_analyse_issue_comes_last(self) -> None:
        assert PRIORITY_ORDER[-1] == "status-11:issue-analysis-bot"
        assert PRIORITY_ORDER.index(
            "status-11:issue-analysis-bot"
        ) > PRIORITY_ORDER.index("status-02:awaiting-planning")

    def test_analyse_issue_auto_comes_directly_before_analyse_issue(self) -> None:
        assert PRIORITY_ORDER[-2] == "status-11a:issue-analysis-auto-bot"

    def test_issue_without_stage_label_sorts_last(self) -> None:
        issue = make_issue_data(labels=["bug", "status-01:created"])
        assert stage_index(issue) == len(PRIORITY_ORDER)


class TestFilterEligibleIssues:
    """_filter_eligible_issues keeps input order."""

    @patch("mcp_coder.workflows.coordinator.core.load_labels_config")
    def test_keeps_input_order(self, mock_load_config: MagicMock) -> None:
        mock_load_config.return_value = {
            "workflow_labels": [
                {"name": "status-02:awaiting-planning", "category": "bot_pickup"},
                {"name": "status-08:ready-pr", "category": "bot_pickup"},
            ],
            "ignore_labels": [],
        }
        issues = [
            make_issue_data(number=1, labels=["status-02:awaiting-planning"]),
            make_issue_data(number=2, labels=["status-08:ready-pr"]),
        ]

        result = _filter_eligible_issues(issues)

        assert [issue["number"] for issue in result] == [1, 2]

    @patch("mcp_coder.workflows.coordinator.core.load_labels_config")
    def test_ignore_label_matches_ignoring_case(
        self, mock_load_config: MagicMock
    ) -> None:
        """An issue labelled 'Blocked' is excluded when config has 'blocked'."""
        mock_load_config.return_value = {
            "workflow_labels": [
                {"name": "status-02:awaiting-planning", "category": "bot_pickup"},
            ],
            "ignore_labels": [{"name": "blocked"}],
        }
        issues = [
            make_issue_data(
                number=1, labels=["status-02:awaiting-planning", "Blocked"]
            ),
            make_issue_data(number=2, labels=["status-02:awaiting-planning"]),
        ]

        result = _filter_eligible_issues(issues)

        assert [issue["number"] for issue in result] == [2]

    @pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
    @patch("mcp_coder.workflows.coordinator.core.load_labels_config")
    def test_skips_ignore_label_or_open_native_blocker(
        self,
        mock_load_config: MagicMock,
        extra_labels: list[str],
        fields: dict[str, Any],
        reason: str | None,
    ) -> None:
        """An ignore label or an open native blocker excludes the issue."""
        mock_load_config.return_value = _BLOCKER_LABELS_CONFIG
        issue = make_issue_data(
            number=1, labels=["status-02:awaiting-planning", *extra_labels], **fields
        )

        result = _filter_eligible_issues([issue])

        expected = [] if reason is not None else [1]
        assert [i["number"] for i in result] == expected

    @pytest.mark.parametrize(
        "fields",
        [
            pytest.param({}, id="no-blocker"),
            pytest.param({"blocked_by_open": 1}, id="open-blocker"),
            pytest.param({"blocked_by_open": 0}, id="blocker-closed"),
        ],
    )
    def test_analysed_awaiting_blocker_never_dispatched(
        self, fields: dict[str, Any]
    ) -> None:
        """The bundled 01b label is human_action, so no bot picks it up."""
        issue = make_issue_data(
            number=1, labels=["status-01b:analysed-awaiting-blocker"], **fields
        )

        assert not _filter_eligible_issues([issue])


class TestGetEligibleIssues:
    """Tests for get_eligible_issues function."""

    @patch("mcp_coder.workflows.coordinator.core.IssueManager")
    @patch("mcp_coder.workflows.coordinator.core.load_labels_config")
    def test_get_eligible_issues_filters_by_bot_pickup_labels(
        self, mock_load_config: MagicMock, mock_issue_manager_class: MagicMock
    ) -> None:
        """Test filtering issues by bot_pickup labels."""
        # Setup - Mock label configuration
        mock_load_config.return_value = {
            "workflow_labels": [
                {"name": "status-01:created", "category": "human_action"},
                {"name": "status-02:awaiting-planning", "category": "bot_pickup"},
                {"name": "status-05:plan-ready", "category": "bot_pickup"},
                {"name": "status-08:ready-pr", "category": "bot_pickup"},
                {"name": "status-03:planning", "category": "bot_busy"},
            ],
            "ignore_labels": [{"name": "Overview"}],
        }

        # Setup - Mock IssueManager instance
        mock_issue_manager = MagicMock()
        mock_issue_manager_class.return_value = mock_issue_manager

        # Mock issue list with mixed labels
        mock_issue_manager.list_issues.return_value = [
            # Issue with valid bot_pickup label - should be included
            make_issue_data(
                labels=["status-02:awaiting-planning", "enhancement"],
                url="https://github.com/user/repo/issues/1",
            ),
            # Issue with no bot_pickup label - should be excluded
            make_issue_data(
                number=2,
                labels=["status-01:created", "bug"],
                url="https://github.com/user/repo/issues/2",
            ),
            # Another valid issue with bot_pickup label - should be included
            make_issue_data(
                number=4,
                labels=["status-08:ready-pr"],
                url="https://github.com/user/repo/issues/4",
            ),
        ]

        # Execute
        result = get_eligible_issues(mock_issue_manager)

        # Verify - only issues with exactly one bot_pickup label
        # Input order is kept; the coordinator sorts globally
        assert [issue["number"] for issue in result] == [1, 4]

        # Verify IssueManager.list_issues was called with correct params
        mock_issue_manager.list_issues.assert_called_once_with(
            state="open", include_pull_requests=False
        )

    @patch("mcp_coder.workflows.coordinator.core.load_labels_config")
    def test_ignore_label_matches_ignoring_case(
        self, mock_load_config: MagicMock
    ) -> None:
        """An issue labelled 'Blocked' is excluded when config has 'blocked'."""
        mock_load_config.return_value = {
            "workflow_labels": [
                {"name": "status-02:awaiting-planning", "category": "bot_pickup"},
            ],
            "ignore_labels": [{"name": "blocked"}],
        }
        mock_issue_manager = MagicMock()
        mock_issue_manager.list_issues.return_value = [
            make_issue_data(
                number=1, labels=["status-02:awaiting-planning", "Blocked"]
            ),
            make_issue_data(number=2, labels=["status-02:awaiting-planning"]),
        ]

        result = get_eligible_issues(mock_issue_manager)

        assert [issue["number"] for issue in result] == [2]

    @pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
    @patch("mcp_coder.workflows.coordinator.core.IssueManager")
    @patch("mcp_coder.workflows.coordinator.core.load_labels_config")
    def test_skips_ignore_label_or_open_native_blocker(
        self,
        mock_load_config: MagicMock,
        mock_issue_manager_class: MagicMock,
        extra_labels: list[str],
        fields: dict[str, Any],
        reason: str | None,
    ) -> None:
        """An ignore label or an open native blocker excludes the issue."""
        mock_load_config.return_value = _BLOCKER_LABELS_CONFIG
        mock_issue_manager = MagicMock()
        mock_issue_manager_class.return_value = mock_issue_manager
        mock_issue_manager.list_issues.return_value = [
            make_issue_data(
                number=1,
                labels=["status-02:awaiting-planning", *extra_labels],
                **fields,
            )
        ]

        result = get_eligible_issues(mock_issue_manager)

        expected = [] if reason is not None else [1]
        assert [i["number"] for i in result] == expected

    def test_parked_sink_receives_blocked_issue(self) -> None:
        """The sink collects park candidates; the return value is unchanged."""
        blocked = make_issue_data(
            number=1, labels=["status-02:awaiting-planning"], blocked_by_open=1
        )
        eligible = make_issue_data(number=2, labels=["status-02:awaiting-planning"])
        mock_issue_manager = MagicMock()
        mock_issue_manager.list_issues.return_value = [blocked, eligible]
        sink: list[ParkCandidate] = []

        result = get_eligible_issues(mock_issue_manager, parked=sink)

        assert [issue["number"] for issue in result] == [2]
        assert sink == [
            ParkCandidate(
                blocked,
                "status-02:awaiting-planning",
                "status-01b:analysed-awaiting-blocker",
            )
        ]
