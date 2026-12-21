"""Helpers that list missing configuration of the external test groups.

Each public ``missing_<group>_config()`` returns a list of human-readable
sentences, one per missing item; an empty list means the group is configured.
They are used by the groups' skip helpers and by one failing check test per
group, so a scheduled run of a group cannot pass by skipping everything.
"""

import importlib.util
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from mcp_coder.cli.utils import resolve_llm_method
from mcp_coder.llm.providers.claude.claude_code_cli import ask_claude_code_cli
from mcp_coder.llm.providers.claude.claude_executable_finder import (
    find_claude_executable,
)
from mcp_coder.llm.providers.copilot.copilot_cli import ask_copilot_cli
from mcp_coder.llm.providers.langchain._config_source import _load_langchain_config
from mcp_coder.llm.types import LLMAuthError
from mcp_coder.utils.executable_finder import find_executable
from mcp_coder.utils.subprocess_runner import CalledProcessError, TimeoutExpired
from mcp_coder.utils.user_config import get_config_values

REPO_DIR: Path = Path(__file__).resolve().parents[1]

# Minimal real prompt that proves a CLI is installed and logged in.
LOGIN_PROMPT = "Reply with OK"

_LOGIN_TIMEOUT_SECONDS = 60
_COPILOT_LOGIN_TIMEOUT_SECONDS = 120
# Tail of the raw CLI output kept in a failure message; the error is at the end.
_CLI_OUTPUT_LIMIT = 2000

MCP_WORKSPACE_MISSING = "mcp-workspace not installed in venv"
MCP_CONFIG_MISSING = "No .mcp.json found"

# backend -> (display name, API key env var)
_LANGCHAIN_KEY_VARS: dict[str, tuple[str, str]] = {
    "openai": ("OpenAI", "OPENAI_API_KEY"),
    "gemini": ("Gemini", "GEMINI_API_KEY"),
    "anthropic": ("Anthropic", "ANTHROPIC_API_KEY"),
}

# [jenkins] config key -> env var that takes priority over it
JENKINS_ENV: dict[str, str] = {
    "server_url": "JENKINS_URL",
    "username": "JENKINS_USER",
    "api_token": "JENKINS_TOKEN",
    "test_job": "JENKINS_TEST_JOB",
}

_LANGCHAIN_AGENT_PACKAGES: tuple[str, ...] = (
    "langchain_mcp_adapters",
    "mcp",
    "langgraph",
)


def _installed(name: str) -> bool:
    """Return whether the package *name* can be imported.

    ``find_spec`` raises ``ValueError`` for a module in ``sys.modules`` whose
    ``__spec__`` is unset (e.g. a ``MagicMock`` stand-in), which counts as
    not installed.
    """
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def missing_langchain_credentials() -> list[str]:
    """List what is missing for a plain langchain request to the backend."""
    if not _installed("langchain_core"):
        return ["langchain-core not installed"]
    try:
        cfg = _load_langchain_config()
    except Exception as exc:  # pylint: disable=broad-except
        return [f"Could not load langchain config: {exc}"]

    missing: list[str] = []
    if not cfg.get("backend"):
        missing.append("llm.langchain.backend not set in config.toml")
    if not cfg.get("model"):
        missing.append("llm.langchain.model not set in config.toml")

    key_var = _LANGCHAIN_KEY_VARS.get(cfg.get("backend") or "")
    if key_var is not None:
        display_name, env_var = key_var
        if not os.getenv(env_var) and not cfg.get("api_key"):
            missing.append(
                f"No {display_name} credentials: set {env_var} "
                "or [llm.langchain] api_key"
            )
    return missing


def find_mcp_workspace() -> Path | None:
    """Return the mcp-workspace executable of the running venv, or ``None``."""
    venv_scripts = Path(sys.executable).parent
    for name in ("mcp-workspace.exe", "mcp-workspace"):
        candidate = venv_scripts / name
        if candidate.exists():
            return candidate
    return None


def find_mcp_config() -> Path | None:
    """Return the project's ``.mcp.json`` (repo root, then cwd), or ``None``."""
    for directory in (REPO_DIR, Path.cwd()):
        candidate = directory / ".mcp.json"
        if candidate.is_file():
            return candidate
    return None


def missing_langchain_config() -> list[str]:
    """List what is missing for the ``langchain_integration`` group."""
    missing = missing_langchain_credentials()
    missing.extend(
        f"{package} not installed"
        for package in _LANGCHAIN_AGENT_PACKAGES
        if not _installed(package)
    )
    if find_mcp_workspace() is None:
        missing.append(MCP_WORKSPACE_MISSING)
    if find_mcp_config() is None:
        missing.append(MCP_CONFIG_MISSING)
    return missing


