"""User configuration utilities for MCP Coder.

This module reads user-level configuration from config.toml files located
in user-specific configuration directories (e.g. ~/.mcp_coder/config.toml).

    config.toml  — user config (API tokens, Jenkins, coordinator settings)
    pyproject.toml — project config (formatter settings, GitHub deps)

For project-level configuration from pyproject.toml, see pyproject_config.py.
"""

import logging
import os
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from ..config.toml_utils import format_toml_error, toml_error_line
from .config_hints import unknown_key_hint
from .config_readable import (
    READABLE,
    _cache_refresh_minutes,
    _dispatch_delay_seconds,
    _epic_run_lanes,
    _epic_run_merge,
    _executor_capacity,
)
from .user_app_data import get_user_app_data_dir
from .user_config_schema import _CONFIG_SCHEMA, FieldDef, _get_field_def


def get_config_file_path() -> Path:
    """Get the path to the user configuration file.

    Returns:
        Path object pointing to ~/.mcp_coder/config.toml on every platform.
    """
    return get_user_app_data_dir("mcp_coder") / "config.toml"


class UserConfigError(ValueError):
    """config.toml exists but cannot be read or parsed."""

    def __init__(self, path: Path, line: int | None, message: str) -> None:
        """Store where the file is faulty alongside the message.

        Args:
            path: The config file.
            line: 1-based faulty line, or None when there is no line to name.
            message: User-facing message; shows no file content.
        """
        super().__init__(message)
        self.path = path
        self.line = line


