"""Tests for get_jenkins_config, get_jenkins_credentials and JenkinsCredentialsError."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.jenkins_operations.credentials import (
    JenkinsCredentialsError,
    get_jenkins_config,
    get_jenkins_credentials,
)

from .conftest import _config

_CREDENTIALS = "mcp_coder.jenkins_operations.credentials"


class TestGetJenkinsConfig:
    """Tests for get_jenkins_config helper."""

    def test_config_from_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test configuration from environment variables."""
        # Setup - set all env vars
        monkeypatch.setenv("JENKINS_URL", "http://jenkins-env:8080")
        monkeypatch.setenv("JENKINS_USER", "env-user")
        monkeypatch.setenv("JENKINS_TOKEN", "env-token")

        # Execute
        config = get_jenkins_config()

        # Verify
        assert config["server_url"] == "http://jenkins-env:8080"
        assert config["username"] == "env-user"
        assert config["api_token"] == "env-token"

    @patch("mcp_coder.jenkins_operations.credentials.get_config_values")
    def test_config_from_config_file(
        self, mock_get_config: MagicMock, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test configuration from config file."""
        # Setup - no env vars, use config file
        monkeypatch.delenv("JENKINS_URL", raising=False)
        monkeypatch.delenv("JENKINS_USER", raising=False)
        monkeypatch.delenv("JENKINS_TOKEN", raising=False)

        # Mock config file values - the new batch API returns a dict
        mock_get_config.return_value = {
            ("jenkins", "server_url"): "http://jenkins-config:8080",
            ("jenkins", "username"): "config-user",
            ("jenkins", "api_token"): "config-token",
        }

        # Execute
        config = get_jenkins_config()

        # Verify
        assert config["server_url"] == "http://jenkins-config:8080"
        assert config["username"] == "config-user"
        assert config["api_token"] == "config-token"

    @patch("mcp_coder.utils.user_config.get_config_file_path")
    def test_config_env_priority(
        self,
        mock_config_path: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """Test environment variables take priority over config file.

        Note: get_config_value now handles environment variables internally,
        so we must let the real function run. We mock the config file instead.
        """
        # Setup - set env vars for URL and user, but not token
        monkeypatch.setenv("JENKINS_URL", "http://jenkins-env:8080")
        monkeypatch.setenv("JENKINS_USER", "env-user")
        monkeypatch.delenv("JENKINS_TOKEN", raising=False)  # Only token from config

        # Create a mock config file with all values
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[jenkins]\n"
            'server_url = "http://jenkins-config:8080"\n'
            'username = "config-user"\n'
            'api_token = "config-token"\n'
        )
        mock_config_path.return_value = config_file

        # Execute
        config = get_jenkins_config()

        # Verify - env vars win for URL and user, config for token
        assert config["server_url"] == "http://jenkins-env:8080"
        assert config["username"] == "env-user"
        assert config["api_token"] == "config-token"

    @patch("mcp_coder.jenkins_operations.credentials.get_config_values")
    def test_config_missing_returns_none(
        self, mock_get_config: MagicMock, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test missing config returns None values."""
        # Setup - no env vars, no config file
        monkeypatch.delenv("JENKINS_URL", raising=False)
        monkeypatch.delenv("JENKINS_USER", raising=False)
        monkeypatch.delenv("JENKINS_TOKEN", raising=False)

        # The new batch API returns a dict with None values for missing config
        mock_get_config.return_value = {
            ("jenkins", "server_url"): None,
            ("jenkins", "username"): None,
            ("jenkins", "api_token"): None,
        }

        # Execute
        config = get_jenkins_config()

        # Verify
        assert config["server_url"] is None
        assert config["username"] is None
        assert config["api_token"] is None


class TestGetJenkinsCredentials:
    """Tests for get_jenkins_credentials function."""

    def test_get_jenkins_credentials_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test loading credentials from environment variables."""
        # Setup
        monkeypatch.setenv("JENKINS_URL", "https://jenkins.example.com")
        monkeypatch.setenv("JENKINS_USER", "testuser")
        monkeypatch.setenv("JENKINS_TOKEN", "testtoken123")

        # Execute
        server_url, username, api_token = get_jenkins_credentials()

        # Verify
        assert server_url == "https://jenkins.example.com"
        assert username == "testuser"
        assert api_token == "testtoken123"

    @patch(f"{_CREDENTIALS}.get_config_values")
    def test_get_jenkins_credentials_from_config(
        self, mock_get_config: MagicMock, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test loading credentials from config file."""
        # Setup - clear any env vars
        monkeypatch.delenv("JENKINS_URL", raising=False)
        monkeypatch.delenv("JENKINS_USER", raising=False)
        monkeypatch.delenv("JENKINS_TOKEN", raising=False)

        # Setup - return batch config values dict
        mock_get_config.return_value = {
            ("jenkins", "server_url"): "https://jenkins.config.com",
            ("jenkins", "username"): "configuser",
            ("jenkins", "api_token"): "configtoken456",
        }

        # Execute
        server_url, username, api_token = get_jenkins_credentials()

        # Verify
        assert server_url == "https://jenkins.config.com"
        assert username == "configuser"
        assert api_token == "configtoken456"

    def test_values_are_stripped(self) -> None:
        """Surrounding whitespace is removed from every value."""
        config = _config(server_url=" https://j ", username="u\n", api_token="\tt")
        with patch(f"{_CREDENTIALS}.get_jenkins_config", return_value=config):
            assert get_jenkins_credentials() == ("https://j", "u", "t")

    @pytest.mark.parametrize("value", [None, "", "   ", "\t\n"])
    def test_absent_empty_and_whitespace_are_missing(self, value: str | None) -> None:
        """None, empty and whitespace-only values all count as missing."""
        with patch(
            f"{_CREDENTIALS}.get_jenkins_config", return_value=_config(api_token=value)
        ):
            with pytest.raises(JenkinsCredentialsError) as info:
                get_jenkins_credentials()
        assert info.value.missing == ["api_token"]

    def test_error_lists_missing_keys_in_order(self) -> None:
        """``missing`` and the message name the keys in setting order."""
        config = _config(server_url="", username=None, api_token=" ")
        with patch(f"{_CREDENTIALS}.get_jenkins_config", return_value=config):
            with pytest.raises(JenkinsCredentialsError) as info:
                get_jenkins_credentials()
        err = info.value
        assert err.missing == ["server_url", "username", "api_token"]
        assert isinstance(err, ValueError)
        assert str(err) == (
            "Jenkins configuration incomplete. Missing: server_url, username, "
            "api_token\nSet via environment variables (JENKINS_URL, JENKINS_USER, "
            "JENKINS_TOKEN) or config file [jenkins] section"
        )

    def test_message_starts_with_coordinator_text(self) -> None:
        """The message keeps the coordinator's documented wording."""
        with patch(
            f"{_CREDENTIALS}.get_jenkins_config", return_value=_config(server_url="  ")
        ):
            with pytest.raises(ValueError) as info:
                get_jenkins_credentials()
        assert str(info.value).startswith(
            "Jenkins configuration incomplete. Missing: server_url"
        )
