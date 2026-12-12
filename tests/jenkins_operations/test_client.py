"""Tests for Jenkins client module.

Covers construction (including create_jenkins_client), the base_url/_http
probe seam and the happy paths. The diagnosed error messages live in
``test_client_errors.py``; the shared doubles and fixture constants live in
``conftest.py``.
"""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from jenkins import JenkinsException
from requests import Session
from requests.auth import HTTPBasicAuth

from mcp_coder.jenkins_operations.client import (
    JenkinsClient,
    create_jenkins_client,
)
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.credentials import JenkinsCredentialsError
from mcp_coder.jenkins_operations.models import JobStatus

from .conftest import (
    BASE_URL,
    FIXTURE_ERROR,
    FIXTURE_HTML,
    FORBIDDEN_HEAD,
    _config,
    _mock_jenkins,
    _response,
)

_CLIENT = "mcp_coder.jenkins_operations.client"
_CREDENTIALS = "mcp_coder.jenkins_operations.credentials"


class TestCreateJenkinsClient:
    """Tests for create_jenkins_client function."""

    def test_returns_client_built_from_credentials(self) -> None:
        """The client class is called with the stripped credentials."""
        with (
            patch(
                f"{_CREDENTIALS}.get_jenkins_config",
                return_value=_config(username=" u "),
            ),
            patch(f"{_CLIENT}.JenkinsClient") as client_cls,
        ):
            client = create_jenkins_client()
        assert client is client_cls.return_value
        client_cls.assert_called_once_with("https://j", "u", "t")

    def test_missing_settings_name_env_variables(self) -> None:
        """Missing settings raise ValueError naming the environment variables."""
        config = _config(server_url=None, api_token="  ")
        with (
            patch(f"{_CREDENTIALS}.get_jenkins_config", return_value=config),
            patch(f"{_CLIENT}.JenkinsClient") as client_cls,
        ):
            with pytest.raises(ValueError) as info:
                create_jenkins_client()
        assert not isinstance(info.value, JenkinsCredentialsError)
        assert str(info.value) == (
            "Jenkins not configured: missing JENKINS_URL, JENKINS_TOKEN. "
            "Set the environment variables or ~/.mcp_coder/config.toml [jenkins]."
        )
        client_cls.assert_not_called()

    def test_client_value_error_propagates(self) -> None:
        """A ValueError from JenkinsClient itself reaches the caller unchanged."""
        with (
            patch(f"{_CREDENTIALS}.get_jenkins_config", return_value=_config()),
            patch(
                f"{_CLIENT}.JenkinsClient",
                side_effect=ValueError("Invalid Jenkins URL: https://j"),
            ),
        ):
            with pytest.raises(ValueError, match="Invalid Jenkins URL"):
                create_jenkins_client()


