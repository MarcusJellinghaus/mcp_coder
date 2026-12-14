"""Tests for JenkinsClient.get_builds_overview and JenkinsClient.get_job_builds.

python-jenkins is mocked; the pure query/selection logic is covered by
``test_builds.py``.
"""

import logging
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from jenkins import JenkinsException, TimeoutException

from mcp_coder.jenkins_operations.builds import build_tree_query
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError, JenkinsTimeoutError

from .conftest import BASE_URL, _mock_jenkins

_JENKINS = "mcp_coder.jenkins_operations.client.Jenkins"


def _build(
    number: int, timestamp: int, result: str | None = "SUCCESS"
) -> dict[str, Any]:
    """Build a raw Jenkins build dict with a LABEL parameter."""
    return {
        "number": number,
        "building": result is None,
        "result": result,
        "timestamp": timestamp,
        "duration": 1000,
        "url": f"{BASE_URL}/job/x/{number}/",
        "displayName": f"#{number}",
        "actions": [{"parameters": [{"name": "LABEL", "value": f"label {number}"}]}],
    }


def _job(path: str, *builds: dict[str, Any]) -> dict[str, Any]:
    """Return a job tree as get_info reports it for a job item."""
    return {"fullName": path, "url": f"{BASE_URL}/job/{path}/", "builds": list(builds)}


class TestGetBuildsOverview:
    """Tests for JenkinsClient.get_builds_overview."""

    @patch(_JENKINS)
    def test_one_request_per_distinct_path(self, mock_jenkins_class: MagicMock) -> None:
        """A repeated path is queried once, with parameters in the query."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.return_value = _job(
            "A/Executor", _build(1, 1_000_000), _build(2, 2_000_000, None)
        )

        client = JenkinsClient(BASE_URL, "user", "token")
        builds = client.get_builds_overview(["A/Executor", "A/Executor"], 5)

        mock_client.get_info.assert_called_once_with(
            item="job/A/job/Executor",
            query=build_tree_query(100, parameters=True),
        )
        assert [(b.number, b.status, b.label) for b in builds] == [
            (2, "running", "label 2"),
            (1, "success", "label 1"),
        ]

    @patch(_JENKINS)
    def test_two_paths_concatenated_in_order(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """Each path is one request; results are grouped by path in input order."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.side_effect = [
            _job("B/Executor", _build(1, 1_000_000)),
            _job("A/Executor", _build(7, 9_000_000), _build(6, 8_000_000)),
        ]

        client = JenkinsClient(BASE_URL, "user", "token")
        builds = client.get_builds_overview(["B/Executor", "A/Executor"], 1)

        assert [
            call.kwargs["item"] for call in mock_client.get_info.call_args_list
        ] == [
            "job/B/job/Executor",
            "job/A/job/Executor",
        ]
        assert [(b.job_path, b.number) for b in builds] == [
            ("B/Executor", 1),
            ("A/Executor", 7),
        ]

    @patch(_JENKINS)
    def test_failing_second_path_raises(
        self, mock_jenkins_class: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """One failing path raises JenkinsError; nothing is returned or logged as ERROR."""
        caplog.set_level(logging.DEBUG)
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.side_effect = [
            _job("A/Executor", _build(1, 1_000_000)),
            JenkinsException("boom"),
        ]

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as exc_info:
            client.get_builds_overview(["A/Executor", "B/Executor"], 5)

        assert str(exc_info.value).startswith(
            "Failed to list builds under 'B/Executor'"
        )
        assert not any(r.levelno >= logging.ERROR for r in caplog.records)

    @patch(_JENKINS)
    def test_malformed_tree_raises(
        self, mock_jenkins_class: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A build without a number is wrapped as JenkinsError."""
        caplog.set_level(logging.DEBUG)
        mock_client = _mock_jenkins(mock_jenkins_class)
        broken = _build(1, 1_000_000)
        del broken["number"]
        mock_client.get_info.return_value = _job("A/Executor", broken)

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as exc_info:
            client.get_builds_overview(["A/Executor"], 5)

        assert "Failed to list builds under 'A/Executor'" in str(exc_info.value)
        assert not any(r.levelno >= logging.ERROR for r in caplog.records)

    @patch(_JENKINS)
    def test_negative_limit_rejected_before_request(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """recent_limit below 0 raises ValueError without a request."""
        mock_client = _mock_jenkins(mock_jenkins_class)

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(ValueError):
            client.get_builds_overview(["A/Executor"], -1)

        mock_client.get_info.assert_not_called()


class TestGetJobBuilds:
    """Tests for JenkinsClient.get_job_builds."""

    @patch(_JENKINS)
    def test_requests_all_builds_range_with_parameters(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """One allBuilds range request with parameters; Jenkins order is kept."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.return_value = {
            "fullName": "A/Executor",
            "allBuilds": [_build(150, 2_000_000), _build(149, 3_000_000)],
        }

        client = JenkinsClient(BASE_URL, "user", "token")
        builds = client.get_job_builds("A/Executor", 100, 1000)

        mock_client.get_info.assert_called_once_with(
            item="job/A/job/Executor",
            query=(
                "?tree=fullName,allBuilds[number,building,result,timestamp,"
                "duration,url,displayName,actions[parameters[name,value]]]"
                "{100,1000}"
            ),
        )
        assert [(b.job_path, b.number, b.label) for b in builds] == [
            ("A/Executor", 150, "label 150"),
            ("A/Executor", 149, "label 149"),
        ]

    @patch(_JENKINS)
    def test_empty_range_returns_empty_list(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """A range past the job's last build returns []."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.return_value = {"fullName": "A/Executor", "allBuilds": []}

        client = JenkinsClient(BASE_URL, "user", "token")

        assert client.get_job_builds("A/Executor", 100, 1000) == []

    @patch(_JENKINS)
    def test_timeout_raises_jenkins_timeout_error(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """A request timeout is reported as JenkinsTimeoutError with context."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.side_effect = TimeoutException(
            "Error in request: timed out"
        )

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsTimeoutError) as exc_info:
            client.get_job_builds("A/Executor", 100, 1000)

        assert str(exc_info.value).startswith(
            "Failed to list builds 100-1000 of 'A/Executor'"
        )
