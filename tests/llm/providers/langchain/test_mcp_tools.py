"""Tests for ``discover_tools`` in ``_mcp_tools``."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mcp_coder.llm.providers.langchain._exceptions import LLMMCPLaunchError
from mcp_coder.llm.providers.langchain._mcp_tools import discover_tools

_PATCH_MCP_CLIENT = "langchain_mcp_adapters.client.MultiServerMCPClient"
_PATCH_HELPER = "mcp_coder.llm.providers.langchain._mcp_tools._convert_server_tools"
_PATCH_CONVERT_TOOL = "langchain_mcp_adapters.tools.convert_mcp_tool_to_langchain_tool"


def _make_raw_tool(name: str) -> MagicMock:
    """Create a mock raw MCP tool with a name and an empty schema."""
    tool = MagicMock()
    tool.name = name
    tool.inputSchema = {"type": "object", "properties": {}}
    return tool


def _build_mock_client(
    server_tools: dict[str, list[MagicMock]],
    session_error: BaseException | None = None,
) -> MagicMock:
    """Build a mock MultiServerMCPClient with the given servers and raw tools.

    Args:
        server_tools: Mapping of server name to its raw tools.
        session_error: Raised by ``client.session(...)`` when given.
    """
    client = MagicMock()
    connections: dict[str, MagicMock] = {}
    sessions: dict[str, AsyncMock] = {}

    for server_name, tools in server_tools.items():
        connections[server_name] = MagicMock(name=f"conn_{server_name}")
        session = AsyncMock()
        session.list_tools = AsyncMock(return_value=SimpleNamespace(tools=tools))
        sessions[server_name] = session

    client.connections = connections

    def _session_factory(name: str) -> AsyncMock:
        if session_error is not None:
            raise session_error
        ctx = AsyncMock()
        ctx.__aenter__ = AsyncMock(return_value=sessions[name])
        ctx.__aexit__ = AsyncMock(return_value=False)
        return ctx

    client.session = MagicMock(side_effect=_session_factory)
    return client


def _convert_by_name(raw_tools: list[Any], *_args: Any) -> list[SimpleNamespace]:
    """Stand-in for ``_convert_server_tools``: one lc tool per raw tool."""
    return [SimpleNamespace(name=f"lc_{t.name}", metadata=None) for t in raw_tools]


class TestDiscoverTools:
    """``discover_tools`` connects to each server and pairs raw with lc tools."""

    @pytest.mark.asyncio
    async def test_two_servers_in_order_with_pairs(self) -> None:
        """Servers and their tools come back in order, raw paired with converted."""
        a1, a2, b1 = _make_raw_tool("a1"), _make_raw_tool("a2"), _make_raw_tool("b1")
        client = _build_mock_client({"alpha": [a1, a2], "beta": [b1]})

        with (
            patch(_PATCH_MCP_CLIENT, return_value=client),
            patch(_PATCH_HELPER, side_effect=_convert_by_name),
        ):
            servers = await discover_tools({"alpha": {}, "beta": {}})

        assert [name for name, _pairs in servers] == ["alpha", "beta"]
        alpha_pairs = servers[0][1]
        beta_pairs = servers[1][1]
        assert [raw for raw, _lc in alpha_pairs] == [a1, a2]
        assert [lc.name for _raw, lc in alpha_pairs] == ["lc_a1", "lc_a2"]
        assert [raw for raw, _lc in beta_pairs] == [b1]
        assert [lc.name for _raw, lc in beta_pairs] == ["lc_b1"]

    @pytest.mark.asyncio
    async def test_interceptors_forwarded_as_fourth_positional(self) -> None:
        """``tool_interceptors`` reaches the helper as its 4th positional argument."""
        sentinel = [object()]
        client = _build_mock_client({"srv": [_make_raw_tool("foo")]})

        with (
            patch(_PATCH_MCP_CLIENT, return_value=client),
            patch(_PATCH_HELPER, side_effect=_convert_by_name) as mock_helper,
        ):
            await discover_tools({"srv": {}}, sentinel)

        args = mock_helper.call_args.args
        assert args[1] is client.connections["srv"]
        assert args[2] == "srv"
        assert args[3] is sentinel

    @pytest.mark.asyncio
    async def test_interceptors_default_to_none(self) -> None:
        """Without interceptors, the helper's 4th positional argument is ``None``."""
        client = _build_mock_client({"srv": [_make_raw_tool("foo")]})

        with (
            patch(_PATCH_MCP_CLIENT, return_value=client),
            patch(_PATCH_HELPER, side_effect=_convert_by_name) as mock_helper,
        ):
            await discover_tools({"srv": {}})

        assert len(mock_helper.call_args.args) == 4
        assert mock_helper.call_args.args[3] is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error",
        [FileNotFoundError("no such file"), PermissionError("denied")],
    )
    async def test_launch_failure_raises_llm_mcp_launch_error(
        self, error: OSError
    ) -> None:
        """A missing or forbidden executable becomes a readable launch error."""
        client = _build_mock_client({"broken": []}, session_error=error)

        with patch(_PATCH_MCP_CLIENT, return_value=client):
            with pytest.raises(LLMMCPLaunchError) as exc_info:
                await discover_tools({"broken": {"command": "/no/such/binary"}})

        message = str(exc_info.value)
        assert "'broken'" in message
        assert "/no/such/binary" in message
        assert type(error).__name__ in message
        assert exc_info.value.__cause__ is error

    @pytest.mark.asyncio
    async def test_returned_tools_are_not_stamped(self) -> None:
        """Discovery adds no ``mcp_canonical_name``; only ``MCPManager`` stamps."""
        client = _build_mock_client({"srv": [_make_raw_tool("foo")]})

        # The real helper runs; only the adapter's converter is replaced.
        with (
            patch(_PATCH_MCP_CLIENT, return_value=client),
            patch(
                _PATCH_CONVERT_TOOL,
                side_effect=lambda *_a, **_k: SimpleNamespace(metadata=None),
            ),
        ):
            servers = await discover_tools({"srv": {}})

        _raw, lc_tool = servers[0][1][0]
        assert not (lc_tool.metadata or {}).get("mcp_canonical_name")
