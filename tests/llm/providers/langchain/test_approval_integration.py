"""End-to-end in-band approval through the **real** agent path (#1045, Step 11).

Every other module in this feature tests one seam: the engine on pure asyncio
(``tests/icoder/test_permissions_approval.py``), the gateway against a fake
engine, the provider's pause against a scripted producer
(``test_approval_stream_bridge.py``). This one wires the whole chain together —
scripted chat model -> ``create_react_agent`` -> ``ToolNode`` -> the MCP-shaped
tool -> :meth:`LangchainEnforcementGateway.interceptor` -> :class:`ApprovalEngine`
-> the per-turn queue -> ``_ask_agent_stream`` — and drives it exactly the way
iCoder does: the generator runs on a consumer thread while the *test* thread
answers, which is the two-loop topology the whole design exists for.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Generator
from typing import Any, cast
from uuid import uuid4

import pytest

from mcp_coder.icoder.permissions.approval import ApprovalDecision, ApprovalEngine
from mcp_coder.icoder.permissions.gateway import _DENY_USER
from mcp_coder.llm.types import StreamEvent
from tests.llm.providers.langchain.approval_agent_harness import (
    _EVENT_TIMEOUT,
    _UNGATED,
    _allow,
    _Live,
    _make_gateway,
    _make_looping_model,
    _make_mcp_shaped_tool,
    _make_two_call_model,
    _patched_provider,
    _provider_config,
    _run_gated_turn,
    _ToolLog,
)
from tests.llm.providers.langchain.approval_harness import (
    TOOL_NAME,
    require_real_langchain,
    wait_for,
)

# --- 1. allow ------------------------------------------------------------------


def test_allow_runs_the_gated_call_and_the_turn_completes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The gated call blocks, is approved, then runs; the agent continues.

    ``invoke_count == 2`` is the discriminator for \"the agent continued\": the
    second invoke can only happen after the tool result rejoined the history.
    """
    live = _run_gated_turn(_allow, monkeypatch)

    assert live.errors == [], f"the turn raised: {live.errors!r}"
    assert live.escaped == [], (
        f"an exception escaped the agent thread: {live.escaped!r}"
    )
    assert live.of_type("error") == []
    assert live.log.ran == [TOOL_NAME], "the approved call never reached the handler"
    assert live.model.invoke_count == 2, "the agent did not continue past the approval"
    assert live.of_type("done"), f"the turn never completed; saw {live.types()}"

    results = live.of_type("tool_result")
    assert len(results) == 1
    assert results[0]["output"] == f"{TOOL_NAME}-ok"
    assert results[0]["is_error"] is False


# --- 2. deny -------------------------------------------------------------------


