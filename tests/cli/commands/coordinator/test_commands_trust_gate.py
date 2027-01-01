"""Tests for the issue body-trust gate in execute_coordinator_run."""

import argparse
import logging
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.coordinator.commands import execute_coordinator_run
from mcp_coder.mcp_workspace_github import (
    BodyTrust,
    BodyTrustResult,
    GitHubRateLimitError,
    IssueData,
)
from mcp_coder.workflows.coordinator import DispatchResult
from tests.github_factories import make_issue_data

_COMMANDS = "mcp_coder.cli.commands.coordinator.commands"
_CYCLE = "mcp_coder.workflows.coordinator.cycle"
EXECUTOR_JOB_URL = "https://jenkins.example.com/job/MCP_Coder/job/executor-test/"

TRUSTED = BodyTrustResult(status=BodyTrust.TRUSTED, reason="")
UNTRUSTED = BodyTrustResult(status=BodyTrust.UNTRUSTED, reason="author not trusted")
LOOKUP_FAILED = BodyTrustResult(
    status=BodyTrust.LOOKUP_FAILED, reason="ConnectionError"
)


def _issue(number: int, label: str = "status-05:plan-ready") -> IssueData:
    return make_issue_data(number=number, labels=[label])


def _args() -> argparse.Namespace:
    return argparse.Namespace(
        command="coordinator",
        repo="mcp_coder",
        all=False,
        log_level="INFO",
        force_refresh=False,
    )


def _dispatched_numbers(dispatch: MagicMock) -> list[int]:
    return [c.kwargs["issue"]["number"] for c in dispatch.call_args_list]


def _summary_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and r.getMessage().startswith("Skipped ")
    ]


_UNTRUSTED_HINT = (
    "with untrusted body (review the body, then edit it as the token user,"
    " allowlist the author or remove the label)"
)
_LOOKUP_HINT = (
    "body trust lookup failed (check the token and GitHub,"
    " or edit the body as the token user)"
)


@pytest.fixture
def mocks(_trusted_issue_bodies: MagicMock) -> Iterator[dict[str, MagicMock]]:
    """Patch everything around execute_coordinator_run for one repo.

    Yields:
        The patched callables keyed by name.
    """
    repo_config = {
        "repo_url": "https://github.com/user/mcp_coder.git",
        "executor_job_path": "MCP_Coder/executor-test",
        "github_credentials_id": "github-pat-123",
        "executor_os": "linux",
    }
    with (
        patch(f"{_COMMANDS}.create_default_config", return_value=False),
        patch(
            f"{_COMMANDS}.get_jenkins_credentials",
            return_value=("https://jenkins.example.com", "u", "t"),
        ),
        patch(f"{_COMMANDS}.JenkinsClient") as jenkins_cls,
        patch(f"{_CYCLE}.load_repo_config", return_value=repo_config),
        patch(f"{_CYCLE}.IssueManager") as issue_mgr_cls,
        patch(f"{_CYCLE}.IssueBranchManager"),
        patch(f"{_CYCLE}.get_all_cached_issues") as get_cached,
        patch(f"{_CYCLE}.get_eligible_issues") as get_eligible,
        patch(
            f"{_CYCLE}.dispatch_workflow", return_value=DispatchResult.STARTED
        ) as dispatch,
        patch(f"{_CYCLE}.update_issue_labels_in_cache") as update_cache,
    ):
        jenkins = jenkins_cls.return_value
        jenkins.get_job_url.return_value = EXECUTOR_JOB_URL
        jenkins.get_recent_builds.return_value = []
        yield {
            "trust": _trusted_issue_bodies,
            "issue_mgr": issue_mgr_cls.return_value,
            "get_cached": get_cached,
            "get_eligible": get_eligible,
            "dispatch": dispatch,
            "update_cache": update_cache,
        }


