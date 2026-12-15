"""Tests for JenkinsClient.get_console_progress.

python-jenkins is mocked; the 404 diagnosis itself is covered by
``test_diagnostics_404.py``.
"""

from unittest.mock import MagicMock, patch

import pytest
import requests
from jenkins import JenkinsException, NotFoundException
from requests import Request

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


def _set_response(
    mock_client: MagicMock, content: bytes, headers: dict[str, str]
) -> None:
    """Make jenkins_request return ``content`` with ``headers``."""
    mock_client.jenkins_request.return_value.content = content
    mock_client.jenkins_request.return_value.headers = headers


class TestGetConsoleProgress:
    """Tests for JenkinsClient.get_console_progress."""

    @patch(_JENKINS)
    def test_requests_progressive_text_url(self, mock_jenkins_class: MagicMock) -> None:
        """Job segments are encoded again and ``start`` is the query."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        _set_response(mock_client, b"", {"X-Text-Size": "123"})

        client = JenkinsClient(BASE_URL, "user", "token")
        client.get_console_progress(_JOB, 7, 123)

        mock_client.jenkins_request.assert_called_once()
        request = mock_client.jenkins_request.call_args.args[0]
        assert isinstance(request, Request)
        assert request.method == "GET"
        assert request.url == (
            f"{BASE_URL}/job/A/job/mb/job/feature%252Fx/7"
            "/logText/progressiveText?start=123"
        )

    @patch(_JENKINS)
    def test_parses_headers(self, mock_jenkins_class: MagicMock) -> None:
        """``X-Text-Size`` is the size and ``X-More-Data: true`` sets ``more``."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        _set_response(
            mock_client,
            b"line 1\nline 2\n",
            {"X-Text-Size": "456", "X-More-Data": "true"},
        )

        client = JenkinsClient(BASE_URL, "user", "token")
        result = client.get_console_progress(_JOB, 7, 0)

        assert result == ("line 1\nline 2\n", 456, True)

    @patch(_JENKINS)
    def test_without_more_data_header_more_is_false(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """A finished build sends no ``X-More-Data`` header."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        _set_response(mock_client, b"done\n", {"X-Text-Size": "5"})

        client = JenkinsClient(BASE_URL, "user", "token")
        _text, size, more = client.get_console_progress(_JOB, 7, 0)

        assert size == 5
        assert more is False

    @patch(_JENKINS)
    def test_without_size_header_size_is_start_plus_content(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """Without ``X-Text-Size`` the size is ``start`` plus the content bytes."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        _set_response(mock_client, b"abcd", {})

        client = JenkinsClient(BASE_URL, "user", "token")
        text, size, more = client.get_console_progress(_JOB, 7, 10)

        assert text == "abcd"
        assert size == 14
        assert more is False

    @patch(_JENKINS)
    def test_invalid_utf8_decodes_with_replacement(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """Invalid UTF-8 bytes become replacement characters, not an error."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        _set_response(mock_client, b"ok \xff\xfe end", {"X-Text-Size": "10"})

        client = JenkinsClient(BASE_URL, "user", "token")
        text, _size, _more = client.get_console_progress(_JOB, 7, 0)

        assert text == "ok �� end"

    @patch(_JENKINS)
    def test_malformed_size_raises_jenkins_error(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """A non-numeric ``X-Text-Size`` is a JenkinsError with the context."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        _set_response(mock_client, b"x", {"X-Text-Size": "lots"})

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as excinfo:
            client.get_console_progress("A/B", 7, 0)

        assert str(excinfo.value).startswith(
            "Failed to read console progress of 'A/B' #7"
        )

    @patch(_JENKINS)
    def test_404_raises_diagnosed_jenkins_error(
        self, mock_jenkins_class: MagicMock
    ) -> None:
        """A 404 is wrapped with the context and the chain is dropped."""
        mock_client = _mock_jenkins(
            mock_jenkins_class,
            {f"{BASE_URL}/job/A/job/B/api/json": _response(200, "{}")},
        )
        mock_client.jenkins_request.side_effect = NotFoundException(
            "Requested item could not be found"
        )

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as excinfo:
            client.get_console_progress("A/B", 7, 0)

        message = str(excinfo.value)
        assert "Failed to read console progress of 'A/B' #7" in message
        assert "build #7" in message
        assert excinfo.value.__cause__ is None

    @patch(_JENKINS)
    def test_jenkins_exception_raises_jenkins_error(
        self, mock_jenkins_class: MagicMock
    ) -> None:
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
            client.get_console_progress("A/B", 7, 0)

        message = str(excinfo.value)
        assert "Failed to read console progress of 'A/B' #7" in message
        assert "<html" not in message
        assert excinfo.value.__cause__ is None

    @patch(_JENKINS)
    def test_transport_error_keeps_cause(self, mock_jenkins_class: MagicMock) -> None:
        """A non-Jenkins failure is wrapped and keeps its cause."""
        mock_client = _mock_jenkins(mock_jenkins_class)
        error = requests.ConnectionError("refused")
        mock_client.jenkins_request.side_effect = error

        client = JenkinsClient(BASE_URL, "user", "token")
        with pytest.raises(JenkinsError) as excinfo:
            client.get_console_progress("A/B", 7, 0)

        assert str(excinfo.value).startswith(
            "Failed to read console progress of 'A/B' #7"
        )
        assert excinfo.value.__cause__ is error
