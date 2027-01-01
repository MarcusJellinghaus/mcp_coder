from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflows.coordinator import PRIORITY_ORDER, get_eligible_issues
from mcp_coder.workflows.coordinator.core import (
    _drop_running_issues,
    _filter_eligible_issues,
    stage_index,
)
from mcp_coder.workflows.coordinator.park import ParkCandidate
from tests.github_factories import BLOCKER_CASES, make_issue_data
from tests.label_data import minimal_labels_config

_CORE_LOGGER = "mcp_coder.workflows.coordinator.core"
_CATALOGUE_TARGET = "mcp_coder.workflows.coordinator.core.load_label_catalogue"


def _workflow_label(internal_id: str, name: str, category: str) -> dict[str, Any]:
    return {
        "internal_id": internal_id,
        "name": name,
        "color": "000000",
        "description": internal_id,
        "category": category,
    }


def _loader(*extra: dict[str, Any]) -> Callable[[], LabelCatalogue]:
    """Return a ``load_label_catalogue`` stand-in: the minimal config plus ``extra``.

    The minimal config has ``status-02:awaiting-planning`` (bot_pickup), the
    ignore label ``blocked`` and one human_action and one bot_busy label.
    """
    config = minimal_labels_config()
    config["workflow_labels"].extend(extra)
    catalogue = catalogue_from_config(config)
    return lambda: catalogue


_READY_PR = _workflow_label("ready_pr", "status-08:ready-pr", "bot_pickup")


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

    @patch(_CATALOGUE_TARGET, _loader(_READY_PR))
    def test_keeps_input_order(self) -> None:
        issues = [
            make_issue_data(number=1, labels=["status-02:awaiting-planning"]),
            make_issue_data(number=2, labels=["status-08:ready-pr"]),
        ]

        result = _filter_eligible_issues(issues)

        assert [issue["number"] for issue in result] == [1, 2]

    @patch(_CATALOGUE_TARGET, _loader(_READY_PR))
    def test_two_bot_pickup_labels_excluded(self) -> None:
        issue = make_issue_data(
            number=1, labels=["status-02:awaiting-planning", "status-08:ready-pr"]
        )

        assert not _filter_eligible_issues([issue])

    @patch(_CATALOGUE_TARGET, _loader())
    def test_closed_issue_excluded(self) -> None:
        issue = make_issue_data(
            number=1, labels=["status-02:awaiting-planning"], state="closed"
        )

        assert not _filter_eligible_issues([issue])

    @patch(_CATALOGUE_TARGET, _loader())
    def test_ignore_label_matches_ignoring_case(self) -> None:
        """An issue labelled 'Blocked' is excluded when config has 'blocked'."""
        issues = [
            make_issue_data(
                number=1, labels=["status-02:awaiting-planning", "Blocked"]
            ),
            make_issue_data(number=2, labels=["status-02:awaiting-planning"]),
        ]

        result = _filter_eligible_issues(issues)

        assert [issue["number"] for issue in result] == [2]

    @pytest.mark.parametrize(("extra_labels", "fields", "reason"), BLOCKER_CASES)
    @patch(_CATALOGUE_TARGET, _loader())
    def test_skips_ignore_label_or_open_native_blocker(
        self,
        extra_labels: list[str],
        fields: dict[str, Any],
        reason: str | None,
    ) -> None:
        """An ignore label or an open native blocker excludes the issue."""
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


def _running_build(display_name: str) -> BuildInfo:
    return BuildInfo(
        job_path="Jobs/A",
        folder="Jobs",
        job_name="A",
        number=7,
        status="running",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        duration_ms=None,
        url="https://jenkins.example.com/job/Jobs/job/A/7/",
        display_name=display_name,
    )


class TestDropRunningIssues:
    """_drop_running_issues drops issues whose step already has a running build."""

    @pytest.mark.parametrize(
        ("display_name", "dropped"),
        [
            pytest.param("repo_a - #1 - implement - #7", True, id="same"),
            pytest.param("repo_b - #1 - implement - #7", False, id="other-repo"),
            pytest.param("repo_a - #2 - implement - #7", False, id="other-issue"),
            pytest.param("repo_a - #1 - create-plan - #7", False, id="other-step"),
            pytest.param("#7", False, id="unnamed"),
        ],
    )
    def test_one_running_build(
        self, display_name: str, dropped: bool, caplog: pytest.LogCaptureFixture
    ) -> None:
        issue = make_issue_data(number=1, labels=["status-05:plan-ready"])
        build = _running_build(display_name)

        with caplog.at_level(OUTPUT, logger=_CORE_LOGGER):
            result = _drop_running_issues("repo_a", [issue], [build])

        assert result == ([] if dropped else [issue])
        expected_line = (
            "Skipping issue #1 in repo_a: implement build already running "
            f"({build.url})"
        )
        assert (expected_line in caplog.messages) is dropped

    def test_issue_without_workflow_label_is_kept(self) -> None:
        issue = make_issue_data(number=1, labels=["bug"])
        build = _running_build("repo_a - #1 - implement - #7")

        assert _drop_running_issues("repo_a", [issue], [build]) == [issue]


class TestGetEligibleIssues:
    """Tests for get_eligible_issues function."""

    @patch("mcp_coder.workflows.coordinator.core.IssueManager")
    @patch(
        _CATALOGUE_TARGET,
        _loader(
            _workflow_label("plan_ready", "status-05:plan-ready", "bot_pickup"),
            _READY_PR,
        ),
    )
    def test_get_eligible_issues_filters_by_bot_pickup_labels(
        self, mock_issue_manager_class: MagicMock
    ) -> None:
        """Test filtering issues by bot_pickup labels."""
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

    @patch(_CATALOGUE_TARGET, _loader())
    def test_ignore_label_matches_ignoring_case(self) -> None:
        """An issue labelled 'Blocked' is excluded when config has 'blocked'."""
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
    @patch(_CATALOGUE_TARGET, _loader())
    def test_skips_ignore_label_or_open_native_blocker(
        self,
        mock_issue_manager_class: MagicMock,
        extra_labels: list[str],
        fields: dict[str, Any],
        reason: str | None,
    ) -> None:
        """An ignore label or an open native blocker excludes the issue."""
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