class TestJenkinsClientInit:
    """Tests for JenkinsClient initialization."""

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_init_success(self, mock_jenkins_class: MagicMock) -> None:
        """Test successful initialization."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client

        # Execute
        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Verify
        mock_jenkins_class.assert_called_once_with(
            "http://jenkins:8080", username="user", password="token", timeout=30
        )
        assert client._client == mock_client

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_init_missing_server_url(self, mock_jenkins_class: MagicMock) -> None:
        """Test initialization fails with missing server_url."""
        # Execute & Verify
        with pytest.raises(ValueError, match="server_url is required"):
            JenkinsClient(None, "user", "token")  # type: ignore

        with pytest.raises(ValueError, match="server_url is required"):
            JenkinsClient("", "user", "token")

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_init_missing_username(self, mock_jenkins_class: MagicMock) -> None:
        """Test initialization fails with missing username."""
        # Execute & Verify
        with pytest.raises(ValueError, match="username is required"):
            JenkinsClient("http://jenkins:8080", None, "token")  # type: ignore

        with pytest.raises(ValueError, match="username is required"):
            JenkinsClient("http://jenkins:8080", "", "token")

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_init_missing_api_token(self, mock_jenkins_class: MagicMock) -> None:
        """Test initialization fails with missing api_token."""
        # Execute & Verify
        with pytest.raises(ValueError, match="api_token is required"):
            JenkinsClient("http://jenkins:8080", "user", None)  # type: ignore

        with pytest.raises(ValueError, match="api_token is required"):
            JenkinsClient("http://jenkins:8080", "user", "")

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_init_empty_string_values(self, mock_jenkins_class: MagicMock) -> None:
        """Test initialization fails with empty strings."""
        # Execute & Verify - empty server_url
        with pytest.raises(ValueError, match="server_url is required"):
            JenkinsClient("   ", "user", "token")

        # Empty username
        with pytest.raises(ValueError, match="username is required"):
            JenkinsClient("http://jenkins:8080", "   ", "token")

        # Empty api_token
        with pytest.raises(ValueError, match="api_token is required"):
            JenkinsClient("http://jenkins:8080", "user", "   ")


class TestJenkinsClientHttpAccess:
    """Tests for the base_url / probe_session seam onto python-jenkins internals.

    These tests deliberately do NOT patch client.Jenkins - they exist to pin
    real python-jenkins behaviour (session ownership, lazy auth resolution),
    which a Mock would make untestable. Constructing a Jenkins object performs
    no network I/O.
    """

    @pytest.mark.parametrize(
        "server_url", ["http://jenkins:8080", "http://jenkins:8080/"]
    )
    def test_base_url_strips_trailing_slash(self, server_url: str) -> None:
        """base_url has no trailing slash regardless of the configured URL."""
        client = JenkinsClient(server_url, "user", "token")

        assert client.base_url == "http://jenkins:8080"

    def test_http_session_is_the_library_session(self) -> None:
        """probe_session returns python-jenkins' own session, not a fresh one."""
        client = JenkinsClient("http://jenkins:8080", "user", "token")

        assert client.probe_session is client._client._session

    def test_http_session_is_authenticated_on_first_access(self) -> None:
        """probe_session resolves basic auth before any request has been issued.

        Regression guard: this fails if a future python-jenkins reorders
        _auths or changes when session auth is populated - a diagnostic probe
        would then go out anonymous and misreport a false 401/403.
        """
        client = JenkinsClient("http://jenkins:8080", "user", "token")

        assert isinstance(client.probe_session.auth, HTTPBasicAuth)

    def test_auth_resolution_makes_no_network_call(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Neither construction nor reading probe_session touches the network."""

        def _fail(*args: Any, **kwargs: Any) -> None:
            raise AssertionError("probe_session must not issue a request")

        monkeypatch.setattr(Session, "request", _fail)

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        assert client.probe_session.auth is not None

    def test_http_tolerates_missing_auths(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An unexpected _auths shape degrades to an unauthenticated session."""
        client = JenkinsClient("http://jenkins:8080", "user", "token")
        # Simulate python-jenkins renaming/reshaping its internals
        monkeypatch.setattr(client._client, "_auths", object())
        client._client._session.auth = None

        assert client.probe_session is client._client._session
        assert client.probe_session.auth is None


class TestJenkinsClientStartJob:
    """Tests for JenkinsClient.start_job method."""

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_start_job_success(self, mock_jenkins_class: MagicMock) -> None:
        """Test successful job start returns queue ID."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.build_job.return_value = 12345

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute
        queue_id = client.start_job("test-job")

        # Verify
        assert queue_id == 12345
        mock_client.build_job.assert_called_once_with(
            "test-job", parameters={}, token=None
        )

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_start_job_with_params(self, mock_jenkins_class: MagicMock) -> None:
        """Test starting job with parameters."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.build_job.return_value = 12346

        client = JenkinsClient("http://jenkins:8080", "user", "token")
        params = {"BRANCH": "main", "ENV": "prod"}

        # Execute
        queue_id = client.start_job("test-job", params)

        # Verify
        assert queue_id == 12346
        mock_client.build_job.assert_called_once_with(
            "test-job", parameters=params, token=None
        )

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_start_job_folder_path(self, mock_jenkins_class: MagicMock) -> None:
        """Test starting job with folder path."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.build_job.return_value = 12347

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute
        queue_id = client.start_job("folder/subfolder/job-name")

        # Verify
        assert queue_id == 12347
        mock_client.build_job.assert_called_once_with(
            "folder/subfolder/job-name", parameters={}, token=None
        )

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_start_job_invalid_params_type(self, mock_jenkins_class: MagicMock) -> None:
        """Test starting job with invalid params type raises ValueError."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute & Verify
        with pytest.raises(ValueError, match="params must be a dict"):
            client.start_job("test-job", "not-a-dict")  # pyright: ignore

        with pytest.raises(ValueError, match="params must be a dict"):
            client.start_job("test-job", ["list", "not", "dict"])  # pyright: ignore

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_start_job_jenkins_error(self, mock_jenkins_class: MagicMock) -> None:
        """Test JenkinsException is wrapped as JenkinsError, without the HTML.

        The payload is the real shape python-jenkins produces - its one-line
        message plus the raw HTML body. A one-line payload here is what let the
        HTML bug look correct, so the message is checked for markup too: a
        context-prefix match alone passes even when the whole page is appended.
        """
        # Setup
        mock_client = _mock_jenkins(
            mock_jenkins_class,
            {
                f"{BASE_URL}/api/json": _response(200, "{}"),
                f"{BASE_URL}/crumbIssuer/api/json": _response(403, FIXTURE_HTML),
            },
        )
        mock_client.build_job.side_effect = JenkinsException(
            FORBIDDEN_HEAD + "\n" + FIXTURE_HTML
        )

        client = JenkinsClient(BASE_URL, "user", "token")

        # Execute & Verify
        with pytest.raises(
            JenkinsError, match="Failed to start job 'test-job'"
        ) as excinfo:
            client.start_job("test-job")

        message = str(excinfo.value)
        assert FIXTURE_ERROR in message
        assert "<" not in message

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_start_job_generic_error(self, mock_jenkins_class: MagicMock) -> None:
        """Test generic exceptions are wrapped as JenkinsError."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.build_job.side_effect = Exception("Network error")

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute & Verify
        with pytest.raises(JenkinsError, match="Failed to start job 'test-job'"):
            client.start_job("test-job")


class TestJenkinsClientGetJobStatus:
    """Tests for JenkinsClient.get_job_status method."""

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_get_job_status_queued(self, mock_jenkins_class: MagicMock) -> None:
        """Test job status when queued."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client

        # Queue item with no executable (still queued)
        mock_client.get_queue_item.return_value = {
            "executable": None,
            "why": "Waiting for executor",
        }

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute
        status = client.get_job_status(12345)

        # Verify
        assert isinstance(status, JobStatus)
        assert status.status == "queued"
        assert status.build_number is None
        assert status.duration_ms is None
        assert status.url is None

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_get_job_status_running(self, mock_jenkins_class: MagicMock) -> None:
        """Test job status when running."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client

        # Queue item with executable (job started)
        mock_client.get_queue_item.return_value = {
            "executable": {"number": 42, "url": "http://jenkins:8080/job/test/42/"}
        }

        # Build info for running job (no result yet, duration is None)
        mock_client.get_build_info.return_value = {
            "result": None,  # Still running
            "duration": 0,  # Not completed
            "url": "http://jenkins:8080/job/test/42/",
        }

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute
        status = client.get_job_status(12345)

        # Verify
        assert isinstance(status, JobStatus)
        assert status.status == "running"
        assert status.build_number == 42
        assert status.duration_ms is None
        assert status.url == "http://jenkins:8080/job/test/42/"

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_get_job_status_build_url_on_other_host(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """The job path comes from the URL's /job/ segments, not base_url.

        Jenkins builds executable URLs from its own root URL, which can differ
        from the configured server URL (e.g. localhost vs. an IP address).
        """
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.get_queue_item.return_value = {
            "executable": {
                "number": 3131,
                "url": "http://localhost:8080/job/Tests/job/simple%20test/3131/",
            }
        }
        mock_client.get_build_info.return_value = {"result": "SUCCESS", "duration": 5}

        client = JenkinsClient("http://192.168.178.23:8080", "user", "token")
        status = client.get_job_status(12345)

        mock_client.get_build_info.assert_called_once_with("Tests/simple test", 3131)
        assert status.status == "SUCCESS"

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_get_job_status_success(self, mock_jenkins_class: MagicMock) -> None:
        """Test job status when completed successfully."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client

        # Queue item with executable
        mock_client.get_queue_item.return_value = {
            "executable": {"number": 42, "url": "http://jenkins:8080/job/test/42/"}
        }

        # Build info for successful job
        mock_client.get_build_info.return_value = {
            "result": "SUCCESS",
            "duration": 12340,
            "url": "http://jenkins:8080/job/test/42/",
        }

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute
        status = client.get_job_status(12345)

        # Verify
        assert isinstance(status, JobStatus)
        assert status.status == "SUCCESS"
        assert status.build_number == 42
        assert status.duration_ms == 12340
        assert status.url == "http://jenkins:8080/job/test/42/"

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_get_job_status_failure(self, mock_jenkins_class: MagicMock) -> None:
        """Test job status when failed."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client

        # Queue item with executable
        mock_client.get_queue_item.return_value = {
            "executable": {"number": 42, "url": "http://jenkins:8080/job/test/42/"}
        }

        # Build info for failed job
        mock_client.get_build_info.return_value = {
            "result": "FAILURE",
            "duration": 5678,
            "url": "http://jenkins:8080/job/test/42/",
        }

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute
        status = client.get_job_status(12345)

        # Verify
        assert isinstance(status, JobStatus)
        assert status.status == "FAILURE"
        assert status.build_number == 42
        assert status.duration_ms == 5678
        assert status.url == "http://jenkins:8080/job/test/42/"

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_get_job_status_aborted(self, mock_jenkins_class: MagicMock) -> None:
        """Test job status when aborted."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client

        # Queue item with executable
        mock_client.get_queue_item.return_value = {
            "executable": {"number": 42, "url": "http://jenkins:8080/job/test/42/"}
        }

        # Build info for aborted job
        mock_client.get_build_info.return_value = {
            "result": "ABORTED",
            "duration": 3000,
            "url": "http://jenkins:8080/job/test/42/",
        }

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute
        status = client.get_job_status(12345)

        # Verify
        assert isinstance(status, JobStatus)
        assert status.status == "ABORTED"
        assert status.build_number == 42
        assert status.duration_ms == 3000
        assert status.url == "http://jenkins:8080/job/test/42/"

    @patch("mcp_coder.jenkins_operations.client.Jenkins")
    def test_get_job_status_error(self, mock_jenkins_class: MagicMock) -> None:
        """Test errors are wrapped as JenkinsError."""
        # Setup
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.get_queue_item.side_effect = JenkinsException("Queue item expired")

        client = JenkinsClient("http://jenkins:8080", "user", "token")

        # Execute & Verify
        with pytest.raises(
            JenkinsError, match="Failed to get status for queue_id 12345"
        ):
            client.get_job_status(12345)
