"""Tests for JenkinsClient.get_build, get_build_artifacts and download_artifact.

python-jenkins is mocked; the pure parsing is covered by ``test_builds.py`` and
the 404 diagnosis by ``test_diagnostics_404.py``.
"""

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import requests
from jenkins import JenkinsException, NotFoundException, TimeoutException
from requests import Request

from mcp_coder.jenkins_operations.builds import BUILD_QUERY
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError

from .conftest import (
    BASE_URL,
    FIXTURE_HTML,
    FORBIDDEN_HEAD,
    _mock_jenkins,
    _response,
)

_JENKINS = "mcp_coder.jenkins_operations.client.Jenkins"
_JOB = "A/mb/feature%2Fx"
_ITEM = "job/A/job/mb/job/feature%2Fx/7"
_ARTIFACTS_QUERY = "?tree=artifacts[relativePath]"


def _raw_build() -> dict[str, Any]:
    """Build a raw Jenkins build dict as BUILD_QUERY returns it."""
    return {
        "number": 7,
        "building": False,
        "result": "FAILURE",
        "timestamp": 1_700_000_000_000,
        "duration": 1234,
        "url": f"{BASE_URL}/job/A/job/mb/job/feature%252Fx/7/",
        "displayName": "#7",
    }


class TestGetBuild:
    """Tests for JenkinsClient.get_build."""

    @patch(_JENKINS)
    def test_returns_build_info(self, mock_jenkins_class: MagicMock) -> None:
        """The item is passed unencoded and the response parsed into BuildInfo."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.return_value = _raw_build()

        client = JenkinsClient(BASE_URL, "user", "token")
        build = client.get_build(_JOB, 7)

        mock_client.get_info.assert_called_once_with(item=_ITEM, query=BUILD_QUERY)
        assert build.number == 7
        assert build.status == "failure"
        assert build.job_path == _JOB
        assert build.label is None

    @patch(_JENKINS)
    def test_404_runs_build_diagnosis(self, mock_jenkins_class: MagicMock) -> None:
        """A readable job with a missing build blames the build record."""
        mock_client = _mock_jenkins(
            mock_jenkins_class,
            {f"{BASE_URL}/job/A/job/B/api/json": _response(200, "{}")},
        )
        mock_client.get_info.side_effect = NotFoundException(
            "Requested item could not be found"
        )

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as excinfo:
            client.get_build("A/B", 7)

        message = str(excinfo.value)
        assert "Failed to get build 'A/B' #7" in message
        assert "build #7" in message
        assert excinfo.value.__cause__ is None


class TestGetBuildArtifacts:
    """Tests for JenkinsClient.get_build_artifacts."""

    @patch(_JENKINS)
    def test_returns_relative_paths(self, mock_jenkins_class: MagicMock) -> None:
        """Relative paths come back in Jenkins order."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.return_value = {
            "artifacts": [
                {"relativePath": "repo/logs/b.log"},
                {"relativePath": "repo/logs/a.log"},
            ]
        }

        client = JenkinsClient(BASE_URL, "user", "token")
        paths = client.get_build_artifacts(_JOB, 7)

        mock_client.get_info.assert_called_once_with(item=_ITEM, query=_ARTIFACTS_QUERY)
        assert paths == ["repo/logs/b.log", "repo/logs/a.log"]

    @patch(_JENKINS)
    def test_no_artifacts_key_returns_empty(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """A response without ``artifacts`` means no artifacts."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.get_info.return_value = {}

        client = JenkinsClient(BASE_URL, "user", "token")

        assert client.get_build_artifacts(_JOB, 7) == []


class TestDownloadArtifact:
    """Tests for JenkinsClient.download_artifact."""

    @patch(_JENKINS)
    def test_requests_artifact_url(self, mock_jenkins_class: MagicMock) -> None:
        """Job segments are encoded again and the artifact path is quoted."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        mock_client.jenkins_request.return_value.content = b"payload\n"

        client = JenkinsClient(BASE_URL, "user", "token")
        data = client.download_artifact(_JOB, 7, "repo/logs/a b.log")

        assert data == b"payload\n"
        assert isinstance(data, bytes)
        mock_client.jenkins_request.assert_called_once()
        request = mock_client.jenkins_request.call_args.args[0]
        assert isinstance(request, Request)
        assert request.method == "GET"
        assert request.url == (
            f"{BASE_URL}/job/A/job/mb/job/feature%252Fx/7/artifact/repo/logs/a%20b.log"
        )

    @patch(_JENKINS)
    def test_404_runs_artifact_diagnosis(self, mock_jenkins_class: MagicMock) -> None:
        """A readable build with a missing artifact blames the artifact."""
        mock_client = _mock_jenkins(
            mock_jenkins_class,
            {f"{BASE_URL}/job/A/job/B/7/api/json": _response(200, "{}")},
        )
        mock_client.jenkins_request.side_effect = NotFoundException(
            "Requested item could not be found"
        )

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as excinfo:
            client.download_artifact("A/B", 7, "repo/logs/a.log")

        message = str(excinfo.value)
        assert "Failed to download artifact 'repo/logs/a.log' of 'A/B' #7" in message
        assert "artifact retention" in message
        assert excinfo.value.__cause__ is None

    @patch(_JENKINS)
    def test_403_runs_403_diagnosis(self, mock_jenkins_class: MagicMock) -> None:
        """A 403 is diagnosed and the HTML page stays out of the message."""
        mock_client = _mock_jenkins(
            mock_jenkins_class,
            {f"{BASE_URL}/api/json": _response(403, FIXTURE_HTML)},
        )
        mock_client.jenkins_request.side_effect = JenkinsException(
            FORBIDDEN_HEAD + "\n" + FIXTURE_HTML
        )

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as excinfo:
            client.download_artifact("A/B", 7, "repo/logs/a.log")

        message = str(excinfo.value)
        assert "403 Forbidden on /api/json" in message
        assert "<html" not in message
        assert excinfo.value.__cause__ is None


_METHODS: list[tuple[str, str, Callable[[JenkinsClient], object], str]] = [
    (
        "get_build",
        "get_info",
        lambda c: c.get_build("A/B", 7),
        "Failed to get build 'A/B' #7",
    ),
    (
        "get_build_artifacts",
        "get_info",
        lambda c: c.get_build_artifacts("A/B", 7),
        "Failed to list artifacts of 'A/B' #7",
    ),
    (
        "download_artifact",
        "jenkins_request",
        lambda c: c.download_artifact("A/B", 7, "x.log"),
        "Failed to download artifact 'x.log' of 'A/B' #7",
    ),
]


@pytest.mark.parametrize(
    ("mocked", "call", "context"),
    [pytest.param(m, c, ctx, id=name) for name, m, c, ctx in _METHODS],
)
@pytest.mark.parametrize("error_kind", ["timeout", "connection"])
@patch(_JENKINS)
def test_transport_errors_become_jenkins_error(
    mock_jenkins_class: MagicMock,
    error_kind: str,
    mocked: str,
    call: Callable[[JenkinsClient], object],
    context: str,
) -> None:
    """Timeouts drop the chain; other transport errors keep their cause."""
    mock_client = _mock_jenkins(mock_jenkins_class)
    error: Exception = (
        TimeoutException("Error in request: timed out")
        if error_kind == "timeout"
        else requests.ConnectionError("refused")
    )
    getattr(mock_client, mocked).side_effect = error

    client = JenkinsClient(BASE_URL, "user", "token")
    with pytest.raises(JenkinsError) as excinfo:
        call(client)

    assert str(excinfo.value).startswith(context)
    if error_kind == "timeout":
        assert excinfo.value.__cause__ is None
    else:
        assert excinfo.value.__cause__ is error