def load_config() -> dict[str, Any]:
    """Load user configuration from TOML file.

    The file holds tokens, so no error shows its content. Every error is raised
    ``from None``: the parser's exception quotes key and table names, which a
    logged traceback would leak.

    Returns:
        Configuration dictionary. Empty dict if file doesn't exist.

    Raises:
        UserConfigError: If config file exists but can't be read, is not UTF-8
            or has invalid TOML syntax. The message names the file and, where
            known, the line.
    """
    config_path = get_config_file_path()

    # Return empty dict if config file doesn't exist
    if not config_path.exists():
        return {}

    try:
        with open(config_path, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise UserConfigError(
            config_path,
            toml_error_line(e),
            format_toml_error(config_path, e, show_content=False),
        ) from None
    except UnicodeDecodeError as e:
        line = e.object[: e.start].count(b"\n") + 1
        raise UserConfigError(
            config_path,
            line,
            f'  File "{config_path}", line {line}\nTOML parse error: not valid UTF-8',
        ) from None
    except (OSError, ValueError) as e:
        raise UserConfigError(
            config_path, None, f"Error reading config file: {config_path}\n{e}"
        ) from None


def _get_nested_value(
    config_data: dict[str, Any], section: str, key: str
) -> str | bool | int | list[Any] | None:
    """Get a value from nested config data using dot notation for section.

    Args:
        config_data: The loaded config dictionary
        section: Section name with dot notation for nesting (e.g., 'coordinator.repos.mcp_coder')
        key: The key within the section

    Returns:
        The native TOML value, or None if not found
    """
    # Navigate nested sections using dot notation
    section_data: Any = config_data
    section_parts = section.split(".")

    for part in section_parts:
        if not isinstance(section_data, dict) or part not in section_data:
            return None
        section_data = section_data[part]

    # Return None if key doesn't exist in section
    if not isinstance(section_data, dict) or key not in section_data:
        return None

    value: str | bool | int | list[Any] | None = section_data[key]
    return value


def get_config_values(
    keys: list[tuple[str, str, str | None]],
) -> dict[tuple[str, str], str | bool | int | list[Any] | None]:
    """Get multiple config values in one disk read.

    Retrieves configuration values from environment variables or config file,
    with environment variables taking priority. Reads the config file at most
    once, regardless of how many keys are requested.

    Args:
        keys: List of (section, key, env_var) tuples where:
            - section: The TOML section name (supports dot notation for nested
                      sections, e.g., 'coordinator.repos.mcp_coder')
            - key: The configuration key within the section
            - env_var: Optional environment variable name to check first.
                      Use None for auto-detection based on known mappings:
                      - ('github', 'token') -> GITHUB_TOKEN
                      - ('jenkins', 'server_url') -> JENKINS_URL
                      - ('jenkins', 'username') -> JENKINS_USER
                      - ('jenkins', 'api_token') -> JENKINS_TOKEN

    Returns:
        Dict mapping (section, key) tuples to their values (or None if not found).
        Access values using: result[(section, key)]

    Priority: Environment variable > Config file > None

    Raises:
        ValueError: If config file exists but has invalid TOML syntax,
                   or if a config value has the wrong type per the schema.

    Examples:
        # Basic usage with auto-detected env vars
        config = get_config_values([
            ("github", "token", None),
            ("jenkins", "server_url", None),
        ])
        token = config[("github", "token")]

        # With explicit env var override
        config = get_config_values([
            ("custom", "setting", "MY_CUSTOM_VAR"),
        ])

        # Nested sections
        config = get_config_values([
            ("coordinator.repos.mcp_coder", "repo_url", None),
        ])
    """
    results: dict[tuple[str, str], str | bool | int | list[Any] | None] = {}
    config_data: dict[str, Any] | None = None  # Lazy load

    for section, key, env_var in keys:
        # Check env var first (schema lookup replaces _get_standard_env_var)
        field_def = _get_field_def(section, key)
        actual_env_var = env_var or (field_def.env_var if field_def else None)
        if actual_env_var:
            env_value = os.getenv(actual_env_var)
            if env_value:
                results[(section, key)] = env_value
                continue

        # Lazy load config (only if needed, only once)
        if config_data is None:
            config_data = load_config()

        # Navigate to value
        value = _get_nested_value(config_data, section, key)

        # Schema-driven type validation
        if (
            value is not None
            and field_def is not None
            and (
                not isinstance(value, field_def.field_type)
                or (field_def.field_type is int and isinstance(value, bool))
            )
        ):
            raise ValueError(
                f"Config error in [{section}] {key}: "
                f"expected {field_def.field_type.__name__}, "
                f"got {type(value).__name__}. "
                f"Check your config.toml \u2014 use native TOML types."
            )

        results[(section, key)] = value

    return results


def _get_section_data(
    config_data: dict[str, Any], section_name: str
) -> dict[str, Any] | None:
    """Navigate to a section in config data using dot notation.

    Args:
        config_data: The loaded config dictionary
        section_name: Section name with dot notation (e.g., 'llm.langchain')

    Returns:
        The section dict, or None if the section doesn't exist
    """
    current: Any = config_data
    for part in section_name.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current if isinstance(current, dict) else None


def _verify_section(
    section_name: str,
    section_data: dict[str, Any],
    fields: dict[str, FieldDef],
    entries: list[dict[str, str]],
) -> bool:
    """Verify fields in a config section against schema.

    Args:
        section_name: Display name for the section (e.g., 'github')
        section_data: Actual config data for the section
        fields: Schema field definitions for the section
        entries: List to append verification entries to

    Returns:
        True if any error was found
    """
    has_error = False

    for key, field_def in fields.items():
        env_value = os.environ.get(field_def.env_var) if field_def.env_var else None
        config_value = section_data.get(key)

        if env_value:
            source = (
                "(env var, also in config.toml)"
                if config_value is not None
                else "(env var)"
            )
            entries.append(
                {
                    "label": f"[{section_name}]",
                    "status": "ok",
                    "value": f"{key} configured {source}",
                }
            )
        elif config_value is not None:
            if not isinstance(config_value, field_def.field_type) or (
                field_def.field_type is int and isinstance(config_value, bool)
            ):
                entries.append(
                    {
                        "label": f"[{section_name}]",
                        "status": "error",
                        "value": (
                            f"{key}: expected {field_def.field_type.__name__}, "
                            f"got {type(config_value).__name__}"
                        ),
                    }
                )
                has_error = True
            else:
                # Only booleans are shown: other values can be tokens.
                if isinstance(config_value, bool):
                    shown = "true" if config_value else "false"
                else:
                    shown = "configured"
                entries.append(
                    {
                        "label": f"[{section_name}]",
                        "status": "ok",
                        "value": f"{key} {shown} (config.toml)",
                    }
                )
        elif field_def.required:
            entries.append(
                {
                    "label": f"[{section_name}]",
                    "status": "error",
                    "value": f"{key} is required but missing",
                }
            )
            has_error = True
        else:
            entries.append(
                {
                    "label": f"[{section_name}]",
                    "status": "info",
                    "value": f"{key} not configured",
                }
            )

    # Check for unknown keys (skip dict-valued sub-tables like repos)
    for key in section_data:
        if key not in fields and not isinstance(section_data[key], dict):
            hint = unknown_key_hint(section_name, key, fields.keys())
            entries.append(
                {
                    "label": f"[{section_name}]",
                    "status": "warning",
                    "value": f"unknown key: {key}" + (f" — {hint}" if hint else ""),
                }
            )

    return has_error


def _verify_wildcard_repos(
    config_data: dict[str, Any],
    fields: dict[str, FieldDef],
    entries: list[dict[str, str]],
) -> bool:
    """Verify all [coordinator.repos.*] sections.

    Args:
        config_data: The loaded config dictionary
        fields: Schema field definitions for repo sections
        entries: List to append verification entries to

    Returns:
        True if any error was found
    """
    repos = config_data.get("coordinator", {}).get("repos", {})
    if not repos:
        entries.append(
            {
                "label": "[coordinator.repos]",
                "status": "info",
                "value": "no repositories configured",
            }
        )
        return False

    entries.append(
        {
            "label": "[coordinator]",
            "status": "ok",
            "value": f"{len(repos)} repos configured",
        }
    )

    has_error = False
    for repo_name, repo_data in repos.items():
        section_name = f"coordinator.repos.{repo_name}"
        if isinstance(repo_data, dict) and _verify_section(
            section_name, repo_data, fields, entries
        ):
            has_error = True

    return has_error


def verify_config() -> dict[str, Any]:
    """Verify user config file and return structured result.

    Walks ``_CONFIG_SCHEMA`` to check every known section and field.

    Returns:
        Dict with:
        - "entries": list of {"label": str, "status": "ok"|"warning"|"error"|"info",
          "value": str}
        - "has_error": bool (True for invalid TOML, type mismatches, or missing
          required fields)
    """
    entries: list[dict[str, str]] = []
    path = get_config_file_path()
    has_error = False

    # Step 1-2: Check if config file exists
    if not path.exists():
        entries.append(
            {"label": "Config file", "status": "warning", "value": "not found"}
        )
        entries.append({"label": "Expected path", "status": "info", "value": str(path)})
        entries.append(
            {
                "label": "Hint",
                "status": "info",
                "value": "Run 'mcp-coder init' to create a default config",
            }
        )
        config_data: dict[str, Any] = {}
    else:
        # Step 3: Try to load config
        try:
            config_data = load_config()
        except ValueError as e:
            entries.append(
                {"label": "Config file", "status": "error", "value": "invalid TOML"}
            )
            entries.append({"label": "Parse error", "status": "error", "value": str(e)})
            return {"entries": entries, "has_error": True}

        # Config file found and valid
        entries.append({"label": "Config file", "status": "ok", "value": str(path)})

    # Step 4: Walk schema sections
    for section_name, fields in _CONFIG_SCHEMA.items():
        if section_name == "coordinator.repos.*":
            if _verify_wildcard_repos(config_data, fields, entries):
                has_error = True
            continue

        section_data = _get_section_data(config_data, section_name)
        if section_data is None:
            # Section absent: check env vars, but don't error on missing fields
            found_env = False
            for key, field_def in fields.items():
                if field_def.env_var and os.environ.get(field_def.env_var):
                    entries.append(
                        {
                            "label": f"[{section_name}]",
                            "status": "ok",
                            "value": f"{key} configured (env var)",
                        }
                    )
                    found_env = True
            if not found_env:
                entries.append(
                    {
                        "label": f"[{section_name}]",
                        "status": "info",
                        "value": "not configured",
                    }
                )
            continue

        if _verify_section(section_name, section_data, fields, entries):
            has_error = True

    return {"entries": entries, "has_error": has_error}


def find_repo_section_by_url(repo_url: str) -> str | None:
    """Scan all [coordinator.repos.*] sections for matching repo_url.

    Normalizes URLs before comparison (strips trailing .git and slash).

    Args:
        repo_url: Repository URL to match (e.g., "https://github.com/org/repo")

    Returns:
        Section name like "coordinator.repos.mcp_coder", or None if no match.
    """

    def _normalize_url(url: str) -> str:
        """Strip trailing .git and slash from URL.

        Returns:
            Normalized URL string.
        """
        if url.endswith(".git"):
            url = url[:-4]
        return url.rstrip("/")

    normalized_input = _normalize_url(repo_url)
    config = load_config()
    repos = config.get("coordinator", {}).get("repos", {})
    for repo_name, repo_data in repos.items():
        if not isinstance(repo_data, dict):
            continue
        config_url = repo_data.get("repo_url", "")
        if _normalize_url(config_url) == normalized_input:
            return f"coordinator.repos.{repo_name}"
    return None


# Module-level logger for configuration functions
logger = logging.getLogger(__name__)


_T = TypeVar("_T")


def _resolve(
    section: str, key: str, helper: Callable[[object], tuple[_T, str | None]]
) -> _T:
    """Read one key, apply its effective-value helper, log any warning.

    Returns:
        The effective value computed by ``helper``.

    Raises:
        ValueError: If config.toml is unparseable or the value has the wrong
            TOML type (from ``get_config_values``).
    """
    raw = get_config_values([(section, key, None)])[(section, key)]
    value, warning = helper(raw)
    if warning:
        logger.warning(warning)
    return value


def get_cache_refresh_minutes() -> int:
    """Get cache refresh threshold from config with default fallback.

    Returns:
        Cache refresh threshold in minutes (default: 1440 = 24 hours),
        also when the configured value is not positive.

    Raises:
        ValueError: If the TOML value is not an integer (schema type check).
    """
    return _resolve("coordinator", "cache_refresh_minutes", _cache_refresh_minutes)


def get_dispatch_delay_seconds() -> int:
    """Seconds the coordinator waits after starting a build, before the next dispatch.

    Must be longer than the Jenkins quiet period (5 s by default), otherwise the
    capacity re-check misses the build just started.

    Returns:
        The configured value, or 15 when unset or not positive.

    Raises:
        ValueError: If the TOML value is not an integer (schema type check).
    """
    return _resolve("coordinator", "dispatch_delay_seconds", _dispatch_delay_seconds)


def get_executor_capacity() -> int | None:
    """Number of builds the Jenkins executors can run at once.

    Returns:
        The configured value, or None (unknown) when unset or not positive.

    Raises:
        ValueError: If the TOML value is not an integer (schema type check).
    """
    return _resolve("coordinator", "executor_capacity", _executor_capacity)


def get_epic_run_lanes() -> int:
    """Number of parallel lanes `/epic_run` uses.

    Returns:
        The configured value, or 2 when unset or not positive.

    Raises:
        ValueError: If the TOML value is not an integer (schema type check).
    """
    return _resolve("epic_run", "lanes", _epic_run_lanes)


def get_epic_run_merge() -> str:
    """Merge mode of `/epic_run`: "ask", "on" or "off".

    Returns:
        The configured mode, or "ask" when unset or not a known mode.

    Raises:
        ValueError: If the TOML value is not a string (schema type check).
    """
    return _resolve("epic_run", "merge", _epic_run_merge)


def get_readable_values(selector: str | None) -> dict[str, dict[str, Any]]:
    """Effective values of the readable keys matching selector (None = all).

    Matching is by dotted segments: "epic_run" matches "epic_run.lanes",
    "epic" matches nothing.

    Args:
        selector: A dotted section or key, or None for every readable key.

    Returns:
        ``{dotted_key: {"value": ..., "source": "config"|"env"|"default"
        [, "warning": str]}}`` in registry order; empty dict when no readable
        key matches. A matched key with the wrong TOML type falls back to its
        default with source "default" and a "warning" holding the error text,
        unless the selector names exactly one key.

    Raises:
        ValueError: If config.toml is unparseable, or the selector names exactly
            one key and that key has the wrong TOML type.
    """
    keys = [
        k
        for k in READABLE
        if selector is None or k == selector or k.startswith(selector + ".")
    ]
    if not keys:
        return {}
    # Parse once up front so a TOML syntax error raises instead of becoming
    # a per-key warning below.
    load_config()
    single = selector in READABLE
    result: dict[str, dict[str, Any]] = {}
    for dotted in keys:
        section, name = dotted.rsplit(".", 1)
        helper = READABLE[dotted]
        try:
            raw = get_config_values([(section, name, None)])[(section, name)]
        except ValueError as e:
            if single:
                raise
            default, _ = helper(None)
            result[dotted] = {"value": default, "source": "default", "warning": str(e)}
            continue
        value, warning = helper(raw)
        field = _get_field_def(section, name)
        if raw is None or warning:
            source = "default"
        elif field and field.env_var and os.getenv(field.env_var):
            source = "env"
        else:
            source = "config"
        entry: dict[str, Any] = {"value": value, "source": source}
        if warning:
            entry["warning"] = warning
        result[dotted] = entry
    return result
