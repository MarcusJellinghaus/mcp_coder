# Step 3 — Part A: pair tool results by `tool_use_id`; output formats

## LLM prompt
Read `pr_info/steps/summary.md` (Part A) and this file. Step 1 is done (Claude
tool events carry `tool_use_id`). Implement step 3 only, test-first. One commit.

## WHERE
- `src/mcp_coder/llm/formatting/stream_renderer.py`
- `src/mcp_coder/llm/formatting/formatters.py`
- `src/mcp_coder/llm/formatting/render_actions.py` (comments only)
- `src/mcp_coder/icoder/ui/stream_view.py` (docstring / comment only)

## WHAT
```python
# stream_renderer.py
def _read_run_id(event: StreamEvent) -> str | None:
    run_id = event.get("tool_run_id") or event.get("tool_use_id")
    return str(run_id) if run_id else None

# formatters.py
def _tool_event_id(event: StreamEvent) -> str:
    """tool_use_id, else tool_run_id, else "" (the order trace_to_messages uses)."""
```
- `_normalize_event_to_ndjson`: `tool_use` block `"id": _tool_event_id(event)`;
  `tool_result` block `"tool_use_id": _tool_event_id(event)` and
  `"is_error": bool(event.get("is_error", False))`.
- `TextPrinter`: no code change (already prints `output` in full).
- `RenderedPrinter`: keep `cleanup_pending()` at `StreamDone`; replace the
  comment "Claude tool results never reach the stream" with: tools still pending
  at the end were interrupted and are not printed as cancelled.

## HOW
`ToolStart` / `ToolResult.tool_run_id` are filled from `_read_run_id`, and
`stream_view` pairs via `pop_pending_tool(..., action.tool_run_id, ...)`, so
iCoder pairs by Claude's id without code changes there.

## ALGORITHM
None beyond the one-line fallback above.

## DATA
ndjson `tool_use`: `{"type": "tool_use", "id": <id>, "name", "input"}`;
ndjson `tool_result`: `{"type": "tool_result", "tool_use_id": <id>, "content": str, "is_error": bool}`.

## Docstrings to update
- `pop_pending_tool`: name-FIFO fallback only for Copilot and logs recorded
  before ids existed; Claude now pairs by `tool_use_id`.
- `_read_run_id`, `_pair_pending`: mention the `tool_use_id` fallback.
- `render_actions.py` comments "None for id-less providers" → "None when the
  event carries no id (Copilot, old logs)".
- `stream_view.py`: `_cleanup_orphan_tools` docstring and the `_open_tool_units`
  comment (id, or name-FIFO only when the event carries none).

## TESTS
- `tests/llm/formatting/test_stream_renderer.py`: a result with `tool_use_id`
  and no name pairs with its start (duration set, not unpaired); two parallel
  calls of the same tool with results out of order each get their own duration
  / pairing; `ToolStart.tool_run_id` equals the `tool_use_id`.
- `tests/llm/formatting/test_formatters.py`: ndjson id from `tool_use_id`, else
  `tool_run_id`, else `""`; ndjson `is_error`; text printer prints a long
  Claude result in full; rendered printer still truncates it.
- `tests/icoder/test_app_pilot_content_units.py` (`textual_integration`, local
  only — run it): a Claude-shaped successful call (ids via `tool_use_id`, no
  `tool_run_id`) ends as done, not cancelled; parallel same-tool calls with
  results out of order pair by `tool_use_id`.
