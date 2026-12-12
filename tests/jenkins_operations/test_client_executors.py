"""Tests for JenkinsClient.get_executor_summary.

python-jenkins is mocked; the JSON parsing is covered by ``test_builds.py``.
"""

import logging
from unittest.mock import MagicMock, call, patch

import pytest
from jenkins import JenkinsException

from mcp_coder.jenkins_operations.builds import EXECUTORS_QUERY, QUEUE_QUERY
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import ExecutorSummary

from .conftest import BASE_URL, _mock_jenkins

_JENKINS = "mcp_coder.jenkins_operations.client.Jenkins"


class TestGetExecutorSummary:
    """Tests for JenkinsClient.get_executor_summary."""

    @patch(_JENKINS)
    def test_reads_computer_and_queue(self, mock_jenkins_class: MagicMock) -> None:
        """One request each for executors and queue, combined into one summary."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.side_effect = [
            {"busyExecutors": 2, "totalExecutors": 4},
            {
                "items": [
                    {
                        "id": 1,
                        "actions": [
                            {
                                "parameters": [
                                    {"name": "LABEL", "value": "r - #5 - implement"}
                                ]
                            }
                        ],
                    },
                    {"id": 2, "actions": [{}]},
                ]
            },
        ]

        client = JenkinsClient(BASE_URL, "user", "token")
        summary = client.get_executor_summary()

        assert mock_client.get_info.call_args_list == [
            call(item="computer", query=EXECUTORS_QUERY),
            call(item="queue", query=QUEUE_QUERY),
        ]
        assert summary == ExecutorSummary(
            busy=2, total=4, queued=1, queued_labels=("r - #5 - implement",)
        )

    @patch(_JENKINS)
    def test_jenkins_failure_raises_without_error_log(
        self, mock_jenkins_class: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A python-jenkins failure becomes JenkinsError; nothing logs ERROR."""
        caplog.set_level(logging.DEBUG)
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.side_effect = JenkinsException("boom")

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as exc_info:
            client.get_executor_summary()

        assert str(exc_info.value).startswith("Failed to read Jenkins executors")
        assert not any(r.levelno >= logging.ERROR for r in caplog.records)
