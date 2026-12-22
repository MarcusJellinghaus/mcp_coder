"""Run an async event stream in a daemon thread and yield its events.

:func:`stream_in_thread` bridges an async stream (the langgraph agent turn) to a
sync generator: a daemon thread runs the stream with ``asyncio.run()`` and puts
every event on a ``queue.Queue``, and the caller's thread reads the queue. It
owns the queue, the thread, the cancel event, the approval bridge's
``attach()``/``detach()``, the join, both streaming timeouts and the error held
from the thread.
"""

from __future__ import annotations

import asyncio
import queue
import threading
from collections.abc import AsyncIterator, Callable, Iterator

from mcp_coder.llm.types import StreamEvent

from ._turn_clock import TurnClock
from .approval_bridge import ApprovalBridge


def stream_in_thread(
    make_stream: Callable[[threading.Event], AsyncIterator[StreamEvent]],
    *,
    inactivity_timeout: int,
    overall_timeout: float,
    approval_bridge: ApprovalBridge | None,
    on_error: Callable[[Exception], None],
) -> Iterator[StreamEvent]:
    """Run an async event stream in a daemon thread and yield its events.

    Args:
        make_stream: Builds the async stream; it receives the cancel event,
            which is set when the consumer stops or a timeout fires.
        inactivity_timeout: Seconds without an event before the turn times out;
            time with a pending approval does not count.
        overall_timeout: Cap in seconds on the whole turn, approval pauses
            deducted.
        approval_bridge: Optional runtime approval engine. Attached to the
            queue for the whole turn, so an ``ask``-gated tool call can emit an
            ``approval_request`` and park on a human decision. Both timeouts
            are suspended while it reports pending work.
        on_error: Called with an exception raised in the stream's thread,
            just before that exception is re-raised here.

    Yields:
        The stream's events, unchanged.

    Raises:
        TimeoutError: If no event arrives within *inactivity_timeout* seconds
            (pause-free), or the turn exceeds *overall_timeout* seconds.
    """  # noqa: DOC502 - raised by _consume
    q: queue.Queue[StreamEvent | None] = queue.Queue()
    error_holder: list[Exception] = []
    cancel = threading.Event()
    cancelled = False

    # Cleanup is conditioned on its own setup having succeeded: `thread` is bound
    # inside the `try` below, so an `attach()` failure would leave it unbound and
    # a `thread.start()` failure would leave it unstarted — either would raise
    # out of the `finally` and mask the original exception.
    thread: threading.Thread | None = None
    thread_started = False
    attached = False

    # Pending approvals pause both timeouts; see `TurnClock`.
    clock = TurnClock(
        overall_timeout,
        approval_bridge.pending if approval_bridge is not None else None,
    )

    try:
        # First statement in the try: everything below can fail, and the engine
        # must never stay attached to a dead turn.
        if approval_bridge is not None:
            approval_bridge.attach(q.put)
            attached = True

        def _thread_main() -> None:
            asyncio.run(_produce(make_stream(cancel), q, error_holder))

        thread = threading.Thread(target=_thread_main, daemon=True)
        thread.start()
        thread_started = True

        yield from _consume(q, clock, cancel, inactivity_timeout, overall_timeout)
    except GeneratorExit:
        cancel.set()
        cancelled = True
    finally:
        # Detach BEFORE the join, never after: detach cancels every still-pending
        # future, which is the only thing that can unpark an interceptor blocked
        # on one. Joining first would burn the full 5s and return with the agent
        # thread still parked. On the normal path the registry is already empty
        # and this is a no-op.
        if attached and approval_bridge is not None:
            approval_bridge.detach()
        if thread is not None and thread_started:
            thread.join(timeout=5)

    # If the async thread raised an exception but the consumer exited
    # normally (sentinel received), re-raise that error. Skipped when
    # cancelled (GeneratorExit) to avoid masking the exit.
    if error_holder and not cancelled:
        held_exc = error_holder[0]
        on_error(held_exc)
        raise held_exc


async def _produce(
    events: AsyncIterator[StreamEvent],
    q: queue.Queue[StreamEvent | None],
    errors: list[Exception],
) -> None:
    """Put every event of *events* on *q*, then the ``None`` sentinel.

    An exception from the stream is appended to *errors* instead of raised;
    a hard cancel is not an error and leaves *errors* empty.
    """
    from .agent import _is_node_cancelled

    try:
        async for event in events:
            q.put(event)
    except asyncio.CancelledError:
        # Hard cancel: the approval engine cancelled the future a parked
        # interceptor was awaiting, which unwinds the whole turn. This is
        # expected, not an error, so `errors` stays empty. It needs its own
        # clause because `CancelledError` is a `BaseException`: `agent.py`'s
        # `except Exception` misses it and so does the one below, and the
        # thread runs a bare `asyncio.run`, which would print the traceback on
        # stderr — i.e. onto a live Textual screen.
        pass
    except Exception as exc:  # pylint: disable=broad-except
        if _is_node_cancelled(exc):
            # The same hard cancel in the shape langgraph gives it when
            # a node body raises `CancelledError`: still not an error.
            pass
        else:
            errors.append(exc)
    finally:
        q.put(None)  # sentinel


def _consume(
    q: queue.Queue[StreamEvent | None],
    clock: TurnClock,
    cancel: threading.Event,
    inactivity_timeout: int,
    overall_timeout: float,
) -> Iterator[StreamEvent]:
    """Yield events from *q* until the sentinel, enforcing both timeouts.

    Raises:
        TimeoutError: On inactivity or when the overall cap is exceeded; the
            cancel event is set first.
    """
    while True:
        clock.begin_wait()
        try:
            event = q.get(timeout=inactivity_timeout)
        except queue.Empty as exc:
            if not clock.inactivity_expired():
                continue
            cancel.set()
            raise TimeoutError(
                f"LLM inactivity timeout (langchain): no response for {inactivity_timeout}s. "
                "Connection closed. You can retry, or use --timeout to increase the limit."
            ) from exc
        clock.sync_pause()  # sampled before the yield blocks on the UI
        if event is None:
            break
        if clock.overall_exceeded():
            cancel.set()
            raise TimeoutError(
                f"Agent execution exceeded {overall_timeout}s overall timeout"
            )
        yield event
