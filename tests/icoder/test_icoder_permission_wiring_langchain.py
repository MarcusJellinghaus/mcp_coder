"""Permission-gateway integration through the real langchain converter path.

The ``langchain_integration``-marked tests drive a real
``convert_mcp_tool_to_langchain_tool`` + interceptor path end to end, including a
graph-level deny test: a denied call leaves the message history paired, so
``create_react_agent`` does not raise ``INVALID_CHAT_HISTORY`` and the agent
continues past the deny.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.langchain_doubles import make_scripted_chat_model

# ======================================================================
# Integration (real convert_... + interceptor path)
# ======================================================================


@pytest.mark.langchain_integration
@pytest.mark.asyncio
async def test_gateway_denies_never_call_through_real_convert() -> None:
    """End-to-end: a ``never`` tool denies through the real converter path.

    Builds a langchain tool from a fake in-process MCP tool via the real
    ``convert_mcp_tool_to_langchain_tool`` with the gateway interceptor attached,
    then invokes it:

    * a config denying the tool -> invoking yields ``ToolMessage(status="error")``
      and does **not** raise;
    * an ``always`` tool returns the same result as with no gateway;
    * the turn-level canonical stamp (``MCPManager.canonical_name``) equals the
      interceptor-reconstructed ``f"mcp__{server}__{request.name}"`` — pinning the
      turn-vs-call identity assumption to a fact through the real path.
    """
    from types import SimpleNamespace
    from typing import cast

    # Real adapter + MCP SDK required: skip (not error) when they are absent so
    # explicitly selecting the marker on a base install is a clean skip.
    pytest.importorskip("langchain_mcp_adapters")
    pytest.importorskip("mcp")

    from langchain_mcp_adapters.tools import (  # pylint: disable=import-error
        convert_mcp_tool_to_langchain_tool,
    )
    from mcp.types import CallToolResult  # pylint: disable=import-error
    from mcp.types import Tool as MCPTool  # pylint: disable=import-error

    from mcp_coder.icoder.permissions import (
        Matcher,
        PermissionConfig,
        Policy,
        Rule,
    )
    from mcp_coder.icoder.permissions.gateway import LangchainEnforcementGateway
    from mcp_coder.llm.providers.langchain.mcp_manager import MCPManager

    server = "srv"
    # Build via model_validate (alias-aware) so the on-disk MCP field names
    # (``inputSchema``, ``isError``) parse cleanly regardless of the model's
    # Python attribute aliases.
    fake_tool = MCPTool.model_validate(
        {
            "name": "do_it",
            "description": "",
            "inputSchema": {"type": "object", "properties": {}},
        }
    )
    tool_call = {"name": fake_tool.name, "args": {}, "id": "c1", "type": "tool_call"}

    def _rule(policy: Policy) -> Rule:
        return Rule(
            matcher=Matcher(server=server, tool=fake_tool.name),
            policy=policy,
            layer="user",
        )

    class _FakeSession:
        """Fake MCP session whose ``call_tool`` returns a fixed result."""

        async def call_tool(
            self, name: str, args: dict[str, Any], progress_callback: Any = None
        ) -> CallToolResult:
            return CallToolResult.model_validate(
                {
                    "content": [{"type": "text", "text": "ran-ok"}],
                    "isError": False,
                }
            )

    # --- never: denied at call level, no raise, canonical identity captured ---
    deny_gateway = LangchainEnforcementGateway(
        PermissionConfig(rules=(_rule(Policy.NEVER),))
    )
    captured: dict[str, Any] = {}

    async def _capturing_interceptor(request: Any, handler: Any) -> Any:
        captured["request"] = request
        return await deny_gateway.interceptor(request, handler)

    deny_tool = convert_mcp_tool_to_langchain_tool(
        None,
        fake_tool,
        connection={"transport": "stdio"},
        server_name=server,
        tool_interceptors=[_capturing_interceptor],
    )
    deny_msg = await deny_tool.ainvoke(tool_call)
    assert deny_msg.status == "error"

    request = captured["request"]
    reconstructed = f"mcp__{request.server_name}__{request.name}"
    stamped = {
        **(deny_tool.metadata or {}),
        "mcp_canonical_name": f"mcp__{server}__{fake_tool.name}",
    }
    turn_stamp = MCPManager.canonical_name(
        cast(Any, None), SimpleNamespace(metadata=stamped)
    )
    assert turn_stamp == reconstructed

    # --- always: passes through unchanged (same result as with no gateway) ---
    allow_gateway = LangchainEnforcementGateway(
        PermissionConfig(rules=(_rule(Policy.ALWAYS),))
    )
    with_gate = convert_mcp_tool_to_langchain_tool(
        _FakeSession(),
        fake_tool,
        server_name=server,
        tool_interceptors=[allow_gateway.interceptor],
    )
    without_gate = convert_mcp_tool_to_langchain_tool(
        _FakeSession(),
        fake_tool,
        server_name=server,
        tool_interceptors=None,
    )
    with_msg = await with_gate.ainvoke(tool_call)
    without_msg = await without_gate.ainvoke(tool_call)

    def _without_block_ids(content: Any) -> Any:
        """Strip langchain's per-block generated ``id`` from tool content.

        ``langchain_core`` stamps a fresh ``lc_<uuid>`` on every content block at
        invocation time, so two independent ``ainvoke`` calls never compare equal
        raw. The id is not part of what gateway pass-through must preserve.
        """
        if not isinstance(content, list):
            return content
        return [
            (
                ({k: v for k, v in block.items() if k != "id"})
                if isinstance(block, dict)
                else block
            )
            for block in content
        ]

    assert with_msg.status != "error"
    assert _without_block_ids(with_msg.content) == _without_block_ids(
        without_msg.content
    )


@pytest.mark.langchain_integration
@pytest.mark.asyncio
async def test_denied_call_keeps_history_paired_and_agent_continues() -> None:
    """Graph level: a denied call stays paired, so the agent continues past it.

    Drives a scripted ``BaseChatModel`` through a real ``create_react_agent`` /
    ``ToolNode`` over a tool built by the real
    ``convert_mcp_tool_to_langchain_tool`` with the real gateway interceptor. The
    deny ``ToolMessage`` must carry the emitted ``tool_call_id`` — otherwise the
    model's tool_call is unpaired and ``create_react_agent`` raises
    ``INVALID_CHAT_HISTORY`` on the next turn, wedging the agent.

    Assertions read the **graph state** returned by ``ainvoke``, never the
    stream: ``run_agent_stream`` masks the empty id in its ``tool_result`` event
    via ``run_id``, so a stream-only assertion passes even with the bug present.
    The deny-text and captured-request assertions are load-bearing —
    ``ToolNode``'s own error message is also a ``ToolMessage(status="error")``
    with the correct id, so without them the test would pass green even if the
    interceptor was never reached.
    """
    # Real adapter + langgraph + MCP SDK required: skip (not error) when absent
    # so explicitly selecting the marker on a base install is a clean skip.
    pytest.importorskip("langchain_mcp_adapters")
    pytest.importorskip("langgraph")
    pytest.importorskip("mcp")

    from langchain_core.messages import (  # pylint: disable=import-error
        AIMessage,
        HumanMessage,
        ToolMessage,
    )
    from langchain_mcp_adapters.tools import (  # pylint: disable=import-error
        convert_mcp_tool_to_langchain_tool,
    )
    from langgraph.prebuilt import create_react_agent  # pylint: disable=import-error
    from mcp.types import Tool as MCPTool  # pylint: disable=import-error

    from mcp_coder.icoder.permissions import (
        Matcher,
        PermissionConfig,
        Policy,
        Rule,
    )
    from mcp_coder.icoder.permissions.gateway import (
        _DENY_NEVER,
        LangchainEnforcementGateway,
    )

    def _next(n: int) -> AIMessage:
        if n == 1:
            return AIMessage(
                content="",
                tool_calls=[{"name": "do_it", "args": {}, "id": "call_1"}],
            )
        return AIMessage(content="done")

    # Empty-object schema so ``args={}`` passes ToolNode's schema validation,
    # which runs BEFORE the tool coroutine and therefore before the interceptor.
    fake_tool = MCPTool.model_validate(
        {
            "name": "do_it",
            "description": "",
            "inputSchema": {"type": "object", "properties": {}},
        }
    )
    gateway = LangchainEnforcementGateway(
        PermissionConfig(
            rules=(
                Rule(
                    matcher=Matcher(server="srv", tool="do_it"),
                    policy=Policy.NEVER,
                    layer="user",
                ),
            )
        )
    )
    captured: dict[str, Any] = {}

    async def _capturing_interceptor(request: Any, handler: Any) -> Any:
        captured["request"] = request
        return await gateway.interceptor(request, handler)

    tool = convert_mcp_tool_to_langchain_tool(
        None,  # no session needed: the deny never calls the handler
        fake_tool,
        connection={"transport": "stdio"},
        server_name="srv",
        tool_interceptors=[_capturing_interceptor],
    )

    model = make_scripted_chat_model(_next, llm_type="scripted")
    agent = create_react_agent(model, [tool])

    result = await agent.ainvoke({"messages": [HumanMessage("go")]})

    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 1
    assert tool_msgs[0].content == _DENY_NEVER  # the GATEWAY denied it, not ToolNode
    assert captured["request"].name == "do_it"  # the interceptor really ran
    assert tool_msgs[0].status == "error"
    assert tool_msgs[0].tool_call_id == "call_1"  # THE fix, at graph-state level
    assert model.invoke_count == 2  # agent continued past the deny
    assert result["messages"][-1].content == "done"
