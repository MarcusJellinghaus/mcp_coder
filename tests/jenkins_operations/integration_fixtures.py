"""Shared Jenkins integration-test fixtures.

Imported by the conftests that need them, not by the root conftest, so Jenkins
setup stays out of unrelated test directories.
"""

from collections.abc import Generator

import pytest

from mcp_coder.jenkins_operations.client import JenkinsClient
from tests.external_config_checks import jenkins_settings


@pytest.fixture
def jenkins_test_setup() -> Generator[dict[str, str], None, None]:
    """Provide Jenkins test configuration.

    Configuration sources (in priority order):
    1. Environment variables
    2. Config file
    3. Skip test if neither configured

    Yields:
        Dict with server_url, username, api_token, test_job

    Raises:
        pytest.skip: If required configuration missing
    """
    settings = jenkins_settings()
    setup = {key: value for key, value in settings.items() if value}
    if len(setup) < len(settings):
        pytest.skip(
            "Jenkins not configured. Set JENKINS_URL, JENKINS_USER, JENKINS_TOKEN, JENKINS_TEST_JOB "
            "environment variables or configure in ~/.mcp_coder/config.toml [jenkins] section (including test_job)."
        )
    yield setup


@pytest.fixture
def jenkins_client(jenkins_test_setup: dict[str, str]) -> JenkinsClient:
    """Create JenkinsClient instance for testing.

    Args:
        jenkins_test_setup: Jenkins configuration from fixture

    Returns:
        Configured JenkinsClient instance
    """
    return JenkinsClient(
        server_url=jenkins_test_setup["server_url"],
        username=jenkins_test_setup["username"],
        api_token=jenkins_test_setup["api_token"],
    )
