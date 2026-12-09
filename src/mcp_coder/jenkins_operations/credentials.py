"""Jenkins settings from environment variables or the config file.

Configuration:
    ~/.mcp_coder/config.toml:
        [jenkins]
        server_url = "https://jenkins.example.com:8080"
        username = "jenkins-user"
        api_token = "your-api-token"

    Environment Variables (override config):
        JENKINS_URL, JENKINS_USER, JENKINS_TOKEN
"""

from ..utils.user_config import get_config_values


def get_jenkins_config() -> dict[str, str | None]:
    """Get Jenkins configuration from environment or config file.

    Priority: Environment variables > Config file > None

    Environment Variables:
        JENKINS_URL: Jenkins server URL with port
        JENKINS_USER: Jenkins username
        JENKINS_TOKEN: Jenkins API token

    Config File (~/.mcp_coder/config.toml):
        [jenkins]
        server_url = "https://jenkins.example.com:8080"
        username = "user"
        api_token = "token"

    Returns:
        Dict with keys: server_url, username, api_token
        Values are None if not configured

    Note:
        test_job is NOT included here - it's only for integration tests
        and is handled separately in the test fixture.
    """
    # get_config_values automatically checks environment variables first
    config = get_config_values(
        [
            ("jenkins", "server_url", None),
            ("jenkins", "username", None),
            ("jenkins", "api_token", None),
        ]
    )

    return {
        "server_url": (
            config[("jenkins", "server_url")]
            if isinstance(config[("jenkins", "server_url")], str)
            else None
        ),
        "username": (
            config[("jenkins", "username")]
            if isinstance(config[("jenkins", "username")], str)
            else None
        ),
        "api_token": (
            config[("jenkins", "api_token")]
            if isinstance(config[("jenkins", "api_token")], str)
            else None
        ),
    }


# Setting key -> the environment variable that overrides it.
ENV_NAMES = {
    "server_url": "JENKINS_URL",
    "username": "JENKINS_USER",
    "api_token": "JENKINS_TOKEN",  # nosec B105 - a variable name, not a secret
}


class JenkinsCredentialsError(ValueError):
    """Jenkins settings missing; ``missing`` names the setting keys."""

    def __init__(self, missing: list[str]) -> None:
        """Build the error from the missing setting keys.

        Args:
            missing: Setting keys (``server_url``, ``username``, ``api_token``)
                that are absent or blank, in that order.
        """
        self.missing = missing
        super().__init__(
            f"Jenkins configuration incomplete. Missing: {', '.join(missing)}\n"
            "Set via environment variables (JENKINS_URL, JENKINS_USER, JENKINS_TOKEN) "
            "or config file [jenkins] section"
        )


def get_jenkins_credentials() -> tuple[str, str, str]:
    """Get Jenkins credentials from environment or config file.

    Priority: Environment variables > Config file. Values are stripped; absent,
    empty and whitespace-only values count as missing.

    Returns:
        Tuple of (server_url, username, api_token).

    Raises:
        JenkinsCredentialsError: If any credential is missing.
    """
    config = get_jenkins_config()
    values = {key: (config.get(key) or "").strip() for key in ENV_NAMES}
    missing = [key for key, value in values.items() if not value]
    if missing:
        raise JenkinsCredentialsError(missing)
    return values["server_url"], values["username"], values["api_token"]
