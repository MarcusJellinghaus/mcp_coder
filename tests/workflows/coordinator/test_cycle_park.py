"""Tests for the park gate inside run_dispatch_cycle."""

import logging
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflows.coordinator import DispatchRecord, DispatchResult
from mcp_coder.workflows.coordinator.cycle import run_dispatch_cycle
from mcp_coder.workflows.coordinator.park import ParkCandidate
from tests.github_factories import make_issue_data

_CYCLE = "mcp_coder.workflows.coordinator.cycle"
_PARK = "mcp_coder.workflows.coordinator.park"

AWAITING_PLANNING = "status-02:awaiting-planning"
AWAITING_BLOCKER = "status-01b:analysed-awaiting-blocker"
PLAN_READY = "status-05:plan-ready"
JOB_A = "Jobs/A"
URL_A = "https://jenkins.example.com/job/Jobs/job/A/"
REPO_A = "user/repo_a"
AVAILABLE_LABELS = [
    {"name": AWAITING_PLANNING, "color": "000000", "description": ""},
    {"name": AWAITING_BLOCKER, "color": "000000", "description": ""},
]


class _Env:
    """Patched collaborators of run_dispatch_cycle for repo_a."""

    def __init__(self, mocks: dict[str, MagicMock]) -> None:
        self.client: MagicMock = mocks["client"]
        self.issue_manager: MagicMock = mocks["issue_manager"]
        self.get_cached: MagicMock = mocks["get_cached"]
        self.dispatch: MagicMock = mocks["dispatch"]
        self.update_label: MagicMock = mocks["update_label"]
        self.park_cache: MagicMock = mocks["park_cache"]

    def run(self, records: list[DispatchRecord] | None = None) -> Any:
        return run_dispatch_cycle(
            ["repo_a"],
            self.client,
            force_refresh=False,
            log_level="INFO",
            delay=0,
            records=records,
        )


@pytest.fixture
def env() -> Iterator[_Env]:
    """Patch the GitHub side of run_dispatch_cycle and the park write helpers.

    Yields:
        The fake client and the patched callables.
    """
    with (
        patch(
            f"{_CYCLE}.load_repo_config",
            return_value={
                "repo_url": "https://github.com/user/repo_a.git",
                "executor_job_path": JOB_A,
                "github_credentials_id": "github-pat-123",
                "executor_os": "linux",
            },
        ),
        patch(f"{_CYCLE}.validate_repo_config"),
        patch(f"{_CYCLE}.get_cache_refresh_minutes", return_value=1440),
        patch(f"{_CYCLE}.IssueManager") as issue_manager_cls,
        patch(f"{_CYCLE}.IssueBranchManager"),
        patch(f"{_CYCLE}.get_all_cached_issues") as get_cached,
        patch(f"{_CYCLE}.dispatch_workflow") as dispatch,
        patch(f"{_CYCLE}.update_issue_labels_in_cache"),
        patch(f"{_PARK}.update_workflow_label", return_value=True) as update_label,
        patch(f"{_PARK}.update_issue_labels_in_cache") as park_cache,
    ):
        client = MagicMock()
        client.get_job_url.return_value = URL_A
        client.get_recent_builds.return_value = []
        dispatch.return_value = DispatchResult.STARTED
        issue_manager = issue_manager_cls.return_value
        issue_manager.get_available_labels.return_value = AVAILABLE_LABELS
        get_cached.return_value = [
            make_issue_data(number=7, labels=[AWAITING_PLANNING], blocked_by_open=2),
            make_issue_data(number=1, labels=[PLAN_READY]),
        ]
        yield _Env(
            {
                "client": client,
                "issue_manager": issue_manager,
                "get_cached": get_cached,
                "dispatch": dispatch,
                "update_label": update_label,
                "park_cache": park_cache,
            }
        )


def _dispatched(env: _Env) -> list[int]:
    return [c.kwargs["issue"]["number"] for c in env.dispatch.call_args_list]


