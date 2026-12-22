"""Tests for ``stream_in_thread``: event order, held error, cancel, cleanup order."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Callable, Generator
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.providers.langchain._thread_stream import stream_in_thread
from mcp_coder.llm.types import StreamEvent

_THREAD_STREAM = "mcp_coder.llm.providers.langchain._thread_stream"


class _FakeBridge:
    """Approval bridge that records its calls into a shared log."""

    def __init__(self, log: list[str]) -> None:
        self._log = log

    def attach(self, emit: Callable[[StreamEvent], None]) -> None:
        self._log.append("attach")

    def detach(self) -> None:
        self._log.append("detach")

    def pending(self) -> int:
        return 0


def _recording_thread_cls(log: list[str]) -> type[threading.Thread]:
    """Return a ``Thread`` subclass that logs each ``join`` call."""

    class _RecordingThread(threading.Thread):
        def join(self, timeout: float | None = None) -> None:
            log.append("join")
            super().join(timeout)

    return _RecordingThread


def _events_stream(
    events: list[StreamEvent], exc: BaseException | None = None
) -> Callable[[threading.Event], AsyncIterator[StreamEvent]]:
    """Build a ``make_stream`` yielding *events*, then raising *exc* if given."""

    async def _make(cancel: threading.Event) -> AsyncIterator[StreamEvent]:
        for event in events:
            yield event
        if exc is not None:
            raise exc

    return _make


def _run(
    make_stream: Callable[[threading.Event], AsyncIterator[StreamEvent]],
    on_error: Callable[[Exception], None] | None = None,
    bridge: Any = None,
    inactivity_timeout: int = 5,
) -> list[StreamEvent]:
    return list(
        stream_in_thread(
            make_stream,
            inactivity_timeout=inactivity_timeout,
            overall_timeout=60,
            approval_bridge=bridge,
            on_error=on_error if on_error is not None else MagicMock(),
        )
    )


class TestStreamInThread:
    """Behaviour of the thread+queue bridge."""

    def test_events_arrive_in_order(self) -> None:
        """Every event is yielded in order; the generator ends at the sentinel."""
        events: list[StreamEvent] = [
            {"type": "text_delta", "text": "a"},
            {"type": "text_delta", "text": "b"},
            {"type": "done"},
        ]
        assert _run(_events_stream(events)) == events

    def test_stream_error_reported_then_raised(self) -> None:
        """An exception in the stream goes to ``on_error`` once, then is raised."""
        boom = RuntimeError("boom")
        on_error = MagicMock()
        first: StreamEvent = {"type": "text_delta", "text": "a"}
        received: list[StreamEvent] = []

        gen = stream_in_thread(
            _events_stream([first], boom),
            inactivity_timeout=5,
            overall_timeout=60,
            approval_bridge=None,
            on_error=on_error,
        )
        with pytest.raises(RuntimeError) as excinfo:
            for event in gen:
                received.append(event)

        assert excinfo.value is boom
        on_error.assert_called_once_with(boom)
        assert received == [first]

    def test_cancelled_error_is_not_an_error(self) -> None:
        """``asyncio.CancelledError`` in the stream: no ``on_error``, no exception."""
        on_error = MagicMock()
        first: StreamEvent = {"type": "text_delta", "text": "a"}

        events = _run(
            _events_stream([first], asyncio.CancelledError()), on_error=on_error
        )

        assert events == [first]
        on_error.assert_not_called()

    def test_close_sets_cancel_and_joins(self) -> None:
        """``close()`` after the first event sets the cancel event and joins."""
        log: list[str] = []
        seen_cancel: list[threading.Event] = []
        on_error = MagicMock()

        async def _make(cancel: threading.Event) -> AsyncIterator[StreamEvent]:
            seen_cancel.append(cancel)
            yield {"type": "text_delta", "text": "a"}
            while not cancel.is_set():
                await asyncio.sleep(0.01)
            yield {"type": "text_delta", "text": "after cancel"}

        with patch(f"{_THREAD_STREAM}.threading.Thread", _recording_thread_cls(log)):
            gen = cast(
                Generator[StreamEvent, None, None],
                stream_in_thread(
                    _make,
                    inactivity_timeout=5,
                    overall_timeout=60,
                    approval_bridge=None,
                    on_error=on_error,
                ),
            )
            assert next(gen) == {"type": "text_delta", "text": "a"}
            gen.close()

        assert seen_cancel[0].is_set()
        assert log == ["join"]
        on_error.assert_not_called()

    def test_detach_before_join(self) -> None:
        """The bridge is attached first, then detached before the join."""
        log: list[str] = []
        with patch(f"{_THREAD_STREAM}.threading.Thread", _recording_thread_cls(log)):
            _run(_events_stream([{"type": "done"}]), bridge=_FakeBridge(log))

        assert log == ["attach", "detach", "join"]

    def test_detach_before_join_when_stream_fails(self) -> None:
        """A failing stream still detaches the bridge before the join."""
        log: list[str] = []
        with (
            patch(f"{_THREAD_STREAM}.threading.Thread", _recording_thread_cls(log)),
            pytest.raises(RuntimeError, match="boom"),
        ):
            _run(
                _events_stream([], RuntimeError("boom")),
                bridge=_FakeBridge(log),
            )

        assert log == ["attach", "detach", "join"]

    def test_inactivity_timeout(self) -> None:
        """No event within the timeout: ``TimeoutError``, cancel set, no ``on_error``."""
        seen_cancel: list[threading.Event] = []
        on_error = MagicMock()

        async def _make(cancel: threading.Event) -> AsyncIterator[StreamEvent]:
            seen_cancel.append(cancel)
            while not cancel.is_set():
                await asyncio.sleep(0.01)
            # Never true at runtime; the yield keeps this an async generator.
            if not cancel.is_set():
                yield {}

        with pytest.raises(
            TimeoutError,
            match=r"LLM inactivity timeout \(langchain\): no response for 1s\.",
        ):
            _run(_make, on_error=on_error, inactivity_timeout=1)

        assert seen_cancel[0].is_set()
        on_error.assert_not_called()
