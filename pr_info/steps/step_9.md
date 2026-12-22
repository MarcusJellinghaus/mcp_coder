# Step 9 — Finish `run_agent_stream`: two builders for the `done` event

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md` only.
> Extract the two `done` builders from `run_agent_stream`: one for a turn that stored
> nothing, one that stores the history. Remove the `noqa: C901` on `run_agent_stream`
> if step 6 did not. Behaviour unchanged. One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/agent.py`

## WHAT

```python
def _done_without_history(
    session_id: str, translator: EventTranslator, cancelled: bool
) -> StreamEvent:
    """Build ``done`` for a turn with no final message list; store nothing."""

def _done_with_history(session_id: str, translator: EventTranslator) -> StreamEvent:
    """Store the turn's final message list and build ``done`` from it."""
```

## HOW

- `_done_without_history` holds today's `if final_messages is None:` block: the
  "No terminal graph event matched the root run_id" warning (only when
  `not translator.terminal_seen and not cancelled`), the lazy import of
  `langchain_history_exists`, the `done` dict with `messages: []`,
  `result: translator.text` and `stats: {"usage": translator.usage}`, and `session_id`
  only when a history file exists. All comments move with the code.
- `_done_with_history` holds the rest: `serialize_messages`, the lazy import of
  `store_langchain_history` (tests patch it in `session_storage`), `_summarize_messages`
  and the `done` dict with `stats: {**stats, "usage": translator.usage}`.
- The end of `run_agent_stream`:
  ```python
  if translator.final_messages is None:
      cancelled = cancel_event is not None and cancel_event.is_set()
      yield _done_without_history(session_id, translator, cancelled)
      return
  yield _done_with_history(session_id, translator)
  ```

## ALGORITHM

None beyond moving the code.

## DATA

Both return the same `done` dict shapes as today.

## TESTS

- No new tests; the `done` branches are covered by `test_langchain_agent_stream_history.py`,
  `test_langchain_agent_streaming.py` (incl. the step 6 test) and `test_langchain_agent_run.py`.
  They stay unchanged and must pass.
- Slow or integration tests: none.

## Done when

`run_agent_stream` has no `noqa: C901` and passes C901 at 15.
