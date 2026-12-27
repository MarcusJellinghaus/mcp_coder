# Summary — #1538: Claude stream mapper: tool results, ids, denials, duration; stream_file for failed steps

Two independent parts, each with its own steps and commits:

- **Part A (steps 1–4):** Claude tool results and ids reach MLflow and iCoder;
  `permission_denials` and `duration_ms` reach MLflow.
- **Part B (steps 5–6):** every Claude step on the `prompt_llm` path records the
  path of its stream file in `step_N_all_params.json`, failed and killed steps
  included, and `tools/mlflow` opens that file for failed steps.

## Architectural / design changes

### Part A

1. **New stateful Claude translator** (`providers/claude/claude_stream_translator.py`,
   class `ClaudeEventTranslator`), modelled on langchain's `EventTranslator`.
   It replaces `_map_stream_message_to_event` (removed). One instance per stream;
   the stream loop calls `yield from translator.translate(msg)`, so the baselined
   `ask_claude_code_cli_stream` does not grow.
   - `assistant` → `text_delta` (API-error text still skipped) and
     `tool_use_start` with a new `tool_use_id`; it remembers id → tool name.
   - `user` with list content → one `tool_result` per `tool_result` block:
     `tool_use_id`, the remembered `name`, plain-text `output`, `is_error`
     (False when absent). `user` messages with string content (the replayed
     prompt) yield nothing.
   - `result` → `done`, now also carrying `duration_ms` and, whenever Claude
     sends the key, `permission_denials` (also when empty).
   - The old `assistant` / `tool_result` branch is dropped: Claude never sends it.
2. **Plain-text results** (`tool_result_text`): string as is; list → text blocks
   joined by `\n`, other blocks as `[<type>]` (e.g. `[image]`, `[tool_reference]`),
   so no base64 is stored. Results are stored in full and not redacted
   (documented).
3. **`ResponseAssembler`** takes `duration_ms` and `permission_denials` from `done`
   into `raw_response` (like `cost_usd`). `permission_denials` absent = not
   recorded; `[]` = none.
4. **Duration metric:** `read_duration_ms()` next to `read_cost()` reads
   `raw_response["duration_ms"]`; it is the only duration metric. The dead
   top-level `response_data["duration_ms"]` reads and `duration_seconds` /
   `duration_minutes` are removed.
5. **Pairing by id in the renderer:** `_read_run_id` falls back to `tool_use_id`.
   `ToolStart` / `ToolResult.tool_run_id` then carry Claude's id, so the
   renderer and iCoder (`stream_view`) pair by id with no further code change.
   Name-FIFO remains only for Copilot and old logs.
6. **Output formats:** `ndjson` fills `tool_use.id` / `tool_result.tool_use_id`
   (`tool_use_id`, else `tool_run_id`, else `""`) and `is_error`; `text` already
   prints results in full; `rendered` keeps its truncation.
7. **`tools/mlflow` denials:** `StepRecord` gains `raw_response`. The headless
   source uses `raw_response["permission_denials"]` when the key is present,
   otherwise the `result` message as today; the init message falls back to
   `init_message(raw_response["system"])`, so tool_trace-only steps classify
   correctly. Denials are never taken from `tool_trace`.

### Part B

1. **`stream_file` step param:** `step_params` gains `stream_file` (next to
   `stream_file_url`).
2. **Callback route:** `mlflow_conversation` yields an `on_stream_file(path)`
   callable in its dict (a no-op lambda when MLflow is disabled). It sets
   `metadata["stream_file"]` and calls the existing `write_params()` closure
   (phase-1 step), never raising. `prompt_llm` passes it to
   `ask_claude_code_cli(on_stream_file=...)`, which calls it when the
   `stream_file` event (the first event) arrives — so the path is on disk while
   the step runs and survives a hard kill.
3. **`stream_file_url` computed once:** phase 2 fills `metadata["stream_file"]`
   from `raw_response` if the callback never ran (covers the `prompt` command),
   then sets `metadata["stream_file_url"] = _archived_stream_url(metadata.get("stream_file"))`
   before the status branches. `_archived_stream_url` now takes a path.
