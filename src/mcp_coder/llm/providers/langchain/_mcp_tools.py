"""MCP server configuration and tool-building helpers for the LangChain provider.

Loads an ``.mcp.json`` file into a ``MultiServerMCPClient`` server mapping
(with ``${VAR}`` substitution), converts raw MCP tools into LangChain tools
(with schema sanitization), and discovers the tools of every configured
server for ``run_agent_stream`` and ``MCPManager``.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, cast

from mcp_coder.utils.env_placeholders import resolve_placeholders

from ._exceptions import LLMMCPLaunchError

logger = logging.getLogger(__name__)

ServerTools = tuple[str, list[tuple[Any, Any]]]
"""``(server_name, [(raw_tool, lc_tool), ...])`` for one MCP server."""

_KNOWN_FIELDS = {"command", "args", "env", "transport"}
# Claude Code / VS Code fields with no MultiServerMCPClient equivalent;
# dropped without a warning ('type' is replaced by the forced 'transport').
_IGNORED_FIELDS = {"type", "alwaysLoad"}


def _format_launch_error(server_name: str, command: object, exc: BaseException) -> str:
    """Format the user-facing message for a failed MCP server launch.

    Args:
        server_name: Name of the MCP server that failed to launch.
        command: The configured command (may be missing, non-string, or empty).
        exc: The original exception that caused the launch failure.

    Returns:
        A formatted message suitable for use in an LLMMCPLaunchError.
    """
    cmd_str = command if isinstance(command, str) and command else "<unknown>"
    return (
        f"MCP server {server_name!r} failed to launch: {cmd_str} ({type(exc).__name__})"
    )


def _load_mcp_server_config(
    mcp_config_path: str,
    env_vars: dict[str, str] | None = None,
) -> dict[str, dict[str, object]]:
    """Load an ``.mcp.json`` file and resolve ``${VAR}`` placeholders.

    Args:
        mcp_config_path: Absolute path to the ``.mcp.json`` configuration file.
            Callers should use ``resolve_mcp_config_path()`` from ``cli/utils.py``.
        env_vars: Optional extra environment variables. They take precedence
            over ``os.environ`` when resolving placeholders.

    Returns:
        Mapping of server names to their resolved configuration, suitable for
        ``MultiServerMCPClient``.

    Raises:
        ValueError: If MCP config file is not found or invalid.
    """
    path = Path(mcp_config_path)
    with open(path, encoding="utf-8") as fh:
        try:
            raw_config: dict[str, object] = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Failed to parse MCP config file {mcp_config_path}: {exc}"
            ) from exc

    def _resolve(text: str) -> str:
        return resolve_placeholders(text, env_vars)[0]

    servers_raw = raw_config.get("mcpServers")
    if not isinstance(servers_raw, dict):
        raise ValueError(
            f"Expected 'mcpServers' dict in {mcp_config_path}, "
            f"got {type(servers_raw).__name__}"
        )

    result: dict[str, dict[str, object]] = {}

    for server_name, server_cfg in servers_raw.items():
        if not isinstance(server_cfg, dict):
            logger.warning(
                "Skipping non-dict server entry %r in %s",
                server_name,
                mcp_config_path,
            )
            continue

        resolved: dict[str, object] = {}

        for key, value in server_cfg.items():
            if key in _IGNORED_FIELDS:
                continue
            if key not in _KNOWN_FIELDS:
                logger.warning(
                    "Unknown field %r (value: %r) in server %r — ignoring",
                    key,
                    value,
                    server_name,
                )
                continue

            if key == "command" and isinstance(value, str):
                resolved["command"] = _resolve(value)
            elif key == "args" and isinstance(value, list):
                resolved["args"] = [
                    _resolve(item) if isinstance(item, str) else item for item in value
                ]
            elif key == "env" and isinstance(value, dict):
                resolved["env"] = {
                    k: _resolve(v) if isinstance(v, str) else v
                    for k, v in value.items()
                }
            elif key == "transport" and isinstance(value, str) and value != "stdio":
                logger.warning(
                    "Server %r specifies transport %r — only 'stdio' is "
                    "supported; falling back to 'stdio'",
                    server_name,
                    value,
                )
            else:
                resolved[key] = value

        # Always set transport to stdio
        resolved["transport"] = "stdio"

        result[server_name] = resolved

    return result


def _sanitize_tool_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of *schema* with a ``type`` for every property.

    Some MCP servers (e.g. FastMCP with ``Any``-typed parameters) emit
    property definitions like ``{"title": "Content"}`` without a ``type``
    field.  ``langchain-mcp-adapters`` passes these schemas to Pydantic's
    ``StructuredTool`` which rejects them.

    This function adds ``"type": "string"`` as a safe default for any
    property that is missing both ``type`` and ``anyOf``/``allOf``/``oneOf``.

    A deep copy is made so the original MCP tool schema is never mutated.

    Returns:
        A deep copy of the schema dict with ``"type": "string"`` added to any
        property that was missing type information.
    """
    schema = copy.deepcopy(schema)

    props = schema.get("properties")
    if not isinstance(props, dict):
        return schema

    for prop_name, prop_def in props.items():
        if not isinstance(prop_def, dict):
            continue
        has_type_info = any(
            k in prop_def for k in ("type", "anyOf", "allOf", "oneOf", "$ref")
        )
        if not has_type_info:
            prop_def["type"] = "string"
            logger.debug("Added default type 'string' to schema property %r", prop_name)

    return schema