def test_deny_returns_a_paired_error_tool_message_and_the_agent_continues(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A refusal becomes a clean ``ToolMessage(status=\"error\")``, not a wedge.

    The ``tool_call_id`` assertion is the FINDINGS §10 regression: with the
    empty id the shipped I2.3 code used, the model's ``call_1`` stays unpaired,
    ``create_react_agent`` raises ``INVALID_CHAT_HISTORY`` and ``invoke_count``
    never reaches 2. Both halves are asserted, because only the second one
    fails when the deny message is unpaired — the stream event cosmetically
    masks an empty id with the langgraph ``run_id``.
    """

    def _deny(live: _Live) -> None:
        live.engine.resolve_pending(
            live.approval_id(), ApprovalDecision("deny", "once")
        )

    live = _run_gated_turn(_deny, monkeypatch)

    assert live.errors == [], f"the turn raised: {live.errors!r}"
    assert live.of_type("error") == []
    assert live.log.ran == [], "a denied call reached the real handler"

    results = live.of_type("tool_result")
    assert len(results) == 1
    assert results[0]["is_error"] is True
    assert results[0]["output"] == _DENY_USER
    assert results[0]["tool_call_id"] == "call_1", "the deny lost the model's call id"

    assert live.model.invoke_count == 2, "the agent did not continue past the deny"
    assert live.of_type("done"), f"the turn never completed; saw {live.types()}"


# --- 3. an ungated call is not blocked behind a pending approval ---------------


def test_ungated_call_runs_while_a_gated_one_is_pending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One parked approval must not stall the sibling calls of the same step.

    ``ToolNode`` gathers the two calls of one ``AIMessage`` concurrently, so the
    ungated ``pong`` has to complete while ``ping`` is still parked. The
    snapshot taken *before* the answer is what makes that ordering an assertion
    rather than a coincidence of the final list.
    """
    observed: list[list[str]] = []

    def _check_then_allow(live: _Live) -> None:
        assert wait_for(lambda: _UNGATED in live.log.ran, _EVENT_TIMEOUT), (
            "the ungated call was blocked behind the pending approval"
        )
        observed.append(list(live.log.ran))
        _allow(live)

    live = _run_gated_turn(
        _check_then_allow,
        monkeypatch,
        model=_make_two_call_model(),
        tool_names=(TOOL_NAME, _UNGATED),
    )

    assert observed == [[_UNGATED]], "the gated call ran before it was approved"
    assert live.errors == []
    assert sorted(live.log.ran) == sorted([_UNGATED, TOOL_NAME])
    assert live.model.invoke_count == 2
    assert live.of_type("done"), f"the turn never completed; saw {live.types()}"


# --- 4. cancel while pending ---------------------------------------------------


def test_cancel_while_pending_unwinds_the_turn_without_replanning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``cancel_all()`` is the only path that can reach a parked interceptor.

    The four assertions are the acceptance criterion: the turn does not
    re-plan (``invoke_count == 1``), the agent thread is dead after the
    provider's own ``join(timeout=5)``, nothing reached the thread excepthook
    (i.e. nothing on stderr, over a live Textual screen), and ``error_holder``
    stayed empty — a hard cancel is an unwind, not an error.
    """
    live = _run_gated_turn(lambda live: live.engine.cancel_all(), monkeypatch)

    assert live.model.invoke_count == 1, "the turn re-planned instead of unwinding"
    assert live.log.ran == [], "the cancelled call reached the handler anyway"
    assert live.escaped == [], (
        f"an exception escaped the agent thread: {live.escaped!r}"
    )
    assert live.errors == [], f"the cancel surfaced as an error: {live.errors!r}"
    assert live.of_type("error") == []

    agent_thread = live.log.agent_thread
    assert agent_thread is not None, "the tool coroutine never ran"
    assert agent_thread.is_alive() is False, (
        "agent thread still parked after join(5) — the cancel did not unwind it"
    )


# --- 5. the generic backstop still works with nothing pending ------------------


def test_generator_close_still_stops_a_turn_with_no_approval_pending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With nothing parked, closing the consumer still ends the turn.

    The direct cancel channel exists because the generic paths cannot reach a
    parked interceptor — not because they stopped working. Here the tool is
    ungated, so events keep flowing and ``run_agent_stream``'s ``cancel_event``
    check is reachable again: ``GeneratorExit`` sets it, the agent breaks at its
    next event, and the agent thread is dead well inside the 5s join.
    """
    require_real_langchain("langchain_core", "langgraph")

    from mcp_coder.llm.providers.langchain._agent_mode import _ask_agent_stream

    engine = ApprovalEngine()
    gateway = _make_gateway(engine)
    log = _ToolLog()
    escaped: list[Any] = []
    monkeypatch.setattr(threading, "excepthook", escaped.append)
    model = _make_looping_model(_UNGATED)
    tool = _make_mcp_shaped_tool(gateway, log, _UNGATED, delay=0.05)

    with _patched_provider(model):
        # Cast because ``_ask_agent_stream`` is annotated with the wider
        # ``Iterator``, and this test needs ``close()`` to reach the
        # ``GeneratorExit`` path.
        gen = cast(
            Generator[StreamEvent, None, None],
            _ask_agent_stream(
                question=f"please call {_UNGATED}",
                config=_provider_config(),
                session_id=f"approval-e2e-{uuid4().hex}",
                mcp_config="",
                timeout=30,
                tools=[tool],
                approval_bridge=engine,
            ),
        )
        seen: list[str] = []
        for event in gen:
            seen.append(str(event.get("type")))
            if event.get("type") == "tool_result":
                break
        # Before the close, not after: the provider's ``finally`` detaches
        # unconditionally, so a post-close check discriminates nothing.
        assert engine.is_attached() is True, "the turn never attached"
        started = time.monotonic()
        gen.close()
        elapsed = time.monotonic() - started

    assert "tool_result" in seen, f"the turn produced no tool result; saw {seen}"
    assert escaped == [], f"an exception escaped the agent thread: {escaped!r}"
    # Well under the provider's own ``thread.join(timeout=5)``: passing costs
    # ~0.1s and the bug costs the whole budget, so a 5.0s threshold would sit
    # exactly on the failure value.
    assert elapsed < 2.0, (
        f"close() took {elapsed:.1f}s — the backstop did not stop the agent, so "
        "the join ran out its budget"
    )

    agent_thread = log.agent_thread
    assert agent_thread is not None, "the tool coroutine never ran"
    assert agent_thread.is_alive() is False, (
        "agent thread still alive after join(5) — the backstop did not stop the turn"
    )


# --- 6. ordering ---------------------------------------------------------------


def test_approval_request_arrives_after_that_tools_tool_use_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The request for a call cannot precede that call's own start row.

    #1045 flags this as a scheduling claim that was never verified: the
    interceptor runs *inside* the tool coroutine, and ``on_tool_start`` fires
    before that coroutine is awaited, so ``tool_use_start`` should reach the
    queue first. A wrong result here is cosmetic — I3.3 would pop a modal for a
    row not yet drawn — so it is reported, not designed around (R17 already
    says the two events share no correlation key).
    """
    live = _run_gated_turn(_allow, monkeypatch)

    types = live.types()
    assert "tool_use_start" in types, f"no tool_use_start was emitted; saw {types}"
    assert "approval_request" in types, f"no approval_request was emitted; saw {types}"
    assert types.index("tool_use_start") < types.index("approval_request"), (
        "approval_request overtook its own tool_use_start — the interceptor "
        f"emitted before langgraph's on_tool_start reached the queue: {types}"
    )
