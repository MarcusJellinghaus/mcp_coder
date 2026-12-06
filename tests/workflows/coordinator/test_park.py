"""Tests for park selection (issues_to_park)."""

from typing import Any

import pytest

from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.coordinator.park import ParkCandidate, issues_to_park
from tests.github_factories import make_issue_data

AWAITING_PLANNING = "status-02:awaiting-planning"
AWAITING_BLOCKER = "status-01b:analysed-awaiting-blocker"


@pytest.fixture
def labels_config() -> dict[str, Any]:
    """The bundled labels.json."""
    return load_labels_config(get_labels_config_path())


def _without_blocked_by_open(issue: IssueData) -> IssueData:
    """Return the issue with the blocked_by_open key removed."""
    data: dict[str, Any] = dict(issue)
    data.pop("blocked_by_open", None)
    return data  # type: ignore[return-value]


class TestIssuesToPark:
    """issues_to_park selects blocked issues at a promotion target."""

    def test_blocked_awaiting_planning_is_parked(
        self, labels_config: dict[str, Any]
    ) -> None:
        issue = make_issue_data(
            number=518, labels=[AWAITING_PLANNING], blocked_by_open=2
        )

        result = issues_to_park([issue], labels_config)

        assert result == [ParkCandidate(issue, AWAITING_PLANNING, AWAITING_BLOCKER)]
        assert result[0].from_label == AWAITING_PLANNING
        assert result[0].to_label == AWAITING_BLOCKER

    @pytest.mark.parametrize(
        ("labels", "fields"),
        [
            pytest.param([AWAITING_PLANNING], {"blocked_by_open": 0}, id="zero"),
            pytest.param([AWAITING_PLANNING], {"blocked_by_open": None}, id="none"),
            pytest.param(
                [AWAITING_PLANNING, "blocked"], {"blocked_by_open": 1}, id="ignore"
            ),
            pytest.param(
                [AWAITING_PLANNING, "Wait"],
                {"blocked_by_open": 1},
                id="ignore-case-insensitive",
            ),
            pytest.param(
                [AWAITING_PLANNING],
                {"blocked_by_open": 1, "state": "closed"},
                id="closed",
            ),
            pytest.param(
                ["status-05:plan-ready"], {"blocked_by_open": 1}, id="other-pickup"
            ),
            pytest.param(
                [AWAITING_PLANNING, "status-05:plan-ready"],
                {"blocked_by_open": 1},
                id="two-pickup",
            ),
            pytest.param(
                ["status-01:created"], {"blocked_by_open": 1}, id="human-action"
            ),
        ],
    )
    def test_not_parked(
        self,
        labels_config: dict[str, Any],
        labels: list[str],
        fields: dict[str, Any],
    ) -> None:
        issue = make_issue_data(labels=labels, **fields)

        assert not issues_to_park([issue], labels_config)

    def test_blocked_by_open_missing_is_not_parked(
        self, labels_config: dict[str, Any]
    ) -> None:
        issue = _without_blocked_by_open(make_issue_data(labels=[AWAITING_PLANNING]))
        assert "blocked_by_open" not in issue

        assert not issues_to_park([issue], labels_config)

    def test_keeps_input_order(self, labels_config: dict[str, Any]) -> None:
        issues = [
            make_issue_data(number=n, labels=[AWAITING_PLANNING], blocked_by_open=1)
            for n in (3, 1, 2)
        ]

        result = issues_to_park(issues, labels_config)

        assert [c.issue["number"] for c in result] == [3, 1, 2]


class TestCustomConfig:
    """The park target comes from the configured promotions."""

    _CONFIG: dict[str, Any] = {
        "workflow_labels": [
            {
                "name": "triaged",
                "category": "human_action",
                "promotes_to": "ready",
                "promotes_to_when_blocked": "on-hold",
            },
            {"name": "ready", "category": "bot_pickup"},
            {"name": "on-hold", "category": "human_action"},
            {"name": "reviewed", "category": "human_action", "promotes_to": "build"},
            {"name": "build", "category": "bot_pickup"},
        ],
        "ignore_labels": [],
    }

    def test_custom_names_are_honoured(self) -> None:
        issue = make_issue_data(labels=["ready"], blocked_by_open=1)

        result = issues_to_park([issue], self._CONFIG)

        assert result == [ParkCandidate(issue, "ready", "on-hold")]

    def test_promotion_without_blocked_target_yields_nothing(self) -> None:
        issue = make_issue_data(labels=["build"], blocked_by_open=1)

        assert not issues_to_park([issue], self._CONFIG)
