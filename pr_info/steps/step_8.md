# Step 8 — `stream_in_thread()` in its own module

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md` only.
> First add the test where a langgraph `NodeCancelledError` reaches the pump in
> `_ask_agent_stream`, and run it against the unchanged code. Then move the queue, thread,
> cancel event, attach/detach, consumer loop, join and held error into
> `stream_in_thread()` in `_thread_stream.py`, with unit tests. `_ask_agent_stream`
> delegates with `yield from`. Update the stale docstrings and register the module.
> One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_thread_stream.py` (new)
- `src/mcp_coder/llm/providers/langchain/_agent_mode.py` — `_ask_agent_stream`
- `src/mcp_coder/llm/providers/langchain/approval_bridge.py` — Protocol docstring
- `src/mcp_coder/icoder/permissions/approval.py` — `ApprovalEngine` docstring
- `src/mcp_coder/icoder/services/llm_service.py` — docstring on attach/detach ownership
- `tests/llm/providers/langchain/test_thread_stream.py` (new)
- `tests/llm/providers/langchain/test_langchain_streaming_agent.py` — NodeCancelledError test
- `tests/llm/providers/langchain/test_langchain_agent_timeout.py`,
  `tests/llm/providers/langchain/test_langchain_ollama_agent.py` — patch targets
- `.importlinter`, `docs/architecture/architecture.md`

## WHAT

```python
def stream_in_thread(
    make_stream: Callable[[threading.Event], AsyncIterator[StreamEvent]],
    *,
    inactivity_timeout: int,
    overall_timeout: float,
    approval_bridge: ApprovalBridge | None,
    on_error: Callable[[Exception], None],
) -> Iterator[StreamEvent]:
    """Run an async event stream in a daemon thread and yield its events.

    Raises:
        TimeoutError: If no event arrives within *inactivity_timeout* seconds
            (pause-free), or the turn exceeds *overall_timeout* seconds.
    """

async def _produce(
    events: AsyncIterator[StreamEvent],
    q: queue.Queue[StreamEvent | None],
    errors: list[Exception],
) -> None: ...      # today's `_run` body: put events, hard cancel is not an error, sentinel in finally

def _consume(
    q: queue.Queue[StreamEvent | None],
    clock: TurnClock,
    cancel: threading.Event,
    inactivity_timeout: int,
    overall_timeout: float,
) -> Iterator[StreamEvent]: ...   # today's `while True` loop, unchanged
```

## HOW

- The code moves from `_ask_agent_stream` unchanged, with all its comments (cleanup
  conditioned on its own setup, attach as the first statement in the `try`, detach
  before join, the `CancelledError` clause, the held-error comment).
- `stream_in_thread` body order:
  `clock = TurnClock(overall_timeout, approval_bridge.pending if approval_bridge is not None else None)` (the clock starts before
  `attach()`) → `try:` attach → start thread running
  `asyncio.run(_produce(make_stream(cancel), q, errors))` → `yield from _consume(...)`
  → `except GeneratorExit: cancel.set(); cancelled = True` → `finally:` detach (if
  attached), then `thread.join(timeout=5)` (if started) → after the `try`:
  `if errors and not cancelled: on_error(errors[0]); raise errors[0]`.
- `_produce` imports `_is_node_cancelled` lazily from `.agent` (as `_agent_mode` does
  today), so a hard cancel (`CancelledError` or `NodeCancelledError`) is not an error and
  prints no traceback.
- Error texts stay byte-identical. The inactivity text formats `inactivity_timeout` as
  given (an `int`, so `no response for 1s` stays `1s`); the overall text formats
  `overall_timeout`.
- Only errors from the agent thread go to `on_error`; the consumer-side `TimeoutError`s
  are raised directly, so `_handle_provider_error` never sees them.
