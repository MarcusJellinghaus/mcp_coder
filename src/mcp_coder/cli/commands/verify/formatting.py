"""Section formatters for the verify command.

Pure leaf module: builds the rows of the Claude, LangChain, MLflow and Jenkins
sections from domain verify results, plus the label map they use, and the
``RecordingSectionBuilder`` whose printed rows decide the exit code. The GIT,
GITHUB and GITHUB SECURITY sections come from mcp-workspace's formatters.
Row/section primitives come from ``mcp_coder.utils.verify_render``.
"""

import keyword
import re
from typing import Any

from ....utils.verify_render import (
    STATUS_SYMBOLS,
    Line,
    Row,
    SectionBuilder,
    hint_row,
)

_KEY_REGEX = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class RecordingSectionBuilder(SectionBuilder):
    """SectionBuilder that notes whether any [ERR] row was added.

    ``section()`` routes its lines through ``add()``, so every row verify
    prints passes here: the exit code is 1 exactly when an ``[ERR]`` row was
    printed.
    """

    def __init__(self) -> None:
        super().__init__()
        self.failed = False

    def add(self, *lines: Line) -> None:
        """Note a failure-marked row, then buffer or print the lines."""
        if any(
            isinstance(line, Row) and line.marker == STATUS_SYMBOLS["failure"]
            for line in lines
        ):
            self.failed = True
        super().add(*lines)

    @property
    def exit_code(self) -> int:
        """1 when an ``[ERR]`` row was added, else 0."""
        return 1 if self.failed else 0


def _looks_like_key(token: str) -> bool:
    """Return True if *token* is a non-keyword Python identifier."""
    return bool(_KEY_REGEX.match(token)) and not keyword.iskeyword(token)


_LABEL_MAP: dict[str, str] = {
    # Claude section
    "cli_found": "Claude CLI Found",
    "cli_path": "Path",
    "cli_version": "Version",
    "cli_works": "Executable Works",
    "api_integration": "API Integration",
    # LangChain section
    "backend": "Backend",
    "model": "Model",
    "api_key": "API key",
    "api_version": "API version",
    "langchain_core": "LangChain core",
    "backend_package": "Backend package",
    # "base_url" (contract finding) and "base_url_shape" (heuristic) share a
    # label but are mutually exclusive by construction: the shape check runs
    # only for non-Azure openai, while contract base_url findings arise only
    # in Azure mode or on backends that ignore the key.
    "base_url": "Base URL",
    "base_url_shape": "Base URL",
    "base_url_redirect": "Base URL redirect",
    "api_key_override": "API key override",
    "available_models": "Available models",
    "model_check": "Model available",
    # MCP adapter section
    "mcp_adapters": "MCP adapters",
    "langgraph": "LangGraph",
    # Ollama section
    "ollama_daemon": "Local Ollama daemon",
    "ollama_tools_capability": "Tool-call capability",
    # MLflow section
    "installed": "MLflow installed",
    "enabled": "MLflow enabled",
    "tracking_uri": "Tracking URI",
    "connection": "Connection",
    "experiment": "Experiment",
    "artifact_location": "Artifact location",
    "tracking_data": "Tracking data",
    # Jenkins section (JENKINS JOBS keys are repo names and pass through unmapped)
    "server": "Server",
    "authentication": "Authentication",
    "overall_read": "Overall/Read",
}


def _format_section(
    result: dict[str, Any],
    symbols: dict[str, str],
    *,
    warn_keys: frozenset[str] = frozenset(),
) -> list[Line]:
    """Build the rows of a verification section.

    Args:
        result: Dict from a domain verify function
        symbols: Dict with 'success', 'failure', 'warning' keys
        warn_keys: Keys whose failure is exit-neutral; a failed entry under
            one of them renders as warning instead of failure.

    Returns:
        The section's lines (without the title header), ready for rendering.
    """
    lines: list[Line] = []
    for key, entry in result.items():
        if key == "overall_ok":
            continue
        if not isinstance(entry, dict):
            continue
        label = _LABEL_MAP.get(key, key)
        ok = entry.get("ok")
        value = str(entry.get("value", ""))
        if ok is True:
            symbol = symbols["success"]
        elif ok is False:
            symbol = symbols["warning"] if key in warn_keys else symbols["failure"]
        else:
            symbol = symbols["warning"]
        row_value = value
        error = entry.get("error")
        if error and ok is False:
            row_value = f"{value} ({error})"
        lines.append(Row(label, symbol, row_value))
        if ok is False and "install_hint" in entry:
            lines.append(hint_row(f"-> {entry['install_hint']}"))
    return lines
