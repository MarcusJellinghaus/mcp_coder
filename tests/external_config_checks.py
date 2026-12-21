"""Helpers that list missing configuration of the external test groups.

Each public ``missing_<group>_config()`` returns a list of human-readable
sentences, one per missing item; an empty list means the group is configured.
They are used by the groups' skip helpers and by one failing check test per
group, so a scheduled run of a group cannot pass by skipping everything.
"""

import importlib.util
import os
import sys
from pathlib import Path

from mcp_coder.llm.providers.langchain._config_source import _load_langchain_config

REPO_DIR: Path = Path(__file__).resolve().parents[1]

# backend -> (display name, API key env var)
_LANGCHAIN_KEY_VARS: dict[str, tuple[str, str]] = {
    "openai": ("OpenAI", "OPENAI_API_KEY"),
    "gemini": ("Gemini", "GEMINI_API_KEY"),
    "anthropic": ("Anthropic", "ANTHROPIC_API_KEY"),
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


def _missing_langchain_credentials() -> list[str]:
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


def missing_langchain_config() -> list[str]:
    """List what is missing for the ``langchain_integration`` group."""
    missing = _missing_langchain_credentials()
    missing.extend(
        f"{package} not installed"
        for package in _LANGCHAIN_AGENT_PACKAGES
        if not _installed(package)
    )
    venv_scripts = Path(sys.executable).parent
    if not any(
        (venv_scripts / name).exists()
        for name in ("mcp-workspace.exe", "mcp-workspace")
    ):
        missing.append("mcp-workspace not installed in venv")
    if not any(
        (directory / ".mcp.json").is_file() for directory in (REPO_DIR, Path.cwd())
    ):
        missing.append("No .mcp.json found")
    return missing
