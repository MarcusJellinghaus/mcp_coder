"""Tests for user_config module."""

import traceback
from collections.abc import Callable
from pathlib import Path

import pytest

from mcp_coder.utils.user_config import (
    UserConfigError,
    get_cache_refresh_minutes,
    get_config_file_path,
    get_config_values,
    load_config,
)

_SECRET = "sk-made-up-secret-123"


class TestLoadConfig:
    """Tests for load_config function."""

    def test_load_config_returns_dict(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Successfully loads valid TOML config."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text('[github]\ntoken = "ghp_test123"\n', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        # Execute
        result = load_config()

        # Verify
        assert isinstance(result, dict)
        assert result == {"github": {"token": "ghp_test123"}}

    def test_load_config_returns_empty_dict_if_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns empty dict when config file doesn't exist."""
        # Setup - point to non-existent file
        config_file = tmp_path / "nonexistent.toml"
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        # Execute
        result = load_config()

        # Verify
        assert result == {}

    def test_load_config_raises_with_detailed_error_on_invalid_toml(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Raises ValueError with file path and line number, without line content."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text('my_unique_key = "unclosed\n', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        # Execute & Verify
        with pytest.raises(ValueError) as exc_info:
            load_config()

        error_message = str(exc_info.value)
        assert "TOML parse error" in error_message  # formatted error
        assert str(config_file) in error_message  # file path included
        assert "line 1" in error_message
        assert "my_unique_key" not in error_message  # line content withheld

    @pytest.mark.parametrize(
        ("content", "line"),
        [
            pytest.param(f'[github]\ntoken = "{_SECRET}\n', 2, id="unclosed-value"),
            pytest.param(f'["{_SECRET}"]\n["{_SECRET}"]\n', 2, id="table-twice"),
            pytest.param(
                f'a = {{ "{_SECRET}" = 1, "{_SECRET}" = 2 }}\n',
                1,
                id="duplicate-inline-key",
            ),
            pytest.param(
                f'["{_SECRET}".b]\nc = 1\n["{_SECRET}"]\nb.d = 2\n',
                4,
                id="redefined-namespace",
            ),
            pytest.param(
                f'"{_SECRET}" = {{ a = 1 }}\n"{_SECRET}".b = 2\n',
                2,
                id="mutated-inline-table",
            ),
            pytest.param(f'token = "{_SECRET}', None, id="end-of-document"),
        ],
    )
    def test_load_config_error_never_shows_file_content(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        content: str,
        line: int | None,
    ) -> None:
        """Neither the message nor a logged traceback quotes the broken file."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(content, encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )
        readers: list[Callable[[], object]] = [
            load_config,
            lambda: get_config_values([("github", "token", "UNSET_TEST_VAR")]),
        ]
        monkeypatch.delenv("UNSET_TEST_VAR", raising=False)
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)

        for read in readers:
            with pytest.raises(UserConfigError) as exc_info:
                read()
            exc = exc_info.value
            assert _SECRET not in str(exc)
            assert _SECRET not in "".join(traceback.format_exception(exc))
            assert exc.path == config_file
            assert exc.line == line

    def test_load_config_not_utf8_names_file_and_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A file that is not UTF-8 reports the line of the first bad byte."""
        config_file = tmp_path / "config.toml"
        config_file.write_bytes(
            b'[github]\ntoken = "' + _SECRET.encode() + b'\xff"\nx = 1\n'
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(UserConfigError) as exc_info:
            load_config()

        exc = exc_info.value
        message = str(exc)
        assert str(config_file) in message
        assert "line 2" in message
        assert "TOML parse error: not valid UTF-8" in message
        assert exc.line == 2
        assert _SECRET not in "".join(traceback.format_exception(exc))

    def test_load_config_unreadable_path_has_no_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A config path that can't be opened raises without a line number."""
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: tmp_path
        )

        with pytest.raises(UserConfigError) as exc_info:
            load_config()

        assert exc_info.value.line is None
        assert exc_info.value.path == tmp_path
        assert "Error reading config file" in str(exc_info.value)

    def test_load_config_preserves_nested_structure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Correctly loads nested TOML sections."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_content = """[github]
token = "ghp_test"

[coordinator.repos.mcp_coder]
repo_url = "https://github.com/test/mcp_coder.git"
executor_os = "linux"
"""
        config_file.write_text(config_content, encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        # Execute
        result = load_config()

        # Verify nested structure is preserved
        assert result["github"]["token"] == "ghp_test"
        assert (
            result["coordinator"]["repos"]["mcp_coder"]["repo_url"]
            == "https://github.com/test/mcp_coder.git"
        )
        assert result["coordinator"]["repos"]["mcp_coder"]["executor_os"] == "linux"


def test_get_config_file_path_uses_shim() -> None:
    """get_config_file_path delegates to the user_app_data shim."""
    from mcp_coder.utils.user_app_data import get_user_app_data_dir

    assert get_config_file_path() == get_user_app_data_dir("mcp_coder") / "config.toml"


class TestGetConfigValues:
    """Tests for get_config_values batch function."""

    def test_get_config_values_returns_multiple_values(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test batch retrieval of multiple config values."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            """
[github]
token = "ghp_test"

[jenkins]
server_url = "http://jenkins"
username = "admin"
""",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )
        # Ensure env vars don't override config file values in this test
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        monkeypatch.delenv("JENKINS_SERVER_URL", raising=False)
        monkeypatch.delenv("JENKINS_URL", raising=False)
        monkeypatch.delenv("JENKINS_USERNAME", raising=False)
        monkeypatch.delenv("JENKINS_USER", raising=False)

        # Execute
        result = get_config_values(
            [
                ("github", "token", None),
                ("jenkins", "server_url", None),
                ("jenkins", "username", None),
            ]
        )

        # Verify
        assert result[("github", "token")] == "ghp_test"
        assert result[("jenkins", "server_url")] == "http://jenkins"
        assert result[("jenkins", "username")] == "admin"

    def test_get_config_values_env_var_priority(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Environment variables take priority over config file."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text('[github]\ntoken = "file_token"', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )
        monkeypatch.setenv("GITHUB_TOKEN", "env_token")

        # Execute
        result = get_config_values([("github", "token", None)])

        # Verify
        assert result[("github", "token")] == "env_token"

    def test_get_config_values_missing_returns_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing keys return None without raising."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text('[github]\ntoken = "test"', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )
        # Ensure GITHUB_TOKEN env var doesn't override config file value
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)

        # Execute
        result = get_config_values(
            [
                ("github", "token", None),
                ("nonexistent", "key", None),
            ]
        )

        # Verify
        assert result[("github", "token")] == "test"
        assert result[("nonexistent", "key")] is None

    def test_get_config_values_nested_sections(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test dot notation for nested sections."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            """
[coordinator.repos.mcp_coder]
repo_url = "https://github.com/test/repo"
executor_os = "linux"
""",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        # Execute
        result = get_config_values(
            [
                ("coordinator.repos.mcp_coder", "repo_url", None),
                ("coordinator.repos.mcp_coder", "executor_os", None),
            ]
        )

        # Verify
        assert (
            result[("coordinator.repos.mcp_coder", "repo_url")]
            == "https://github.com/test/repo"
        )
        assert result[("coordinator.repos.mcp_coder", "executor_os")] == "linux"

    def test_get_config_values_single_disk_read(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Verify config is loaded only once for multiple keys."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text('[a]\nx = "1"\n[b]\ny = "2"', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        load_count = 0
        original_load = load_config

        def counting_load() -> dict[str, object]:
            nonlocal load_count
            load_count += 1
            return original_load()

        monkeypatch.setattr("mcp_coder.utils.user_config.load_config", counting_load)

        # Execute
        get_config_values([("a", "x", None), ("b", "y", None)])

        # Verify
        assert load_count == 1  # Only one disk read

    def test_get_config_values_explicit_env_var(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test explicit env_var parameter overrides auto-detection."""
        # Setup
        monkeypatch.setenv("CUSTOM_VAR", "custom_value")

        # Execute
        result = get_config_values([("any", "key", "CUSTOM_VAR")])

        # Verify
        assert result[("any", "key")] == "custom_value"

    def test_get_config_values_empty_keys_returns_empty_dict(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Empty keys list returns empty dict without loading config."""
        # Setup
        load_called = False

        def mock_load() -> dict[str, object]:
            nonlocal load_called
            load_called = True
            return {}

        monkeypatch.setattr("mcp_coder.utils.user_config.load_config", mock_load)

        # Execute
        result = get_config_values([])

        # Verify
        assert result == {}
        assert not load_called  # Config was never loaded

    def test_get_config_values_all_env_vars_skips_disk(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """If all keys have env vars set, config file is not read."""
        # Setup
        monkeypatch.setenv("GITHUB_TOKEN", "env_gh_token")
        monkeypatch.setenv("JENKINS_URL", "env_jenkins_url")

        load_called = False

        def mock_load() -> dict[str, object]:
            nonlocal load_called
            load_called = True
            return {}

        monkeypatch.setattr("mcp_coder.utils.user_config.load_config", mock_load)

        # Execute
        result = get_config_values(
            [
                ("github", "token", None),
                ("jenkins", "server_url", None),
            ]
        )

        # Verify
        assert result[("github", "token")] == "env_gh_token"
        assert result[("jenkins", "server_url")] == "env_jenkins_url"
        assert not load_called  # Config was never loaded (lazy loading)

    def test_get_config_values_preserves_native_types(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Native TOML types (int, bool) are preserved, not converted to string."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[settings]\ntimeout = 30\ndebug = true", encoding="utf-8"
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_config_values(
            [
                ("settings", "timeout", None),
                ("settings", "debug", None),
            ]
        )

        assert result[("settings", "timeout")] == 30
        assert result[("settings", "debug")] is True


class TestGetCacheRefreshMinutes:
    """Tests for get_cache_refresh_minutes function."""

    def test_get_cache_refresh_minutes_default(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns 1440 when config not set."""
        # Setup - empty config file
        config_file = tmp_path / "config.toml"
        config_file.write_text("", encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        # Execute
        result = get_cache_refresh_minutes()

        # Verify
        assert result == 1440

    def test_get_cache_refresh_minutes_from_config(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns configured value when set."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[coordinator]\ncache_refresh_minutes = 60\n", encoding="utf-8"
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        # Execute
        result = get_cache_refresh_minutes()

        # Verify
        assert result == 60

    @pytest.mark.parametrize(
        "config_value,description",
        [
            ("-10", "negative value"),
            ("0", "zero value"),
        ],
    )
    def test_get_cache_refresh_minutes_invalid_returns_default(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        config_value: str,
        description: str,
    ) -> None:
        """Returns 1440 for invalid values (negative, zero)."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            f"[coordinator]\ncache_refresh_minutes = {config_value}\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_cache_refresh_minutes()

        assert result == 1440, f"Expected default 1440 for {description}"

    def test_get_cache_refresh_minutes_string_raises_valueerror(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """String in int field raises ValueError at schema validation."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            '[coordinator]\ncache_refresh_minutes = "not_a_number"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected int.*got str"):
            get_cache_refresh_minutes()
