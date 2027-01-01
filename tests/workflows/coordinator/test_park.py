"""Tests for park selection (issues_to_park) and the park write (park_issues)."""

import logging
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import (
    LabelCatalogue,
    catalogue_from_config,
    load_label_catalogue,
)
from mcp_coder.mcp_workspace_github import (
    GithubException,
    GitHubRateLimitError,
    IssueData,
    RepoIdentifier,
)
from mcp_coder.workflows.coordinator.park import (
    ParkCandidate,
    issues_to_park,
    park_issues,
)
from tests.github_factories import make_issue_data

AWAITING_PLANNING = "status-02:awaiting-planning"
AWAITING_BLOCKER = "status-01b:analysed-awaiting-blocker"
PARK_LOGGER = "mcp_coder.workflows.coordinator.park"


@pytest.fixture
def catalogue() -> LabelCatalogue:
    """The bundled label catalogue."""
    return load_label_catalogue()


def _without_blocked_by_open(issue: IssueData) -> IssueData:
    """Return the issue with the blocked_by_open key removed."""
    data: dict[str, Any] = dict(issue)
    data.pop("blocked_by_open", None)
    return data  # type: ignore[return-value]


class TestIssuesToPark:
    """issues_to_park selects blocked issues at a promotion target."""

    def test_blocked_awaiting_planning_is_parked(
        self, catalogue: LabelCatalogue
    ) -> None:
        issue = make_issue_data(
            number=518, labels=[AWAITING_PLANNING], blocked_by_open=2
        )

        result = issues_to_park([issue], catalogue)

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
        catalogue: LabelCatalogue,
        labels: list[str],
        fields: dict[str, Any],
    ) -> None:
        issue = make_issue_data(labels=labels, **fields)

        assert not issues_to_park([issue], catalogue)

    def test_blocked_by_open_missing_is_not_parked(
        self, catalogue: LabelCatalogue
    ) -> None:
        issue = _without_blocked_by_open(make_issue_data(labels=[AWAITING_PLANNING]))
        assert "blocked_by_open" not in issue

        assert not issues_to_park([issue], catalogue)

    def test_keeps_input_order(self, catalogue: LabelCatalogue) -> None:
        issues = [
            make_issue_data(number=n, labels=[AWAITING_PLANNING], blocked_by_open=1)
            for n in (3, 1, 2)
        ]

        result = issues_to_park(issues, catalogue)

        assert [c.issue["number"] for c in result] == [3, 1, 2]


def _label(name: str, category: str, **extra: Any) -> dict[str, Any]:
    """A workflow-label entry with internal id ``<name>_id``."""
    return {
        "internal_id": f"{name}_id",
        "name": name,
        "color": "000000",
        "description": name,
        "category": category,
        **extra,
    }


class TestCustomConfig:
    """The park target comes from the configured promotions."""

    _CATALOGUE = catalogue_from_config(
        {
            "workflow_labels": [
                _label(
                    "triaged",
                    "human_action",
                    default=True,
                    promotes_to="ready",
                    promotes_to_when_blocked="on-hold",
                ),
                _label("ready", "bot_pickup"),
                _label("on-hold", "human_action"),
                _label("reviewed", "human_action", promotes_to="build"),
                _label("build", "bot_pickup"),
            ],
        }
    )

    def test_custom_names_are_honoured(self) -> None:
        issue = make_issue_data(labels=["ready"], blocked_by_open=1)

        result = issues_to_park([issue], self._CATALOGUE)

        assert result == [ParkCandidate(issue, "ready", "on-hold")]

    def test_promotion_without_blocked_target_yields_nothing(self) -> None:
        issue = make_issue_data(labels=["build"], blocked_by_open=1)

        assert not issues_to_park([issue], self._CATALOGUE)

    def test_park_issues_uses_the_catalogue_ids(self) -> None:
        issue = make_issue_data(number=7, labels=["ready"], blocked_by_open=1)
        manager = MagicMock()
        manager.get_available_labels.return_value = [{"name": "on-hold"}]
        with (
            patch(
                "mcp_coder.workflows.coordinator.park.update_workflow_label",
                return_value=True,
            ) as update_label,
            patch("mcp_coder.workflows.coordinator.park.update_issue_labels_in_cache"),
        ):
            result = park_issues(
                "repo",
                RepoIdentifier.from_full_name("owner/repo"),
                manager,
                [ParkCandidate(issue, "ready", "on-hold")],
                self._CATALOGUE,
            )

        assert [c.issue["number"] for c in result] == [7]
        assert update_label.call_args.args[1:] == ("ready_id", "on-hold_id")


REPO_ID = RepoIdentifier.from_full_name("owner/mcp_coder")
AVAILABLE_LABELS = [
    {"name": AWAITING_PLANNING, "color": "000000", "description": ""},
    {"name": AWAITING_BLOCKER, "color": "000000", "description": ""},
]


class _Mocks:
    """Patched write helpers of the park module."""

    def __init__(self, update_label: MagicMock, update_cache: MagicMock) -> None:
        self.update_label = update_label
        self.update_cache = update_cache


@pytest.fixture
def mocks() -> Iterator[_Mocks]:
    """Patch update_workflow_label (succeeds) and update_issue_labels_in_cache."""
    with (
        patch(
            "mcp_coder.workflows.coordinator.park.update_workflow_label",
            return_value=True,
        ) as update_label,
        patch(
            "mcp_coder.workflows.coordinator.park.update_issue_labels_in_cache"
        ) as update_cache,
    ):
        yield _Mocks(update_label, update_cache)


@pytest.fixture
def issue_manager() -> MagicMock:
    """IssueManager mock whose repository has both workflow labels."""
    manager = MagicMock()
    manager.get_available_labels.return_value = AVAILABLE_LABELS
    return manager


