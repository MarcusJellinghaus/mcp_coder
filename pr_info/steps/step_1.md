# Step 1 — Part A: Claude stream translator, `done` fields, assembler, duration metric

## LLM prompt
Read `pr_info/steps/summary.md` (Part A) and this file. Implement step 1 only,
test-first: write/adjust the tests listed below, then the code, until they pass.
One commit for this step.

## WHERE
- New: `src/mcp_coder/llm/providers/claude/claude_stream_translator.py`
- New: `tests/llm/providers/claude/test_claude_stream_translator.py`
- `src/mcp_coder/llm/providers/claude/claude_code_cli_streaming.py`
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py` (Returns docstring of `ask_claude_code_cli`)
- `src/mcp_coder/llm/types.py`
- `src/mcp_coder/llm/mlflow_metrics.py`, `src/mcp_coder/llm/mlflow_logger.py`
- `docs/configuration/mlflow-integration.md`

## WHAT
```python
# claude_stream_translator.py
class ClaudeEventTranslator:
    def __init__(self) -> None: ...            # self._tool_names: dict[str, str] = {}
    def translate(self, msg: StreamMessage) -> Iterator[StreamEvent]: ...

def tool_result_text(content: object) -> str: ...
def _done_event(msg: StreamMessage) -> StreamEvent: ...

# mlflow_metrics.py
def read_duration_ms(response_data: dict[str, Any]) -> float | None: ...  # add to __all__
```
- Remove `_map_stream_message_to_event` from `claude_code_cli_streaming.py`;
  move its `assistant` text / `tool_use` and `result` handling into the
  translator. Drop the `assistant` / `tool_result` branch.
- `ResponseAssembler`: new fields `_duration_ms: int | float | None`,
  `_permission_denials: list[object] | None`, filled in `_add_done`, emitted in
  `result()` as `raw_response["duration_ms"]` / `raw_response["permission_denials"]`.
- `MLflowLogger.log_conversation`: `duration_ms` metric from `read_duration_ms()`
  instead of `response_data["duration_ms"]`.
- `ConversationMetrics.extract_performance_metrics`: remove the duration block
  (`duration_seconds`, `duration_minutes`) and its docstring line.

## HOW
- Translator imports `StreamMessage` from `.claude_mcp_guard` and `StreamEvent`
  from `...types` (no cycle).
- In `ask_claude_code_cli_stream`: create `translator = ClaudeEventTranslator()`
  before the read loop; replace `yield from _map_stream_message_to_event(msg)`
  with `yield from translator.translate(msg)`.
- `types.py` stays standard-library only.

## ALGORITHM
```
translate(msg):
  assistant: for dict blocks: text -> text_delta (skip if is_api_error_message);
             tool_use -> remember id->name; yield tool_use_start{name, args=input, tool_use_id=id}
  user: if content is a list: for dict blocks of type tool_result:
             id = block.tool_use_id; yield tool_result{name=names.get(id,""),
             output=tool_result_text(block.content), is_error=bool(block.is_error), tool_use_id=id}
  result: yield _done_event(msg)   # today's keys + duration_ms; permission_denials only if key in msg
tool_result_text(c): None->""; str->c; list->"\n".join(text blocks' text, other dict blocks "[type]"); else str(c)
```

## DATA
- `tool_use_start`: `{"type", "name", "args", "tool_use_id"}`
- `tool_result`: `{"type", "name", "output": str, "is_error": bool, "tool_use_id"}`
- `done`: `{"type", "session_id", "usage", "cost_usd", "result", "duration_ms"}`
  plus `"permission_denials": list` when Claude sent the key.
- `raw_response` gains `duration_ms` (when numeric, not bool) and
  `permission_denials` (when a list was received, also `[]`).

## Docs / docstrings
- `StreamEvent` docstring: `tool_use_id` on both tool events (Claude's native
  id, pairs them); `done` carries `duration_ms` and optional `permission_denials`.
- Returns section of `ask_claude_code_cli`: add `tool_trace`, `duration_ms`,
  `permission_denials`, `system`.
- `mlflow-integration.md`: add `duration_ms` to the metrics list; replace
  "Claude's trace holds only `tool_use_start` until …" with: Claude's trace holds
  paired calls and results with `tool_use_id`. Add a note: full tool results are
  stored in MLflow unredacted (`events`, `tool_trace`, `step_N_tool_trace.json`);
  tool output can contain secrets; the same content also lands in the iCoder
  session log, `.mcp-coder/responses/` and `prompt --output-format json`.

## TESTS
- New `tests/llm/providers/claude/test_claude_stream_translator.py`:
  string content; list of text blocks; `tool_reference` and `image` blocks as
  markers; `is_error` missing → False and true → True; several results in one
  `user` message, each with its own name via id; result with unknown id → name
  `""`; `user` message with string content → no events; `tool_use_start`
  carries `tool_use_id`; API-error text skipped; `done` carries `duration_ms`,
  `permission_denials` when present (incl. `[]`), absent key when Claude omits it.
- `tests/llm/providers/claude/test_claude_cli_stream_parsing.py`: switch from
  `_map_stream_message_to_event` to `ClaudeEventTranslator().translate`; move the
  `TestMapStreamMessageIsError` cases to `user` messages.
- `tests/llm/providers/claude/test_claude_code_cli_streaming.py`: the
  `assistant` / `tool_result` test becomes an `assistant` `tool_use` plus a
  `user` `tool_result`; assert paired id and name.
- `tests/llm/test_types.py`: assembler stores `duration_ms`, `permission_denials`
  (also `[]`), omits them when absent; `tool_trace` holds both events with ids.
- `tests/llm/test_mlflow_metrics.py`: `read_duration_ms`; no `duration_seconds` /
  `duration_minutes`.
- `tests/llm/test_mlflow_logger.py`, `tests/llm/test_mlflow_logger_sessions.py`:
  move `duration_ms` from the top level into `raw_response`.
- Integration tests: none.
