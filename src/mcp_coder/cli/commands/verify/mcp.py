"""MCP CONFIG and MCP SERVERS sections of the verify command."""

import argparse
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ....utils.env_placeholders import resolve_placeholders
from ....utils.mcp_verification import ClaudeMCPStatus, required_mcp_servers
from ....utils.verify_render import STATUS_SYMBOLS, Line, Row, SectionBuilder, hint_row

if TYPE_CHECKING:
    # Type-only: probes imports file_access, which imports this module.
    from .probes import VerifyProbes

# Claude active and ``claude mcp list`` could not be parsed: the failure that
# exits 1 needs a visible row. ``parse_claude_mcp_list`` logs the cause at debug.
_CLAUDE_MCP_UNREADABLE = Row(
    "claude mcp list",
    STATUS_SYMBOLS["failure"],
    "could not be read (run with --debug for details)",
)
_LANGCHAIN_MCP_TITLE = "MCP SERVERS (via langchain-mcp-adapters)"


class _DropUnexpandedWarnings(logging.Filter):
    """Scoped filter that drops langchain-mcp-adapters unresolved-var warnings."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "unexpanded variable" not in record.getMessage()


def _load_mcp_json(mcp_json_path: str) -> Any:
    """Parse ``.mcp.json``.

    Raises OSError when the file cannot be read and ``json.JSONDecodeError``
    (a ``ValueError``) when it is not valid JSON.

    Args:
        mcp_json_path: Path to ``.mcp.json``.

    Returns:
        The parsed JSON document (any JSON type).
    """
    return json.loads(Path(mcp_json_path).read_text(encoding="utf-8"))


def _validate_mcp_config(
    mcp_json_path: str,
    env_vars: dict[str, str] | None = None,
) -> tuple[bool | None, str, list[tuple[str, str]]]:
    """Validate ``.mcp.json`` and collect unresolved ``env`` placeholders in one parse.

    Args:
        mcp_json_path: Path to ``.mcp.json``.
        env_vars: Extra variables used to resolve placeholders; they take
            precedence over ``os.environ``.

    Returns:
        ``(ok, message, warnings)`` where:
          - ``ok=True``  -> well-formed, non-empty ``mcpServers``.
          - ``ok=None``  -> WARN: parseable but ``mcpServers`` is empty (``{}``).
          - ``ok=False`` -> hard fail: unparseable JSON, top-level JSON not an
            object, or ``mcpServers`` missing / not an object.
          - ``message``  -> human-readable status for the validity row.
          - ``warnings`` -> list of ``(f"{server} / {env_var}", "${A}, ${B} not set")``
            pairs for placeholders unresolved via ``os.environ`` and
            ``env_vars``; a ``${VAR:-default}`` counts as resolved. A server
            whose ``env`` is not an object is skipped. Always ``[]`` on hard
            fail.
    """
    try:
        data = _load_mcp_json(mcp_json_path)
    except (OSError, json.JSONDecodeError) as exc:
        return (False, f"invalid JSON ({exc})", [])
    # A valid JSON document whose top level is NOT an object (e.g. [], "foo",
    # 42) would make data.get(...) raise AttributeError, which is not caught
    # above and would crash execute_verify. Hard-fail here before calling .get.
    if not isinstance(data, dict):
        return (False, "mcpServers missing or not an object", [])
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        return (False, "mcpServers missing or not an object", [])
    warnings: list[tuple[str, str]] = []
    for name, srv in servers.items():
        env = srv.get("env") if isinstance(srv, dict) else None
        if not isinstance(env, dict):
            continue
        for var, val in env.items():
            if isinstance(val, str) and (
                missing := resolve_placeholders(val, env_vars)[1]
            ):
                warnings.append(
                    (
                        f"{name} / {var}",
                        ", ".join(f"${{{m}}}" for m in missing) + " not set",
                    )
                )
    if not servers:
        return (None, "config present but no servers defined", warnings)
    return (True, "well-formed", warnings)


def _format_mcp_section(
    mcp_results: dict[str, Any],
    symbols: dict[str, str],
    *,
    list_mcp_tools: bool = False,
    for_completeness: bool = False,
) -> tuple[str, list[Line]]:
    """Build the MCP server health check section.

    Args:
        mcp_results: Dict containing server health check results.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        list_mcp_tools: When True, render each tool on its own indented line
            with descriptions aligned globally across all servers.
        for_completeness: If True, append "for completeness" to section title.

    Returns:
        ``(title, lines)`` for the MCP servers section.
    """
    title_suffix = " — for completeness" if for_completeness else ""
    title = f"MCP SERVERS (via langchain-mcp-adapters{title_suffix})"
    # A for-completeness section is exit-neutral: its failures are warnings.
    fail_symbol = symbols["warning"] if for_completeness else symbols["failure"]
    lines: list[Line] = []
    servers = mcp_results["servers"]

    if list_mcp_tools:
        # Compute global max tool name width across ALL servers
        max_name = max(
            (
                len(name)
                for srv in servers.values()
                if srv.get("tool_names")
                for name, _ in srv["tool_names"]
            ),
            default=0,
        )
        for name, entry in servers.items():
            ok = entry.get("ok")
            value = entry.get("value", "")
            symbol = symbols["success"] if ok else fail_symbol
            tool_names = entry.get("tool_names")
            if tool_names:
                lines.append(Row(name, symbol, f"{len(tool_names)} tools available"))
                for tool_name, desc in tool_names:
                    if desc:
                        lines.append(f"    {tool_name:<{max_name + 2}s} {desc}")
                    else:
                        lines.append(f"    {tool_name}")
            else:
                lines.append(Row(name, symbol, value))
    else:
        for name, entry in servers.items():
            ok = entry.get("ok")
            value = entry.get("value", "")
            symbol = symbols["success"] if ok else fail_symbol
            tool_names = entry.get("tool_names")
            if tool_names:
                names_only = [n for n, _d in tool_names]
                tools_text = f"{len(tool_names)} tools: {', '.join(names_only)}"
                lines.append(Row(name, symbol, tools_text, wrap=True))
            else:
                lines.append(Row(name, symbol, value))
    return title, lines


def _format_claude_mcp_section(
    statuses: list[ClaudeMCPStatus],
    symbols: dict[str, str],
    *,
    for_completeness: bool = False,
) -> tuple[str, list[Line]]:
    """Build the MCP server connection section from ``claude mcp list``.

    Args:
        statuses: Parsed connection statuses.
        symbols: Dict with 'success', 'failure', 'warning' keys.
        for_completeness: If True, append "for completeness" to section title
            and render failures as warnings (the section is exit-neutral).

    Returns:
        ``(title, lines)`` for the section.
    """
    title_suffix = " — for completeness" if for_completeness else ""
    fail_symbol = symbols["warning"] if for_completeness else symbols["failure"]
    lines: list[Line] = [
        Row(s.name, symbols["success"] if s.ok else fail_symbol, s.status_text)
        for s in statuses
    ]
    return f"MCP SERVERS (via Claude Code{title_suffix})", lines


def _langchain_mcp_result(
    mcp_config: str, env_vars: dict[str, str], probes: "VerifyProbes"
) -> dict[str, Any] | None:
    """Run the LangChain MCP health check with unexpanded-variable noise dropped.

    Args:
        mcp_config: Resolved ``.mcp.json`` path.
        env_vars: Variables resolving ``${...}`` placeholders.
        probes: Supplies ``verify_mcp_servers``.

    Returns:
        The health result, or None when langchain-mcp-adapters is missing.
    """
    try:
        lc_logger = logging.getLogger("langchain_mcp_adapters")
        log_filter = _DropUnexpandedWarnings()
        lc_logger.addFilter(log_filter)
        try:
            return probes.verify_mcp_servers(mcp_config, env_vars=env_vars)
        finally:
            lc_logger.removeFilter(log_filter)
    except ImportError:
        return None


def _print_langchain_mcp_section(
    mcp_result: dict[str, Any] | None,
    *,
    list_mcp_tools: bool,
    for_completeness: bool,
    out: SectionBuilder,
) -> None:
    """Print MCP SERVERS (via langchain-mcp-adapters), or its skipped note.

    Args:
        mcp_result: The health result; None when the adapters are missing.
        list_mcp_tools: Render each tool on its own line.
        for_completeness: The section is secondary and exit-neutral.
        out: Builder the section is written through.
    """
    if mcp_result is not None:
        out.section(
            *_format_mcp_section(
                mcp_result,
                STATUS_SYMBOLS,
                list_mcp_tools=list_mcp_tools,
                for_completeness=for_completeness,
            )
        )
        return
    from ....llm.providers.langchain._product import (  # noqa: PLC0415  # provider loading
        BASE_EXTRA,
    )

    out.section(
        _LANGCHAIN_MCP_TITLE,
        [
            Row(
                "",
                STATUS_SYMBOLS["warning"],
                "server health check skipped (langchain-mcp-adapters not installed)",
            ),
            hint_row(f'-> pip install "{BASE_EXTRA}"'),
        ],
    )


def _print_mcp_servers_sections(
    args: argparse.Namespace,
    project_dir: Path,
    active_provider: str,
    mcp_config: str,
    env_vars: dict[str, str],
    probes: "VerifyProbes",
    out: SectionBuilder,
) -> None:
    """Print both MCP SERVERS sections; the active provider's comes first.

    Args:
        args: Command line arguments (``list_mcp_tools``).
        project_dir: Project whose required servers are checked.
        active_provider: The resolved LLM provider.
        mcp_config: Resolved, well-formed ``.mcp.json`` path.
        env_vars: Variables resolving ``${...}`` placeholders.
        probes: Supplies ``find_claude_executable``, ``parse_claude_mcp_list``
            and ``verify_mcp_servers``.
        out: Builder the sections are written through.
    """
    claude_exe = probes.find_claude_executable(return_none_if_not_found=True)
    claude_mcp = probes.parse_claude_mcp_list(
        env_vars,
        required_mcp_servers(project_dir),
        mcp_config_path=mcp_config,
        claude_executable=claude_exe,
    )
    mcp_result = _langchain_mcp_result(mcp_config, env_vars, probes)
    list_mcp_tools = getattr(args, "list_mcp_tools", False)

    if active_provider == "claude":
        if claude_mcp is not None:
            out.section(
                *_format_claude_mcp_section(
                    claude_mcp, STATUS_SYMBOLS, for_completeness=False
                )
            )
        else:
            out.section("MCP SERVERS (via Claude Code)", [_CLAUDE_MCP_UNREADABLE])
        _print_langchain_mcp_section(
            mcp_result, list_mcp_tools=list_mcp_tools, for_completeness=True, out=out
        )
        return
    _print_langchain_mcp_section(
        mcp_result, list_mcp_tools=list_mcp_tools, for_completeness=False, out=out
    )
    # An unreadable list prints nothing here: the section is for completeness.
    if claude_mcp is not None:
        out.section(
            *_format_claude_mcp_section(
                claude_mcp, STATUS_SYMBOLS, for_completeness=True
            )
        )


def print_mcp_sections(
    args: argparse.Namespace,
    project_dir: Path,
    active_provider: str,
    mcp_config: str | None,
    env_vars: dict[str, str],
    probes: "VerifyProbes",
    out: SectionBuilder,
) -> bool | None:
    """Print MCP CONFIG, both MCP SERVERS sections and MCP CONFIG WARNINGS.

    The MCP config file's validity row prints first, as the earliest upstream
    signal; it is labelled with the file's name. A malformed file skips the
    server checks so they don't add indirect errors on top of it.

    Args:
        args: Command line arguments (``list_mcp_tools``).
        project_dir: Project whose required servers are checked.
        active_provider: The resolved LLM provider.
        mcp_config: Resolved MCP config file path, or None.
        env_vars: Variables resolving ``${...}`` placeholders.
        probes: Supplies the MCP server checks.
        out: Builder the sections are written through.

    Returns:
        None without an MCP config file; False when it is malformed; else True.
    """
    if not mcp_config:
        return None
    ok, message, warnings = _validate_mcp_config(mcp_config, env_vars=env_vars)
    marker = {
        True: STATUS_SYMBOLS["success"],
        None: STATUS_SYMBOLS["warning"],
        False: STATUS_SYMBOLS["failure"],
    }[ok]
    out.section("MCP CONFIG", [Row(Path(mcp_config).name, marker, message)])
    mcp_config_ok = ok is not False

    if mcp_config_ok:
        _print_mcp_servers_sections(
            args, project_dir, active_provider, mcp_config, env_vars, probes, out
        )

    # Unresolved ${...} placeholders
    if warnings:
        out.section(
            "MCP CONFIG WARNINGS",
            [Row(label, STATUS_SYMBOLS["warning"], value) for label, value in warnings],
        )
    return mcp_config_ok