- `_ask_agent_stream` after the change:
  ```python
  async def _events(cancel: threading.Event) -> AsyncIterator[StreamEvent]:
      async for event in run_agent_stream(..., cancel_event=cancel, ...):
          yield _strip_internal_done_keys(event)

  def _on_error(exc: Exception) -> None:
      _handle_provider_error(exc, config.get("backend"), dialed_url(chat_model))

  yield from stream_in_thread(
      _events,
      inactivity_timeout=timeout,
      overall_timeout=_AGENT_OVERALL_TIMEOUT,     # read at call time
      approval_bridge=approval_bridge,
      on_error=_on_error,
  )
  ```
  `yield from` lets `close()` reach the thread cleanup directly, and closing the
  generator raises no held error. Remove the imports `_agent_mode.py` no longer uses
  (`queue`, `threading` at runtime, `TurnClock`, `_is_node_cancelled`). Remove the
  `noqa: C901` on `_ask_agent_stream` if step 7 did not.
- Docstrings: replace "`_ask_agent_stream` owns attach/detach" with `stream_in_thread`
  in `approval_bridge.py`, `icoder/permissions/approval.py` and
  `icoder/services/llm_service.py`. Keep the rest of their text.
- `.importlinter`: add `mcp_coder.llm.providers.langchain._thread_stream` to the
  `langchain_model_layer` `forbidden_modules`. Architecture doc: add `_thread_stream` to
  the glue list.

## ALGORITHM (stream_in_thread)

```
q, errors, cancel = Queue(), [], Event(); clock = TurnClock(...)   # before attach
try:   attach(q.put) if bridge; start daemon thread: asyncio.run(_produce(make_stream(cancel), q, errors))
       yield from _consume(q, clock, cancel, inactivity_timeout, overall_timeout)
except GeneratorExit: cancel.set(); cancelled = True
finally: detach() if attached; join(5) if started
if errors and not cancelled: on_error(errors[0]); raise errors[0]
```

## DATA

Yields the producer's `StreamEvent`s unchanged. Returns `None` at the sentinel.

## TESTS

- `tests/llm/providers/langchain/test_langchain_streaming_agent.py`, **first, against
  the unchanged code**: patch `agent.run_agent_stream` with an async generator that
  yields one event and then raises `langgraph.errors.NodeCancelledError`; call
  `require_real_langchain("langgraph")` (from `approval_harness`), and skip when
  `langgraph.errors` has no `NodeCancelledError`. Expect: the event is yielded, no
  exception is raised, and `_handle_provider_error` is not called. If it fails against
  the unchanged code, write one line to `pr_info/.blocked.txt` and stop.
- `tests/llm/providers/langchain/test_thread_stream.py` (new), with small async
  generators and a fake bridge (`attach`, `detach`, `pending`):
  - events arrive in order; the generator ends at the sentinel
  - an exception in the stream → `on_error` called once, then the same exception is raised
  - `asyncio.CancelledError` in the stream → no `on_error`, no exception
  - `close()` after the first event → the cancel event is set, nothing is raised, the
    thread is joined
  - `detach()` is called before the join, and also when the stream fails
  - inactivity timeout with `inactivity_timeout=1` (a stream that yields nothing and
    polls the cancel event it was given, so the thread ends right after the cancel) →
    `TimeoutError`, the cancel event is set, `on_error` is not called
- Patch targets: `test_langchain_agent_timeout.py` and `test_langchain_ollama_agent.py`
  patch `_agent_mode.queue.Queue` / `_agent_mode.threading.Thread`. Change them to
  `mcp_coder.llm.providers.langchain._thread_stream.queue.Queue` /
  `..._thread_stream.threading.Thread`. Assertions stay unchanged.
- The end-to-end tests (`test_approval_*`, `test_langchain_agent_stream_history.py`,
  `test_langchain_streaming_agent.py`) stay unchanged apart from patch targets and must
  pass.
- Slow or integration tests: none (`textual_integration` is not affected: only
  docstrings change in `icoder`).

## Done when

`_ask_agent_stream` has no `noqa: C901`, it only prepares the turn and delegates, and
the docstrings name `stream_in_thread` as the owner of attach and detach.