4. **Reader:** when a step has no conversation file but its params have
   `stream_file`, `_record` reads it through the existing `_stream_file_source`.
   `inspect_mlflow_run._print_step` stops early on `conversation_error` only
   when the step has no messages, so such a step still prints its tool trace.

## Files created or modified

### Created
- `src/mcp_coder/llm/providers/claude/claude_stream_translator.py` (step 1)
- `tests/llm/providers/claude/test_claude_stream_translator.py` (step 1)

### Modified — Part A
- `src/mcp_coder/llm/providers/claude/claude_code_cli_streaming.py` (1)
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py` — Returns docstring (1)
- `src/mcp_coder/llm/types.py` — `StreamEvent` docstring, `ResponseAssembler` (1)
- `docs/configuration/mlflow-integration.md` (1, 2)
- `src/mcp_coder/llm/mlflow_metrics.py` (2)
- `src/mcp_coder/llm/mlflow_logger.py` — `log_conversation` (2)
- `src/mcp_coder/llm/formatting/stream_renderer.py` (3)
- `src/mcp_coder/llm/formatting/render_actions.py` — comments (3)
- `src/mcp_coder/llm/formatting/formatters.py` (3)
- `src/mcp_coder/icoder/ui/stream_view.py` — docstring / comment only (3)
- `tools/mlflow/_mlflow_reader.py`, `tools/mlflow/_source_mlflow.py`,
  `tools/mlflow/_mlflow_trace.py` (docstring), `tools/mlflow/README.md` (4)

### Modified — Part B
- `src/mcp_coder/llm/mlflow_logger.py` — `step_params` (5)
- `src/mcp_coder/llm/mlflow_conversation_logger.py` (5)
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py` — `on_stream_file` (5)
- `src/mcp_coder/llm/interface.py` (5)
- `docs/configuration/mlflow-integration.md` (5)
- `tools/mlflow/_mlflow_reader.py`, `tools/mlflow/inspect_mlflow_run.py`,
  `tools/mlflow/README.md` (6)

### Tests changed (by step)
- 1: `tests/llm/providers/claude/test_claude_cli_stream_parsing.py`,
  `tests/llm/providers/claude/test_claude_code_cli_streaming.py`,
  `tests/llm/test_types.py`, `tests/icoder/test_app_core_token_usage.py`
- 2: `tests/llm/test_mlflow_metrics.py`, `tests/llm/test_mlflow_logger.py`,
  `tests/llm/test_mlflow_logger_sessions.py`
- 3: `tests/llm/formatting/test_stream_renderer.py`,
  `tests/llm/formatting/test_formatters.py`,
  `tests/icoder/test_app_pilot_content_units.py` (`textual_integration`)
- 4: `tests/tools/mlflow/test_source_mlflow_reader.py`,
  `tests/tools/mlflow/test_mlflow_reader_sources.py`
- 5: `tests/llm/test_mlflow_step_params.py`, `tests/llm/test_mlflow_conversation_logger.py`,
  `tests/llm/test_mlflow_run_tags.py`, `tests/llm/test_interface_mlflow.py`,
  `tests/llm/test_interface.py`, `tests/llm/test_interface_logs_dir.py`,
  `tests/llm/test_interface_prompt_llm.py`, `tests/llm/test_interface_system_prompts.py`,
  `tests/llm/providers/claude/test_claude_code_cli.py`
- 6: `tests/tools/mlflow/test_mlflow_reader_sources.py`,
  `tests/tools/mlflow/test_inspect_mlflow_run.py`,
  `tests/tools/mlflow/test_source_mlflow_reader.py`

## Constraints to keep in mind
- `llm/types.py` stays standard-library only (`langchain_model_layer` contract).
- `RenderedPrinter` still discards pending tools at `done` (interrupted calls exist).
- Old iCoder logs (no ids, no results) still replay as cancelled — accepted.
- `write_params()` must keep using the phase-1 step: `log_error_metrics` advances
  the step counter.
- Out of scope: #1097, #1362, #1539, Copilot mapping, `prompt` command logging
  failed streams as `finished`.
