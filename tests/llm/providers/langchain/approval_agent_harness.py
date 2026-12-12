"""Agent-path harness for the end-to-end in-band approval tests (#1045, Step 11).

Not named ``test_*``, so pytest does not collect it; the tests live in
``test_approval_integration.py``.

**Why the tool is \"MCP-shaped\" rather than a real MCP tool.** In production the
interceptor is installed by ``convert_mcp_tool_to_langchain_tool``, which needs
a live MCP server. The tools below instead call ``gateway.interceptor`` from
their own coroutine, passing the same four attributes the interceptor reads
(``server_name``, ``name``, ``args`` and ``runtime.tool_call_id``). Everything
downstream of that call — the pause, the deny ``ToolMessage``, langgraph's
handling of it — is the production code path, unmodified.

``tool_call_id`` is **injected by langchain** (``InjectedToolCallId``) rather
than hard-coded, because that is the whole point of the deny case: the spike's
FINDINGS §10 recorded that a deny carrying ``tool_call_id=\"\"`` leaves the
model's tool call unpaired, so ``create_react_agent`` raises
``INVALID_CHAT_HISTORY`` and the agent never continues. Test 2 is that
regression, and it can only be one if the id is genuinely the model's.

Session storage goes to ``tmp_path``: this directory's autouse ``_tmp_home``
fixture redirects ``Path.home()`` (R12), which is where ``run_agent_stream``'s
unconditional history write lands. ``_patched_provider`` asserts that rather
than trusting it.

Every ``pytest.importorskip`` and every langchain import lives *inside* a
function, and both fake models are subclassed inside one — see
``approval_harness`` for why CI makes the module-scope version wrong, and why
``importorskip`` alone is not enough in this directory.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any
from unittest.mock import patch
from uuid import uuid4

import pytest

from mcp_coder.icoder.permissions.approval import ApprovalDecision, ApprovalEngine
from mcp_coder.icoder.permissions.gateway import LangchainEnforcementGateway
from mcp_coder.icoder.permissions.model import (
    Matcher,
    PermissionConfig,
    Policy,
    Rule,
)
from mcp_coder.llm.types import StreamEvent
from tests.langchain_doubles import make_scripted_chat_model
from tests.llm.providers.langchain.approval_harness import (
    TOOL_NAME,
    make_fake_chat_model,
    require_real_langchain,
    wait_for,
)

_MOD_LC = "mcp_coder.llm.providers.langchain"
_AGENT_MODE = f"{_MOD_LC}._agent_mode"
_MOD_AGENT = "mcp_coder.llm.providers.langchain.agent"

#: The MCP server name both tools below claim to come from. With ``TOOL_NAME``
#: it forms the canonical ``mcp__test__ping`` the gateway reconstructs.
_SERVER = "test"

#: A second tool, deliberately matched by **no** rule, so it resolves to the
#: config default (``ALWAYS``) and must not be blocked behind a pending approval.
_UNGATED = "pong"

#: How long a test waits for the consumer thread to finish. Comfortably above
#: the provider's own ``thread.join(timeout=5)``.
_JOIN_TIMEOUT = 20.0

#: How long a test waits for an event to reach the consumer.
_EVENT_TIMEOUT = 20.0


#: The developer's real home, read at import time — before any test's redirect
#: — so :func:`_patched_provider` can refuse to write session files into it.
_REAL_HOME = Path.home()


# --- the adapter request shape ------------------------------------------------


@dataclass
class _Runtime:
    """The adapter's per-call runtime, reduced to the field the gateway reads.

    Attributes:
        tool_call_id: The model's own ``call_N`` id for this call.
    """

    tool_call_id: str


@dataclass
class _Request:
    """A ``langchain-mcp-adapters`` tool-call request, reduced to four fields.

    Attributes:
        server_name: The MCP server the call targets.
        name: The bare tool name (the gateway rebuilds ``mcp__server__tool``).
        args: The call arguments.
        runtime: Carries the emitted ``tool_call_id``.
    """

    server_name: str
    name: str
    args: dict[str, Any]
    runtime: _Runtime


@dataclass
class _ToolLog:
    """What the MCP-shaped tools recorded while a turn ran.

    Attributes:
        ran: The bare names of the calls that reached the real handler, in
            completion order — empty for a denied call.
        agent_thread: The thread the tool coroutine ran on, i.e. the provider's
            internal agent thread. Captured here because it is the one thing the
            cancel criterion asserts on and ``_ask_agent_stream`` never exposes.
    """

    ran: list[str] = field(default_factory=list)
    agent_thread: threading.Thread | None = None


# --- building blocks ----------------------------------------------------------


def _provider_config() -> dict[str, str | None]:
    """Return a minimal langchain config dict for the agent branch.

    Returns:
        The config mapping ``_ask_agent_stream`` expects.
    """
    return {
        "provider": "langchain",
        "backend": "openai",
        "model": "gpt-4o",
        "api_key": None,
        "base_url": None,
        "api_version": None,
    }


def _make_gateway(engine: ApprovalEngine) -> LangchainEnforcementGateway:
    """Build a gateway whose only rule puts ``TOOL_NAME`` behind an approval.

    Args:
        engine: The engine the ``AFTER_APPROVAL`` branch prompts through.

    Returns:
        A gateway with one authored ``ask`` rule; every other tool falls through
        to the config default, which the resolver maps to ``ALWAYS``.
    """
    config = PermissionConfig(
        rules=(Rule(Matcher(_SERVER, TOOL_NAME), Policy.AFTER_APPROVAL, "project"),)
    )
    return LangchainEnforcementGateway(config, engine)


def _make_mcp_shaped_tool(
    gateway: LangchainEnforcementGateway,
    log: _ToolLog,
    name: str,
    delay: float = 0.0,
) -> Any:
    """Build a tool that routes its own call through the permission gateway.

    Args:
        gateway: The gateway whose ``interceptor`` gates the call.
        log: Where the tool records the calls that reached the real handler and
            the agent thread it ran on.
        name: The bare tool name the model asks for.
        delay: Seconds the real handler sleeps, used to slow a looping agent.

    Returns:
        A ``StructuredTool`` usable with ``create_react_agent``.
    """
    require_real_langchain("langchain_core")

    from langchain_core.tools import (  # pylint: disable=import-error
        InjectedToolCallId,
        StructuredTool,
    )

    async def _handler(request: Any) -> str:
        """Stand in for the adapter's real downstream handler."""
        if delay:
            await asyncio.sleep(delay)
        log.ran.append(request.name)
        return f"{request.name}-ok"

    async def _call(tool_call_id: Annotated[str, InjectedToolCallId]) -> Any:
        """Enforce policy on this call, exactly as the real adapter would."""
        log.agent_thread = threading.current_thread()
        request = _Request(
            server_name=_SERVER,
            name=name,
            args={},
            runtime=_Runtime(tool_call_id=tool_call_id),
        )
        return await gateway.interceptor(request, _handler)

    # ``from __future__ import annotations`` stores the signature above as
    # *strings*, and ``StructuredTool.from_function`` resolves them with
    # ``get_type_hints`` against this module's globals — where
    # ``InjectedToolCallId`` does not exist, because the import above is
    # deliberately deferred into this function (see ``require_real_langchain``
    # for why every langchain import in this directory has to be). Rebinding the
    # annotations to the real objects makes them resolvable while keeping the id
    # genuinely injected; hard-coding it instead would void the FINDINGS §10
    # deny-pairing regression this module exists for.
    _call.__annotations__ = {
        "tool_call_id": Annotated[str, InjectedToolCallId],
        "return": Any,
    }

    return StructuredTool.from_function(
        coroutine=_call,
        name=name,
        description=f"MCP-shaped {name!r} call routed through the gateway.",
    )


