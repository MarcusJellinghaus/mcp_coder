"""Tests for get_jenkins_credentials, JenkinsCredentialsError and create_jenkins_client."""

from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.jenkins_operations.client import (
    JenkinsCredentialsError,
    create_jenkins_client,
    get_jenkins_credentials,
)

_CLIENT = "mcp_coder.jenkins_operations.client"


def _config(**overrides: str | None) -> dict[str, str | None]:
    """Full Jenkins config with selected keys overridden.

    Returns:
        Dict shaped like ``get_jenkins_config()``'s result.
    """
    config: dict[str, str | None] = {
        "server_url": "https://j",
        "username": "u",
        "api_token": "t",
    }
    config.update(overrides)
    return config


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

    @patch(f"{_CLIENT}.get_config_values")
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
        with patch(f"{_CLIENT}.get_jenkins_config", return_value=config):
            assert get_jenkins_credentials() == ("https://j", "u", "t")

    @pytest.mark.parametrize("value", [None, "", "   ", "\t\n"])
    def test_absent_empty_and_whitespace_are_missing(self, value: str | None) -> None:
        """None, empty and whitespace-only values all count as missing."""
        with patch(
            f"{_CLIENT}.get_jenkins_config", return_value=_config(api_token=value)
        ):
            with pytest.raises(JenkinsCredentialsError) as info:
                get_jenkins_credentials()
        assert info.value.missing == ["api_token"]

    def test_error_lists_missing_keys_in_order(self) -> None:
        """``missing`` and the message name the keys in setting order."""
        config = _config(server_url="", username=None, api_token=" ")
        with patch(f"{_CLIENT}.get_jenkins_config", return_value=config):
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
            f"{_CLIENT}.get_jenkins_config", return_value=_config(server_url="  ")
        ):
            with pytest.raises(ValueError) as info:
                get_jenkins_credentials()
        assert str(info.value).startswith(
            "Jenkins configuration incomplete. Missing: server_url"
        )


class TestCreateJenkinsClient:
    """Tests for create_jenkins_client function."""

    def test_returns_client_built_from_credentials(self) -> None:
        """The client class is called with the stripped credentials."""
        with (
            patch(
                f"{_CLIENT}.get_jenkins_config",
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
            patch(f"{_CLIENT}.get_jenkins_config", return_value=config),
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
            patch(f"{_CLIENT}.get_jenkins_config", return_value=_config()),
            patch(
                f"{_CLIENT}.JenkinsClient",
                side_effect=ValueError("Invalid Jenkins URL: https://j"),
            ),
        ):
            with pytest.raises(ValueError, match="Invalid Jenkins URL"):
                create_jenkins_client()