def _candidate(number: int, blocked_by_open: int = 2) -> ParkCandidate:
    issue = make_issue_data(
        number=number, labels=[AWAITING_PLANNING], blocked_by_open=blocked_by_open
    )
    return ParkCandidate(issue, AWAITING_PLANNING, AWAITING_BLOCKER)


def _park_records(caplog: pytest.LogCaptureFixture, level: int) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == PARK_LOGGER and r.levelno == level
    ]


class TestParkIssues:
    """park_issues moves each candidate to its blocked target label."""

    def test_happy_path(
        self,
        mocks: _Mocks,
        issue_manager: MagicMock,
        catalogue: LabelCatalogue,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        caplog.set_level(logging.DEBUG)

        result = park_issues(
            "mcp_coder", REPO_ID, issue_manager, [_candidate(518)], catalogue
        )

        assert [c.issue["number"] for c in result] == [518]
        mocks.update_label.assert_called_once_with(
            issue_manager,
            "awaiting_planning",
            "analysed_awaiting_blocker",
            validated_issue_number=518,
            log_level=logging.DEBUG,
        )
        mocks.update_cache.assert_called_once_with(
            REPO_ID,
            issue_number=518,
            old_label=AWAITING_PLANNING,
            new_label=AWAITING_BLOCKER,
        )
        assert _park_records(caplog, logging.INFO) == [
            "coordinator: mcp_coder #518 has 2 open blockers → status-01b"
        ]
        assert not _park_records(caplog, logging.WARNING)

    def test_singular_blocker_wording(
        self,
        mocks: _Mocks,
        issue_manager: MagicMock,
        catalogue: LabelCatalogue,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        caplog.set_level(logging.INFO)

        park_issues(
            "mcp_coder",
            REPO_ID,
            issue_manager,
            [_candidate(518, blocked_by_open=1)],
            catalogue,
        )

        assert _park_records(caplog, logging.INFO) == [
            "coordinator: mcp_coder #518 has 1 open blocker → status-01b"
        ]

    def test_empty_candidates(
        self, mocks: _Mocks, issue_manager: MagicMock, catalogue: LabelCatalogue
    ) -> None:
        assert not park_issues("mcp_coder", REPO_ID, issue_manager, [], catalogue)

        issue_manager.get_available_labels.assert_not_called()
        mocks.update_label.assert_not_called()

    def test_missing_target_label(
        self,
        mocks: _Mocks,
        issue_manager: MagicMock,
        catalogue: LabelCatalogue,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        issue_manager.get_available_labels.return_value = AVAILABLE_LABELS[:1]
        caplog.set_level(logging.INFO)

        result = park_issues(
            "mcp_coder", REPO_ID, issue_manager, [_candidate(518)], catalogue
        )

        assert not result
        warnings = _park_records(caplog, logging.WARNING)
        assert len(warnings) == 1
        assert "label(s) missing" in warnings[0]
        assert AWAITING_BLOCKER in warnings[0]
        mocks.update_label.assert_not_called()
        mocks.update_cache.assert_not_called()

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(ValueError("boom"), id="value-error"),
            pytest.param(GithubException(500, {"message": "server"}), id="github-500"),
        ],
    )
    def test_label_lookup_failure(
        self,
        mocks: _Mocks,
        issue_manager: MagicMock,
        catalogue: LabelCatalogue,
        caplog: pytest.LogCaptureFixture,
        error: Exception,
    ) -> None:
        issue_manager.get_available_labels.side_effect = error
        caplog.set_level(logging.INFO)

        result = park_issues(
            "mcp_coder", REPO_ID, issue_manager, [_candidate(518)], catalogue
        )

        assert not result
        warnings = _park_records(caplog, logging.WARNING)
        assert len(warnings) == 1
        assert "label lookup failed, nothing parked" in warnings[0]
        mocks.update_label.assert_not_called()

    def test_label_lookup_rate_limit_propagates(
        self, mocks: _Mocks, issue_manager: MagicMock, catalogue: LabelCatalogue
    ) -> None:
        issue_manager.get_available_labels.side_effect = GitHubRateLimitError("limited")

        with pytest.raises(GitHubRateLimitError):
            park_issues(
                "mcp_coder", REPO_ID, issue_manager, [_candidate(518)], catalogue
            )

        mocks.update_label.assert_not_called()

    def test_failed_transition_skips_issue(
        self,
        mocks: _Mocks,
        issue_manager: MagicMock,
        catalogue: LabelCatalogue,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        mocks.update_label.side_effect = [False, True]
        caplog.set_level(logging.INFO)

        result = park_issues(
            "mcp_coder",
            REPO_ID,
            issue_manager,
            [_candidate(518), _candidate(519)],
            catalogue,
        )

        assert [c.issue["number"] for c in result] == [519]
        assert _park_records(caplog, logging.WARNING) == [
            f"coordinator: mcp_coder #518 not parked at {AWAITING_BLOCKER}"
        ]
        mocks.update_cache.assert_called_once_with(
            REPO_ID,
            issue_number=519,
            old_label=AWAITING_PLANNING,
            new_label=AWAITING_BLOCKER,
        )

    def test_cache_update_failure_still_parked(
        self,
        mocks: _Mocks,
        issue_manager: MagicMock,
        catalogue: LabelCatalogue,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        mocks.update_cache.side_effect = RuntimeError("cache broken")
        caplog.set_level(logging.INFO)

        result = park_issues(
            "mcp_coder", REPO_ID, issue_manager, [_candidate(518)], catalogue
        )

        assert [c.issue["number"] for c in result] == [518]
        warnings = _park_records(caplog, logging.WARNING)
        assert len(warnings) == 1
        assert "cache broken" in warnings[0]
