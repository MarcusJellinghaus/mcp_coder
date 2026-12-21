"""Schema of the user config file (config.toml).

Defines the known sections and fields: each field's type, whether it is
required, the environment variable that overrides it, and whether
`mcp-coder config get` may print it.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FieldDef:
    """Schema definition for a single config field."""

    field_type: type  # str, bool, int, list
    required: bool = False
    env_var: str | None = None
    readable: bool = False  # readable via `mcp-coder config get`


_CONFIG_SCHEMA: dict[str, dict[str, FieldDef]] = {
    "github": {
        "token": FieldDef(str, required=True, env_var="GITHUB_TOKEN"),
        "test_repo_url": FieldDef(str, env_var="GITHUB_TEST_REPO_URL"),
        "trusted_commenters": FieldDef(list),
        "traffic_log": FieldDef(bool),
        "traffic_log_dir": FieldDef(str),
    },
    "jenkins": {
        "server_url": FieldDef(str, required=True, env_var="JENKINS_URL"),
        "username": FieldDef(str, required=True, env_var="JENKINS_USER"),
        "api_token": FieldDef(str, required=True, env_var="JENKINS_TOKEN"),
        "test_job": FieldDef(str),
        "test_job_coordination": FieldDef(str),
    },
    "mcp": {
        "default_config_path": FieldDef(str, env_var="MCP_CODER_MCP_CONFIG"),
    },
    "claude": {
        "default_settings_path": FieldDef(str, env_var="MCP_CODER_CLAUDE_SETTINGS"),
    },
    "llm": {
        "default_provider": FieldDef(str),
    },
    "llm.langchain": {
        "backend": FieldDef(str, env_var="MCP_CODER_LLM_LANGCHAIN_BACKEND"),
        "model": FieldDef(str, env_var="MCP_CODER_LLM_LANGCHAIN_MODEL"),
        "api_key": FieldDef(str),
        "base_url": FieldDef(str, env_var="MCP_CODER_LLM_LANGCHAIN_BASE_URL"),
        "api_version": FieldDef(str, env_var="MCP_CODER_LLM_LANGCHAIN_API_VERSION"),
    },
    "coordinator": {
        "cache_refresh_minutes": FieldDef(int, readable=True),
        "dispatch_delay_seconds": FieldDef(int, readable=True),
        "executor_capacity": FieldDef(int, readable=True),
    },
    "coordinator.repos.*": {
        "repo_url": FieldDef(str, required=True),
        "executor_job_path": FieldDef(str, required=True),
        "github_credentials_id": FieldDef(str, required=True),
        "executor_os": FieldDef(str),
        "update_issue_labels": FieldDef(bool),
        "post_issue_comments": FieldDef(bool),
        "auto_review_plan": FieldDef(bool),
        "auto_review_implementation": FieldDef(bool),
        "auto_merge": FieldDef(bool),
        "issue_conversation": FieldDef(bool),
        "setup_commands_windows": FieldDef(list),
        "setup_commands_linux": FieldDef(list),
        "setup_commands_macos": FieldDef(list),
        "local_path": FieldDef(str),
    },
    "epic_run": {
        "lanes": FieldDef(int, readable=True),
        "merge": FieldDef(str, readable=True),
    },
    "vscodeclaude": {
        "workspace_base": FieldDef(str, required=True),
        "max_sessions": FieldDef(int),
        "extra_mcp_config": FieldDef(str),
    },
    "mlflow": {
        "enabled": FieldDef(bool),
        "tracking_uri": FieldDef(str, env_var="MLFLOW_TRACKING_URI"),
        "experiment_name": FieldDef(str, env_var="MLFLOW_EXPERIMENT_NAME"),
        "artifact_location": FieldDef(str, env_var="MLFLOW_DEFAULT_ARTIFACT_ROOT"),
    },
}


def _get_field_def(section: str, key: str) -> FieldDef | None:
    """Look up field definition from schema, supporting wildcard sections.

    Returns:
        The matching FieldDef if found, or None if no definition exists.
    """
    if section in _CONFIG_SCHEMA and key in _CONFIG_SCHEMA[section]:
        return _CONFIG_SCHEMA[section][key]
    if section.startswith("coordinator.repos.") and section.count(".") == 2:
        wildcard = _CONFIG_SCHEMA.get("coordinator.repos.*", {})
        return wildcard.get(key)
    return None