def _make_two_call_model() -> Any:
    """Build a model that asks for the gated **and** the ungated tool at once.

    The Step 3 harness model asks for a single tool, which cannot express \"an
    ungated call runs while a gated one is parked\": ``ToolNode`` only runs calls
    concurrently when they arrive in the *same* ``AIMessage``. Only one test
    needs the wider shape, so the shared harness stays untouched.

    Returns:
        A fresh model instance counting its invokes on ``invoke_count``.
    """
    require_real_langchain("langchain_core")

    from langchain_core.messages import AIMessage  # pylint: disable=import-error

    def _next(n: int) -> AIMessage:
        if n == 1:
            return AIMessage(
                content="",
                tool_calls=[
                    {"name": TOOL_NAME, "args": {}, "id": "call_1"},
                    {"name": _UNGATED, "args": {}, "id": "call_2"},
                ],
            )
        return AIMessage(content="done")

    return make_scripted_chat_model(_next, llm_type="fake-approval-two-call")


def _make_looping_model(tool_name: str) -> Any:
    """Build a model that asks for *tool_name* on **every** invoke.

    The backstop test needs a turn that is still producing events when the
    consumer closes the generator: ``run_agent_stream`` reads ``cancel_event``
    only *between* ``astream_events`` iterations, so a turn parked on a silent
    tool could never show the backstop working.

    Args:
        tool_name: The tool the model keeps asking for.

    Returns:
        A fresh model instance counting its invokes on ``invoke_count``.
    """
    require_real_langchain("langchain_core")

    from langchain_core.messages import AIMessage  # pylint: disable=import-error

    def _next(n: int) -> AIMessage:
        return AIMessage(
            content="",
            tool_calls=[{"name": tool_name, "args": {}, "id": f"call_{n}"}],
        )

    return make_scripted_chat_model(_next, llm_type="fake-approval-looping")


@contextmanager
def _patched_provider(model: Any) -> Iterator[None]:
    """Run the agent branch against *model* and pre-built tools.

    Only the two things a credential-free box cannot supply are stubbed: the
    chat-model factory and the adapter/langgraph dependency assertion (``tools``
    is passed explicitly, so no MCP adapter is needed). History *loading* is
    stubbed because the session ids here are synthetic; the **write** is left
    real and lands under the autouse ``_tmp_home`` redirect — enforced here,
    because that fixture exempts ``langchain_integration``-marked nodes and
    marking this module would silently start writing to the real home.

    Args:
        model: The chat model ``_create_chat_model`` should hand back.

    Yields:
        None, with the provider's agent-mode dependencies stubbed.
    """
    assert Path.home() != _REAL_HOME, "Path.home() is not redirected to tmp_path"
    with (
        patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
        patch(f"{_AGENT_MODE}._create_chat_model", return_value=model),
        patch(f"{_MOD_AGENT}._check_agent_dependencies"),
    ):
        yield