class TestParkGate:
    """Blocked issues at a promotion target are parked during collection."""

    def test_cached_path_parks_and_dispatches(self, env: _Env) -> None:
        records: list[DispatchRecord] = []

        result = env.run(records)

        assert result.failed is False
        env.update_label.assert_called_once()
        assert env.update_label.call_args.kwargs["validated_issue_number"] == 7
        env.park_cache.assert_called_once()
        assert _dispatched(env) == [1]
        assert records == [
            DispatchRecord("park", REPO_A, 7, None),
            DispatchRecord("dispatch", REPO_A, 1, DispatchResult.STARTED),
        ]
        assert [r.kind for r in records] == ["park", "dispatch"]

    def test_ignore_label_wins(self, env: _Env) -> None:
        env.get_cached.return_value = [
            make_issue_data(
                number=7, labels=[AWAITING_PLANNING, "blocked"], blocked_by_open=2
            ),
        ]
        records: list[DispatchRecord] = []

        result = env.run(records)

        assert result.failed is False
        env.issue_manager.get_available_labels.assert_not_called()
        env.update_label.assert_not_called()
        env.dispatch.assert_not_called()
        assert not records

    def test_fallback_path_parks_from_sink(self, env: _Env) -> None:
        env.get_cached.side_effect = RuntimeError("cache broken")
        issue = make_issue_data(number=7, labels=[AWAITING_PLANNING], blocked_by_open=2)

        def fill_sink(
            _manager: Any, parked: list[ParkCandidate] | None = None
        ) -> list[Any]:
            assert parked is not None
            parked.append(ParkCandidate(issue, AWAITING_PLANNING, AWAITING_BLOCKER))
            return []

        records: list[DispatchRecord] = []
        with patch(
            f"{_CYCLE}.get_eligible_issues", side_effect=fill_sink
        ) as get_eligible:
            result = env.run(records)

        assert result.failed is False
        get_eligible.assert_called_once()
        env.update_label.assert_called_once()
        assert env.update_label.call_args.kwargs["validated_issue_number"] == 7
        assert records == [DispatchRecord("park", REPO_A, 7, None)]

    def test_busy_job_does_not_park(self, env: _Env) -> None:
        records: list[DispatchRecord] = []
        with patch(f"{_CYCLE}.find_waiting_build", return_value=True):
            result = env.run(records)

        assert result.failed is False
        env.get_cached.assert_not_called()
        env.issue_manager.get_available_labels.assert_not_called()
        env.update_label.assert_not_called()
        assert not records

    def test_missing_target_label_warns_and_continues(
        self, env: _Env, caplog: pytest.LogCaptureFixture
    ) -> None:
        env.issue_manager.get_available_labels.return_value = AVAILABLE_LABELS[:1]
        caplog.set_level(logging.INFO)
        records: list[DispatchRecord] = []

        result = env.run(records)

        assert result.failed is False
        warnings = [
            r.getMessage()
            for r in caplog.records
            if r.name == _PARK and r.levelno == logging.WARNING
        ]
        assert len(warnings) == 1
        assert AWAITING_BLOCKER in warnings[0]
        env.update_label.assert_not_called()
        assert _dispatched(env) == [1]
        assert records == [
            DispatchRecord("dispatch", REPO_A, 1, DispatchResult.STARTED)
        ]

    def test_failed_park_write_gets_no_record(self, env: _Env) -> None:
        env.update_label.return_value = False
        records: list[DispatchRecord] = []

        result = env.run(records)

        assert result.failed is False
        env.update_label.assert_called_once()
        assert records == [
            DispatchRecord("dispatch", REPO_A, 1, DispatchResult.STARTED)
        ]

    def test_parks_without_records_sink(self, env: _Env) -> None:
        result = env.run(None)

        assert result.failed is False
        env.update_label.assert_called_once()
        assert _dispatched(env) == [1]
