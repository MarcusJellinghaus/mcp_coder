# Step 3 — Streaming timeout tests: fakes honour `cancel_event`, fake clock for the text stream

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Make the two agent-stream timeout fakes stop when `cancel_event` is set, and
> replace the real 2 s sleep in the text-stream inactivity test with a fake
> clock. Do not change `src/mcp_coder/llm/providers/langchain/_agent_mode.py`
> (the 5 s `thread.join` stays). One commit.

## WHERE / WHAT

Test files only; production code unchanged. The tests keep asserting the same
`TimeoutError` messages, so they stay red/green on the same production
behaviour — only their wall time drops.

### 1. `tests/llm/providers/langchain/test_langchain_streaming_agent.py`, class `TestAskLangchainStreamAgentTimeouts`

Follow the pattern of `test_generator_exit_sets_cancel` in the same class
(`cancel_evt: threading.Event | None = kwargs.get("cancel_event")  # type: ignore[assignment]`).
No shared helper — edit each fake in place.

- `test_no_progress_timeout_raises` — `_blocking_stream(**kwargs: object) -> AsyncIterator[dict[str, object]]`:
  ```
  cancel_evt = kwargs.get("cancel_event")
  while cancel_evt is None or not cancel_evt.is_set():
      await asyncio.sleep(0.01)
  return
  yield {}  # pragma: no cover  # pylint: disable=unreachable
  ```
  Keep `timeout=1` (the 1 s `q.get` wait is the timeout under test and stays).
- `test_overall_timeout_raises` — `_slow_stream(**kwargs: object)`:
  ```
  cancel_evt = kwargs.get("cancel_event")
  for i in range(20):
      await asyncio.sleep(0.2)
      if cancel_evt is not None and cancel_evt.is_set():
          return
      yield {"type": "text_delta", "text": f"chunk{i}"}
  ```
  Keep the real `_AGENT_OVERALL_TIMEOUT` patch of 0.5 s and `timeout=5`
  (do not switch to a 0 cap or a fake monotonic clock: `time.monotonic` is
  coarse on Windows).

### 2. `tests/llm/providers/langchain/test_langchain_streaming_timeout.py`, `test_text_stream_inactivity_timeout`

`_text._ask_text_stream` checks `time.time() - last_activity > timeout` only
when the next chunk arrives, so advancing a fake clock between chunks gives
the same outcome as sleeping.

- Fake clock: `clock = [0.0]`; `fake_time = MagicMock()`;
  `fake_time.time.side_effect = lambda: clock[0]`.
- Add `patch(f"{_TEXT}.time", fake_time)` to the existing `with` block
  (patch the module's `time` attribute, never global `time.time`).
- `_slow_stream`:
  ```
  yield _mock_chunk("first")
  clock[0] += 2  # exceeds timeout=1
  yield _mock_chunk("second")
  ```
  Drop the `# pragma: no cover` on the second yield (it now executes).
- Remove `import time` from the module. `test_text_stream_active_no_timeout`
  is unchanged.

## HOW

`unittest.mock.patch` / `MagicMock`, already imported in both files.

## DATA

Unchanged assertions: `TimeoutError` matching `"no response for"`,
`"overall timeout"`, and
`r"LLM inactivity timeout \(langchain\): no output for 1s\. Stream stalled\."`.

## Done when

- None of the three tests waits longer than its own configured timeout (the
  no-progress test's 1 s `q.get` wait stays; no 5 s join, no 2 s sleep).
- Project checks pass.
