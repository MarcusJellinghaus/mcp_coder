"""Tests for config schema and type validation in user_config_schema and user_config modules."""

from pathlib import Path

import pytest

from mcp_coder.utils.log_utils import SENSITIVE_KEY_PATTERNS
from mcp_coder.utils.user_config import get_config_values, verify_config
from mcp_coder.utils.user_config_schema import (
    _CONFIG_SCHEMA,
    FieldDef,
    _get_field_def,
)


class TestConfigTypeValidation:
    """Tests for schema-driven type validation in get_config_values."""

    def test_string_in_bool_field_raises_valueerror(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """TOML string 'true' in a bool field raises ValueError."""
        config_file = tmp_path / "config.toml"
        config_file.write_text('[mlflow]\nenabled = "true"\n', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected bool.*got str"):
            get_config_values([("mlflow", "enabled", None)])

    def test_wrong_type_message_omits_value(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A secret of the wrong type is not quoted in the error."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            '[github]\ntoken = ["sk-made-up-secret-123"]\n', encoding="utf-8"
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)

        with pytest.raises(ValueError, match="expected str.*got list") as exc_info:
            get_config_values([("github", "token", None)])

        assert "sk-made-up-secret-123" not in str(exc_info.value)

    def test_string_in_int_field_raises_valueerror(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """TOML string "3" in an int field raises ValueError."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            '[vscodeclaude]\nworkspace_base = "/tmp"\nmax_sessions = "3"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected int.*got str"):
            get_config_values([("vscodeclaude", "max_sessions", None)])

    def test_int_in_extra_mcp_config_raises_valueerror(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """TOML int in the str field vscodeclaude.extra_mcp_config raises ValueError."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            '[vscodeclaude]\nworkspace_base = "/tmp"\nextra_mcp_config = 3\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected str.*got int"):
            get_config_values([("vscodeclaude", "extra_mcp_config", None)])

    def test_extra_mcp_config_string_returned_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A string vscodeclaude.extra_mcp_config is returned as written."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            '[vscodeclaude]\nworkspace_base = "/tmp"\n'
            'extra_mcp_config = "~/.claude.json"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_config_values([("vscodeclaude", "extra_mcp_config", None)])
        assert result[("vscodeclaude", "extra_mcp_config")] == "~/.claude.json"

    def test_bool_in_int_field_raises_valueerror(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """TOML boolean true in an int field raises ValueError (bool is subclass of int)."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            '[vscodeclaude]\nworkspace_base = "/tmp"\nmax_sessions = true\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected int.*got bool"):
            get_config_values([("vscodeclaude", "max_sessions", None)])

    def test_native_bool_in_bool_field_passes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Native TOML bool in a bool field passes validation."""
        config_file = tmp_path / "config.toml"
        config_file.write_text("[mlflow]\nenabled = true\n", encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_config_values([("mlflow", "enabled", None)])
        assert result[("mlflow", "enabled")] is True

    def test_unknown_section_key_no_validation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Keys not in schema pass through without validation."""
        config_file = tmp_path / "config.toml"
        config_file.write_text('[custom]\nfoo = "bar"\n', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_config_values([("custom", "foo", None)])
        assert result[("custom", "foo")] == "bar"

    def test_env_var_bypasses_type_validation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Env var values are strings and bypass schema type validation."""
        monkeypatch.setenv("GITHUB_TOKEN", "env_token_string")

        result = get_config_values([("github", "token", None)])
        assert result[("github", "token")] == "env_token_string"

    def test_valueerror_message_includes_context(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """ValueError message includes section, key, expected type, actual type, value."""
        config_file = tmp_path / "config.toml"
        config_file.write_text('[mlflow]\nenabled = "yes"\n', encoding="utf-8")
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match=r"\[mlflow\].*enabled.*bool.*str"):
            get_config_values([("mlflow", "enabled", None)])

    def test_wildcard_section_validates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """coordinator.repos.* fields are validated against wildcard schema."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            '[coordinator.repos.myrepo]\nrepo_url = "https://example.com"\n'
            'update_issue_labels = "true"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected bool.*got str"):
            get_config_values(
                [("coordinator.repos.myrepo", "update_issue_labels", None)]
            )

    def test_auto_review_flags_parse_as_booleans(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """auto_review_plan/auto_review_implementation parse as native booleans."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[coordinator.repos.myrepo]\n"
            'repo_url = "https://example.com"\n'
            "auto_review_plan = true\n"
            "auto_review_implementation = false\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_config_values(
            [
                ("coordinator.repos.myrepo", "auto_review_plan", None),
                ("coordinator.repos.myrepo", "auto_review_implementation", None),
            ]
        )
        assert result[("coordinator.repos.myrepo", "auto_review_plan")] is True
        assert (
            result[("coordinator.repos.myrepo", "auto_review_implementation")] is False
        )

    def test_auto_merge_parses_as_boolean(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """auto_merge parses as a native boolean."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[coordinator.repos.myrepo]\n"
            'repo_url = "https://example.com"\n'
            "auto_merge = true\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_config_values([("coordinator.repos.myrepo", "auto_merge", None)])
        assert result[("coordinator.repos.myrepo", "auto_merge")] is True

    def test_auto_review_plan_wrong_type_raises_valueerror(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """String in auto_review_plan bool field raises ValueError."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[coordinator.repos.myrepo]\n"
            'repo_url = "https://example.com"\n'
            'auto_review_plan = "true"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected bool.*got str"):
            get_config_values([("coordinator.repos.myrepo", "auto_review_plan", None)])

    def test_issue_conversation_parses_as_boolean(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """issue_conversation parses as a native boolean."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[coordinator.repos.myrepo]\n"
            'repo_url = "https://example.com"\n'
            "issue_conversation = true\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = get_config_values(
            [("coordinator.repos.myrepo", "issue_conversation", None)]
        )
        assert result[("coordinator.repos.myrepo", "issue_conversation")] is True

    def test_issue_conversation_wrong_type_raises_valueerror(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """String in issue_conversation bool field raises ValueError."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[coordinator.repos.myrepo]\n"
            'repo_url = "https://example.com"\n'
            'issue_conversation = "true"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        with pytest.raises(ValueError, match="expected bool.*got str"):
            get_config_values(
                [("coordinator.repos.myrepo", "issue_conversation", None)]
            )


class TestConfigSchema:
    """Tests for FieldDef and _CONFIG_SCHEMA."""

    def test_field_def_creation(self) -> None:
        """FieldDef stores type, required, and env_var."""
        f = FieldDef(str, required=True, env_var="MY_VAR")
        assert f.field_type is str
        assert f.required is True
        assert f.env_var == "MY_VAR"

    def test_field_def_defaults(self) -> None:
        """FieldDef defaults: required=False, env_var=None."""
        f = FieldDef(bool)
        assert f.required is False
        assert f.env_var is None
        assert f.readable is False

    def test_schema_has_all_known_sections(self) -> None:
        """Schema contains all expected top-level sections."""
        expected = {
            "github",
            "jenkins",
            "mcp",
            "claude",
            "llm",
            "llm.langchain",
            "coordinator",
            "coordinator.repos.*",
            "epic_run",
            "vscodeclaude",
            "mlflow",
        }
        assert set(_CONFIG_SCHEMA.keys()) == expected

    def test_schema_new_keys(self) -> None:
        """executor_capacity and the [epic_run] keys have their declared types."""
        capacity = _get_field_def("coordinator", "executor_capacity")
        lanes = _get_field_def("epic_run", "lanes")
        merge = _get_field_def("epic_run", "merge")
        assert capacity is not None and capacity.field_type is int
        assert lanes is not None and lanes.field_type is int
        assert merge is not None and merge.field_type is str

    def test_schema_vscodeclaude_extra_mcp_config(self) -> None:
        """vscodeclaude.extra_mcp_config is an optional str."""
        field = _get_field_def("vscodeclaude", "extra_mcp_config")
        assert isinstance(field, FieldDef)
        assert field.field_type is str
        assert field.required is False

    def test_no_sensitive_field_is_readable(self) -> None:
        """No field whose name looks like a secret may be printed by config get."""
        assert any(p in "api_key" for p in SENSITIVE_KEY_PATTERNS)
        assert any(p in "token" for p in SENSITIVE_KEY_PATTERNS)
        offenders = [
            f"{section}.{key}"
            for section, fields in _CONFIG_SCHEMA.items()
            for key, field in fields.items()
            if field.readable and any(p in key.lower() for p in SENSITIVE_KEY_PATTERNS)
        ]
        assert not offenders

    def test_verify_knows_new_keys(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """verify_config reports no unknown-key warning for the new keys."""
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[coordinator]\nexecutor_capacity = 4\n"
            '[epic_run]\nlanes = 3\nmerge = "on"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "mcp_coder.utils.user_config.get_config_file_path", lambda: config_file
        )

        result = verify_config()

        unknown = [
            e
            for e in result["entries"]
            if e["status"] == "warning" and "unknown key" in e["value"]
        ]
        assert not unknown

    def test_schema_github_token_env_var(self) -> None:
        """github.token maps to GITHUB_TOKEN."""
        assert _CONFIG_SCHEMA["github"]["token"].env_var == "GITHUB_TOKEN"

    def test_schema_github_trusted_commenters(self) -> None:
        """github.trusted_commenters is a list with no env var override."""
        field = _CONFIG_SCHEMA["github"]["trusted_commenters"]
        assert field.field_type is list
        assert field.env_var is None

    def test_schema_github_traffic_log(self) -> None:
        """github.traffic_log is a bool and traffic_log_dir a str, no env vars."""
        github = _CONFIG_SCHEMA["github"]
        assert github["traffic_log"].field_type is bool
        assert github["traffic_log"].env_var is None
        assert github["traffic_log_dir"].field_type is str
        assert github["traffic_log_dir"].env_var is None

    def test_schema_langchain_env_vars(self) -> None:
        """llm.langchain fields have correct env var mappings."""
        lc = _CONFIG_SCHEMA["llm.langchain"]
        assert lc["backend"].env_var == "MCP_CODER_LLM_LANGCHAIN_BACKEND"
        assert lc["model"].env_var == "MCP_CODER_LLM_LANGCHAIN_MODEL"
        assert lc["base_url"].env_var == "MCP_CODER_LLM_LANGCHAIN_BASE_URL"
        assert lc["api_version"].env_var == "MCP_CODER_LLM_LANGCHAIN_API_VERSION"

    def test_schema_repo_setup_commands(self) -> None:
        """Repo sections declare setup command lists for all three platforms."""
        for key in (
            "setup_commands_windows",
            "setup_commands_linux",
            "setup_commands_macos",
        ):
            field = _get_field_def("coordinator.repos.myrepo", key)
            assert field is not None, key
            assert field.field_type is list

    def test_schema_repo_local_path(self) -> None:
        """Repo sections declare the hub's open-only ``local_path`` as a string."""
        field = _get_field_def("coordinator.repos.myrepo", "local_path")
        assert field is not None
        assert field.field_type is str

    def test_schema_langchain_endpoint_is_removed(self) -> None:
        """The retired 'endpoint' key is no longer a recognised config key."""
        assert "endpoint" not in _CONFIG_SCHEMA["llm.langchain"]
        assert _get_field_def("llm.langchain", "endpoint") is None

    def test_get_field_def_exact_match(self) -> None:
        """_get_field_def returns FieldDef for exact section match."""
        result = _get_field_def("github", "token")
        assert result is not None
        assert result.env_var == "GITHUB_TOKEN"

    def test_get_field_def_wildcard_match(self) -> None:
        """_get_field_def matches coordinator.repos.* sections."""
        result = _get_field_def("coordinator.repos.mcp_coder", "repo_url")
        assert result is not None
        assert result.required is True

    def test_get_field_def_unknown_returns_none(self) -> None:
        """_get_field_def returns None for unknown section/key."""
        assert _get_field_def("unknown", "key") is None
        assert _get_field_def("github", "unknown_key") is None

    def test_field_def_is_frozen(self) -> None:
        """FieldDef instances are immutable."""
        f = FieldDef(str)
        with pytest.raises(AttributeError):
            f.required = True  # type: ignore[misc]