def _cli_failure(cli: str, exc: CalledProcessError, cwd: str) -> str:
    """Describe a failed CLI call with its raw stderr and output.

    The CLI's stream log lies under the temporary *cwd*, which is deleted
    when the check returns, so the message carries the log's content rather
    than its path. ``exc.output`` takes precedence when the CLI wrapper set it.
    """
    output = str(exc.output or "") or "".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(Path(cwd).rglob("*.ndjson"))
    )
    message = f"{cli} CLI call failed: {exc.stderr or exc}"
    if output.strip():
        message += f"; CLI output: {output.strip()[-_CLI_OUTPUT_LIMIT:]}"
    return message


def missing_claude_cli_config() -> list[str]:
    """List what is missing for the ``claude_cli_integration`` group.

    Sends ``LOGIN_PROMPT`` from a temporary directory, so no project
    ``.mcp.json`` takes part in the login check.
    """
    try:
        find_claude_executable()
    except FileNotFoundError as exc:
        return [f"Claude CLI not installed: {exc}"]
    with tempfile.TemporaryDirectory() as cwd:
        try:
            ask_claude_code_cli(LOGIN_PROMPT, timeout=_LOGIN_TIMEOUT_SECONDS, cwd=cwd)
        except LLMAuthError as exc:
            return [f"Claude CLI not logged in: {exc}"]
        except CalledProcessError as exc:
            return [_cli_failure("Claude", exc, cwd)]
        except TimeoutExpired:
            return [f"Claude CLI call timed out after {_LOGIN_TIMEOUT_SECONDS} s"]
    return []


def missing_copilot_cli_config() -> list[str]:
    """List what is missing for the ``copilot_cli_integration`` group.

    Sends ``LOGIN_PROMPT`` from a temporary directory, so no project
    ``.mcp.json`` takes part in the login check. Copilot has no auth-error
    mapping, so a failed call is reported with the raw CLI stderr and output.
    """
    try:
        find_executable("copilot", install_hint="")
    except FileNotFoundError:
        return ["Copilot CLI not installed"]
    with tempfile.TemporaryDirectory() as cwd:
        try:
            ask_copilot_cli(
                LOGIN_PROMPT, timeout=_COPILOT_LOGIN_TIMEOUT_SECONDS, cwd=cwd
            )
        except CalledProcessError as exc:
            return [_cli_failure("Copilot", exc, cwd)]
        except TimeoutExpired:
            return [
                f"Copilot CLI call timed out after {_COPILOT_LOGIN_TIMEOUT_SECONDS} s"
            ]
    return []


def jenkins_settings() -> dict[str, str | None]:
    """Return the Jenkins test settings, keyed by ``[jenkins]`` config key.

    Each value comes from its env var in ``JENKINS_ENV``, else from the
    ``[jenkins]`` section of the user config; an unset or empty value is
    ``None``. The config file is read at most once.
    """
    values: dict[str, str | None] = {
        key: os.getenv(env_var) or None for key, env_var in JENKINS_ENV.items()
    }
    absent = [key for key, value in values.items() if not value]
    if absent:
        config = get_config_values([("jenkins", key, None) for key in absent])
        for key in absent:
            value = config[("jenkins", key)]
            values[key] = value if isinstance(value, str) and value else None
    return values


def missing_jenkins_config() -> list[str]:
    """List what is missing for the ``jenkins_integration`` group (offline)."""
    return [
        f"{JENKINS_ENV[key]} or [jenkins] {key} not set"
        for key, value in jenkins_settings().items()
        if not value
    ]


def missing_llm_config() -> list[str]:
    """List what is missing for the ``llm_integration`` group.

    Checks that mlflow is installed and that the provider resolved by
    ``resolve_llm_method(None)`` is configured. The dispatch table is built
    per call, so patched group helpers take effect.
    """
    missing: list[str] = [] if _installed("mlflow") else ["mlflow not installed"]
    try:
        provider, source = resolve_llm_method(None)
    except ValueError as exc:
        return missing + [str(exc)]
    group_checks: dict[str, Callable[[], list[str]]] = {
        "claude": missing_claude_cli_config,
        "copilot": missing_copilot_cli_config,
        "langchain": missing_langchain_config,
    }
    return missing + [
        f"{provider} (from {source}): {item}" for item in group_checks[provider]()
    ]