def _convert_server_tools(
    raw_tools: list[Any],
    connection: Any,
    server_name: str,
    tool_interceptors: list[Any] | None = None,
) -> list[Any]:
    """Convert one server's raw MCP tools to LangChain tools.

    Single home for the ``sanitize -> model_copy -> convert`` inner loop; its
    caller is :func:`discover_tools`. Optional ``tool_interceptors`` are
    forwarded verbatim to ``convert_mcp_tool_to_langchain_tool`` (the injection
    point for host-side permission enforcement, issue I2.3).

    No canonical-name metadata stamping is done here — that stays the caller's
    job so the stamp can remain pinned to the raw MCP tool name rather than the
    (possibly renamed) LangChain tool name.

    Args:
        raw_tools: Raw MCP tool objects from ``session.list_tools()``.
        connection: The MCP connection object for this server.
        server_name: Name of the MCP server the tools belong to.
        tool_interceptors: Optional call-level interceptors forwarded to
            ``convert_mcp_tool_to_langchain_tool``. ``None`` means no
            enforcement (the default at every non-manager site).

    Returns:
        LangChain tools in the same order as *raw_tools*.
    """
    from langchain_mcp_adapters.tools import convert_mcp_tool_to_langchain_tool

    lc_tools: list[Any] = []
    for raw_tool in raw_tools:
        sanitized = _sanitize_tool_schema(raw_tool.inputSchema)
        # Shallow copy to avoid mutating the original MCP tool
        tool = raw_tool.model_copy(update={"inputSchema": sanitized})
        lc_tools.append(
            convert_mcp_tool_to_langchain_tool(
                None,
                tool,
                connection=connection,
                server_name=server_name,
                tool_interceptors=tool_interceptors,
            )
        )
    return lc_tools


async def discover_tools(
    server_config: dict[str, dict[str, object]],
    tool_interceptors: list[Any] | None = None,
) -> list[ServerTools]:
    """Connect to every configured MCP server and convert its tools.

    No canonical-name metadata is stamped here: only ``MCPManager`` stamps
    ``mcp_canonical_name``, from the raw tool of each returned pair.

    Args:
        server_config: Mapping of server names to their configuration, as
            returned by ``_load_mcp_server_config``.
        tool_interceptors: Optional call-level interceptors forwarded to
            ``_convert_server_tools``.

    Returns:
        One ``(server_name, [(raw_tool, lc_tool), ...])`` entry per server,
        in server order; each server's pairs are in tool order.

    Raises:
        LLMMCPLaunchError: If a server's executable is missing or not permitted.
    """
    from langchain_mcp_adapters.client import MultiServerMCPClient

    # Load tools with schema sanitization.
    # We cannot use MultiServerMCPClient.get_tools() directly because it
    # passes raw MCP schemas to StructuredTool, which fails on properties
    # without a 'type' field (e.g. FastMCP Any-typed params).
    client = MultiServerMCPClient(cast(Any, server_config))
    servers: list[ServerTools] = []
    for server_name, connection in client.connections.items():
        try:
            async with client.session(server_name) as session:
                raw_tools = (await session.list_tools()).tools
                lc_tools = _convert_server_tools(
                    raw_tools, connection, server_name, tool_interceptors
                )
        except (FileNotFoundError, PermissionError) as exc:
            raise LLMMCPLaunchError(
                _format_launch_error(
                    server_name, server_config[server_name].get("command"), exc
                )
            ) from exc
        servers.append((server_name, list(zip(raw_tools, lc_tools, strict=True))))
    return servers