# --- the turn driver ----------------------------------------------------------


@dataclass
class _Live:
    """Everything one gated turn exposes to the test thread.

    Attributes:
        engine: The engine the turn is attached to.
        model: The scripted chat model, for its ``invoke_count``.
        log: What the MCP-shaped tools recorded.
        events: Stream events, appended by the consumer thread.
        errors: What escaped the consumer thread's iteration. A non-empty list
            means ``error_holder`` was re-raised out of the generator.
        escaped: What reached ``threading.excepthook``, i.e. what production
            would have printed on stderr — onto a live Textual screen.
    """

    engine: ApprovalEngine
    model: Any
    log: _ToolLog
    events: list[StreamEvent] = field(default_factory=list)
    errors: list[BaseException] = field(default_factory=list)
    escaped: list[Any] = field(default_factory=list)

    def of_type(self, event_type: str) -> list[StreamEvent]:
        """Return the recorded events of one type, in arrival order.

        Args:
            event_type: The ``type`` value to select.

        Returns:
            The matching events.
        """
        return [e for e in list(self.events) if e.get("type") == event_type]

    def types(self) -> list[str]:
        """Return the recorded event types in arrival order.

        Returns:
            One string per event.
        """
        return [str(e.get("type")) for e in list(self.events)]

    def approval_id(self) -> str:
        """Return the id carried by the first ``approval_request``.

        Returns:
            The registry key :meth:`ApprovalEngine.resolve_pending` answers with.
        """
        requests = self.of_type("approval_request")
        assert requests, "no approval_request reached the consumer"
        return str(requests[0]["approval_id"])


def _consume(gen: Iterator[StreamEvent], live: _Live) -> None:
    """Drain *gen* into *live*, recording whatever escapes.

    Args:
        gen: The provider generator, driven on this (consumer) thread.
        live: Where events and escaping exceptions are recorded.
    """
    try:
        for event in gen:
            live.events.append(event)
    except BaseException as exc:  # pylint: disable=broad-exception-caught
        live.errors.append(exc)


def _run_gated_turn(
    on_pending: Callable[[_Live], None],
    monkeypatch: pytest.MonkeyPatch,
    model: Any | None = None,
    tool_names: Sequence[str] = (TOOL_NAME,),
) -> _Live:
    """Run one turn that parks on an approval, and answer it from *this* thread.

    The generator runs on a consumer thread precisely because that is iCoder's
    topology: the thread that would answer is never the thread inside ``q.get``.

    Args:
        on_pending: Called on the test thread once an ``approval_request`` has
            reached the consumer. Typically resolves or cancels.
        monkeypatch: Used to capture ``threading.excepthook`` rather than let a
            hard cancel print a traceback.
        model: The scripted chat model; defaults to the Step 3 harness model.
        tool_names: The MCP-shaped tools to expose to the agent.

    Returns:
        The completed turn's observations.
    """
    require_real_langchain("langchain_core", "langgraph")

    from mcp_coder.llm.providers.langchain._agent_mode import _ask_agent_stream

    engine = ApprovalEngine()
    gateway = _make_gateway(engine)
    live = _Live(
        engine=engine,
        model=model if model is not None else make_fake_chat_model(),
        log=_ToolLog(),
    )
    tools = [_make_mcp_shaped_tool(gateway, live.log, name) for name in tool_names]
    monkeypatch.setattr(threading, "excepthook", live.escaped.append)

    with _patched_provider(live.model):
        gen = _ask_agent_stream(
            question=f"please call {TOOL_NAME}",
            config=_provider_config(),
            session_id=f"approval-e2e-{uuid4().hex}",
            mcp_config="",
            timeout=30,
            tools=tools,
            approval_bridge=engine,
        )
        consumer = threading.Thread(target=_consume, args=(gen, live), daemon=True)
        consumer.start()
        try:
            assert wait_for(
                lambda: bool(live.of_type("approval_request")), _EVENT_TIMEOUT
            ), f"no approval_request arrived; saw {live.types()}"
            on_pending(live)
            consumer.join(timeout=_JOIN_TIMEOUT)
        finally:
            if consumer.is_alive():
                # Never leave a turn parked on an unanswered approval: the pause
                # suspends both streaming timeouts, so it would wait forever.
                engine.cancel_all()
                consumer.join(timeout=_JOIN_TIMEOUT)

    assert not consumer.is_alive(), "the consumer thread never finished"
    return live


def _allow(live: _Live) -> None:
    """Approve the pending request once, from the test thread."""
    live.engine.resolve_pending(live.approval_id(), ApprovalDecision("allow", "once"))
