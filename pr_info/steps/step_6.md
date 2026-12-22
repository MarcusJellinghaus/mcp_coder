# Step 6 — `EventTranslator` in its own module

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` only.
> First add the test for a final graph event without `messages` and run it against the
> unchanged code. Then move the langgraph event translation out of `run_agent_stream`
> into `EventTranslator` in `_agent_events.py`, with its unit tests. Register the new
> module in `.importlinter` and `docs/architecture/architecture.md`. One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_agent_events.py` (new)
- `src/mcp_coder/llm/providers/langchain/agent.py` — `run_agent_stream` loop
- `tests/llm/providers/langchain/test_agent_events.py` (new)
- `tests/llm/providers/langchain/test_langchain_agent_streaming.py` — coverage test
- `.importlinter` — `langchain_model_layer` `forbidden_modules`
- `docs/architecture/architecture.md` — langchain package module list

## WHAT

```python
class EventTranslator:
    """Translate langgraph ``astream_events`` v2 events into ``StreamEvent``s."""

    def __init__(self) -> None:
        self.text: str = ""                       # accumulated streamed text
        self.usage: UsageInfo = {}                # summed on_chat_model_end usage
        self.final_messages: list[Any] | None = None
        self.terminal_seen: bool = False          # root on_chain_end seen
        self._root_run_id: str | None = None

    def translate(self, event: dict[str, Any]) -> Iterator[StreamEvent]: ...
    def _text_deltas(self, event) -> Iterator[StreamEvent]: ...
    def _add_usage(self, event) -> None: ...
    def _chain_end(self, event) -> None: ...

def _tool_start(event: dict[str, Any]) -> StreamEvent: ...
def _tool_result(event: dict[str, Any]) -> StreamEvent: ...
def _tool_result_text(output: Any) -> str: ...   # structured_content first, blocks joined with "\n"
```

## HOW

- The bodies of today's `elif event_kind == ...` branches move unchanged, together with
  their comments (root `run_id` matching, `is_error` from `status == "error"`, the
  accumulated-text fallback comment). The warning
  `"Terminal graph event carried no 'messages'; history not stored"` moves with
  `_chain_end` and uses the new module's `logger`.
- `on_chain_start`: set `_root_run_id` only while it is `None` (first event wins).
- `translate` is a generator, so translation stays lazy: if a later block fails, the
  earlier text has already been sent.
- `run_agent_stream` loop (inside the existing `try`, so a malformed event yields
  `error` and then raises):
  ```python
  translator = EventTranslator()
  async for event in agent.astream_events(...):
      if cancel_event and cancel_event.is_set():
          break                                     # cancel check before raw_line
      yield {"type": "raw_line", "line": json.dumps(event, default=str)}
      for out in translator.translate(event):       # async gen: no `yield from`
          yield out
  ```
  The code after the loop reads `translator.final_messages`, `translator.terminal_seen`,
  `translator.text` and `translator.usage` instead of the old locals.
- `agent.py` no longer needs `_extract_usage`, `_sum_usage` or `UsageInfo`; move those
  imports to `_agent_events.py`.
- `.importlinter`: add `mcp_coder.llm.providers.langchain._agent_events` to the
  `forbidden_modules` of `[importlinter:contract:langchain_model_layer]`.
- `docs/architecture/architecture.md`, the line "The rest of the package (...) is
  mcp_coder glue": add `_text`, `_agent_mode`, `_entry` and `_agent_events`.
- C901: remove the `noqa` on `run_agent_stream` and check it. If it is at 15 or below,
  it stays removed in this commit; otherwise put it back (step 9 removes it).

## ALGORITHM (translate)

```
kind = event.get("event", "")
on_chat_model_stream -> yield from self._text_deltas(event)
on_tool_start        -> yield _tool_start(event)
on_tool_end          -> yield _tool_result(event)
on_chat_model_end    -> self._add_usage(event)
on_chain_start       -> remember first run_id as root
on_chain_end with root run_id -> self._chain_end(event)
```

## DATA

The yielded events are exactly today's `text_delta`, `tool_use_start` and `tool_result`
dicts (same keys and values).

## TESTS

- `tests/llm/providers/langchain/test_langchain_agent_streaming.py`, **first, against
  the unchanged code**: a stream whose root `on_chain_end` output has no `messages` →
  the warning is logged, history is not stored, and `done` has `stats == {"usage": ...}`.
  If it fails against the unchanged code, write one line to `pr_info/.blocked.txt` and
  stop.
- `tests/llm/providers/langchain/test_agent_events.py` (new), plain dict events, no
  langgraph needed:
  - text chunk (str, block list, mixed list) → `text_delta`s and `translator.text`
  - `on_tool_start` / `on_tool_end` → the event dicts, incl. `is_error`, `tool_run_id`,
    `tool_call_id` fallback to `run_id`, `structured_content` first
  - usage summed over two `on_chat_model_end` events
  - root `on_chain_end` with `messages` → `final_messages`, `terminal_seen`
  - `on_chain_end` of a child `run_id` → ignored
  - root `on_chain_end` without `messages` → `terminal_seen` True, `final_messages` None
  - `translate` is lazy: the chunk content is a content iterable that raises after
    yielding its first item (a `list` subclass whose `__iter__` yields
    `{"type": "text", "text": "a"}` and then raises `RuntimeError`, so `text_parts`
    accepts it). Consume `translate` item by item; assert the first `text_delta`
    (`"a"`) was produced before the `RuntimeError` is raised.
- The end-to-end tests (`test_approval_*`, `test_langchain_agent_stream_history.py`,
  `test_langchain_agent_streaming*.py`) stay unchanged and must pass.
- Slow or integration tests: none.

## Done when

`run_agent_stream` has no event-kind branches, and the new module passes the import
contracts.