class TestCoordinatorTrustGate:
    """Only issues with a trusted body are dispatched."""

    def test_trusted_dispatched_untrusted_skipped(
        self, mocks: dict[str, MagicMock]
    ) -> None:
        mocks["get_cached"].return_value = [_issue(1), _issue(2)]
        mocks["trust"].side_effect = [TRUSTED, UNTRUSTED]

        result = execute_coordinator_run(_args())

        assert result == 0
        assert _dispatched_numbers(mocks["dispatch"]) == [1]
        assert mocks["update_cache"].call_count == 1
        assert mocks["update_cache"].call_args.kwargs["issue_number"] == 1
        issue_mgr = mocks["issue_mgr"]
        issue_mgr.transition_issue_label.assert_not_called()
        issue_mgr.add_labels.assert_not_called()
        issue_mgr.remove_labels.assert_not_called()
        issue_mgr.set_labels.assert_not_called()
        issue_mgr.add_comment.assert_not_called()

    def test_lookup_failed_not_dispatched(self, mocks: dict[str, MagicMock]) -> None:
        mocks["get_cached"].return_value = [_issue(7)]
        mocks["trust"].return_value = LOOKUP_FAILED

        result = execute_coordinator_run(_args())

        assert result == 0
        mocks["dispatch"].assert_not_called()
        mocks["update_cache"].assert_not_called()

    def test_summary_names_numbers_reasons_and_count(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["get_cached"].return_value = [_issue(12), _issue(13), _issue(15)]
        mocks["trust"].side_effect = [UNTRUSTED, TRUSTED, LOOKUP_FAILED]

        with caplog.at_level(logging.DEBUG):
            execute_coordinator_run(_args())

        assert _summary_lines(caplog) == [
            f"Skipped 1 issue(s) in mcp_coder {_UNTRUSTED_HINT}: "
            "#12 (author not trusted)",
            f"Skipped 1 issue(s) in mcp_coder: {_LOOKUP_HINT}: #15 (ConnectionError)",
        ]

    def test_summary_groups_issues_per_status(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        lookup_graphql = BodyTrustResult(
            status=BodyTrust.LOOKUP_FAILED, reason="GraphQL error"
        )
        mocks["get_cached"].return_value = [
            _issue(1),
            _issue(2),
            _issue(3),
            _issue(4),
        ]
        mocks["trust"].side_effect = [UNTRUSTED, lookup_graphql, UNTRUSTED, TRUSTED]

        with caplog.at_level(logging.DEBUG):
            execute_coordinator_run(_args())

        assert _summary_lines(caplog) == [
            f"Skipped 2 issue(s) in mcp_coder {_UNTRUSTED_HINT}: "
            "#1 (author not trusted), #3 (author not trusted)",
            f"Skipped 1 issue(s) in mcp_coder: {_LOOKUP_HINT}: #2 (GraphQL error)",
        ]

    def test_summary_repeated_on_every_run(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["get_cached"].return_value = [_issue(1), _issue(2)]
        mocks["trust"].side_effect = [UNTRUSTED, LOOKUP_FAILED] * 2

        with caplog.at_level(logging.DEBUG):
            execute_coordinator_run(_args())
            first = _summary_lines(caplog)
            caplog.clear()
            execute_coordinator_run(_args())
            second = _summary_lines(caplog)

        assert len(first) == 2
        assert second == first

    def test_no_summary_when_nothing_skipped(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["get_cached"].return_value = [_issue(1), _issue(2)]

        with caplog.at_level(logging.DEBUG):
            execute_coordinator_run(_args())

        assert not _summary_lines(caplog)
        assert _dispatched_numbers(mocks["dispatch"]) == [1, 2]

    def test_issue_without_workflow_label_not_looked_up(
        self, mocks: dict[str, MagicMock]
    ) -> None:
        mocks["get_cached"].return_value = [
            _issue(1),
            _issue(2, label="bug"),
            _issue(3),
        ]

        execute_coordinator_run(_args())

        assert mocks["trust"].call_count == 2
        looked_up = [c.args[1]["number"] for c in mocks["trust"].call_args_list]
        assert looked_up == [1, 3]

    def test_rate_limit_mid_loop_stops_run(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["get_cached"].return_value = [_issue(1), _issue(2), _issue(3)]
        mocks["trust"].side_effect = [
            UNTRUSTED,
            TRUSTED,
            GitHubRateLimitError("limited"),
        ]

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(_args())

        assert result == 0
        assert _dispatched_numbers(mocks["dispatch"]) == [2]
        assert _summary_lines(caplog) == [
            f"Skipped 1 issue(s) in mcp_coder {_UNTRUSTED_HINT}: "
            "#1 (author not trusted)"
        ]

    def test_summary_logged_on_early_return(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["get_cached"].return_value = [_issue(1), _issue(2)]
        mocks["trust"].side_effect = [UNTRUSTED, TRUSTED]
        mocks["dispatch"].side_effect = RuntimeError("jenkins down")

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(_args())

        assert result == 1
        assert _summary_lines(caplog) == [
            f"Skipped 1 issue(s) in mcp_coder {_UNTRUSTED_HINT}: "
            "#1 (author not trusted)"
        ]

    def test_fallback_fetch_is_gated(self, mocks: dict[str, MagicMock]) -> None:
        fallback_issue = _issue(9)
        mocks["get_cached"].side_effect = RuntimeError("cache broken")
        mocks["get_eligible"].return_value = [fallback_issue]
        mocks["trust"].return_value = UNTRUSTED

        result = execute_coordinator_run(_args())

        assert result == 0
        mocks["trust"].assert_called_once_with(mocks["issue_mgr"], fallback_issue)
        mocks["dispatch"].assert_not_called()


class TestCoordinatorDispatchResult:
    """How execute_coordinator_run reacts to each DispatchResult."""

    def test_not_started_still_updates_cache_and_continues(
        self, mocks: dict[str, MagicMock]
    ) -> None:
        mocks["get_cached"].return_value = [_issue(1), _issue(2)]
        mocks["dispatch"].side_effect = [
            DispatchResult.NOT_STARTED,
            DispatchResult.STARTED,
        ]

        result = execute_coordinator_run(_args())

        assert result == 0
        assert _dispatched_numbers(mocks["dispatch"]) == [1, 2]
        cached = [
            c.kwargs["issue_number"] for c in mocks["update_cache"].call_args_list
        ]
        assert cached == [1, 2]

    def test_label_not_updated_stops_run_with_exit_1(
        self, mocks: dict[str, MagicMock]
    ) -> None:
        mocks["get_cached"].return_value = [_issue(1), _issue(2)]
        mocks["dispatch"].return_value = DispatchResult.STARTED_LABEL_NOT_UPDATED

        result = execute_coordinator_run(_args())

        assert result == 1
        assert _dispatched_numbers(mocks["dispatch"]) == [1]
        mocks["update_cache"].assert_not_called()
