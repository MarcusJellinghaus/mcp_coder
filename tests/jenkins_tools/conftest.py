"""Test configuration for jenkins_tools tests."""

from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import client as client_module
from mcp_coder.jenkins_operations import credentials as credentials_module
from tests.jenkins_operations.integration_fixtures import (
    jenkins_client as jenkins_client,
)
from tests.jenkins_operations.integration_fixtures import (
    jenkins_test_setup as jenkins_test_setup,
)

_FULL_CONFIG: dict[str, str | None] = {
    "server_url": "https://jenkins.example.com",
    "username": "user",
    "api_token": "token",
}


@pytest.fixture(name="client")
def fixture_client(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Patch config and JenkinsClient; return the client instance mock."""
    monkeypatch.setattr(credentials_module, "get_jenkins_config", lambda: _FULL_CONFIG)
    monkeypatch.setattr("mcp_coder.utils.repo_config.load_config", dict)
    client_cls = MagicMock()
    instance: MagicMock = client_cls.return_value
    instance.get_recent_builds.return_value = []
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    return instance
