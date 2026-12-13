# Summary: MLflow step start/end times and tool event timestamps (#1827)

## Goal

MLflow records, per step, when the step started and ended and how it ended, and
puts a timestamp on each streamed tool event. The reader tools show these times
in local time; old runs without them still read and show `unknown`.

## Architectural / design changes

1. **Step times are step metadata, not a new mechanism.**
   `step_params` (the single builder of `step_N_all_params.json`) gains three keys
   after `prompt_length`: `started_at`, `ended_at`, `status`. Values come from the
   metadata dict, the same way `stream_file_url` does; the signature is unchanged.
   Times are aware UTC, ISO 8601 (`datetime.now(timezone.utc).isoformat()`),
   produced by one helper `utc_timestamp()` in `llm/mlflow_conversation_logger.py`.

2. **`mlflow_conversation` owns the step boundaries.**
   - Phase 1: `if "started_at" not in metadata: metadata["started_at"] = utc_timestamp()`
     before `start_run` (`utc_timestamp()` runs only when the caller passed none), so the phase-1 params file already carries `started_at`
     (a hard kill leaves exactly that).
   - Phase 2: the first statement of `finally` is `ended_at = utc_timestamp()`.
     `status` mirrors the MLflow end status of the branch: `finished` / `failed` /
     `killed`.
   - The phase-1 params write becomes a local `write_params()` closure. Success
     keeps today's rewrite via `log_conversation`; failed and killed call
     `write_params()` (phase-1 `prompt`, `provider`, `step`, updated metadata)
     **before** `log_error_metrics` (which advances the step) / `end_run`.
   - Consequence (documented): a `prompt`-command streaming run whose stream had an
     `error` event still has `response_data`, so it logs `finished`.

3. **Callers that stream before logging pass their own start.**
   The `prompt` command's streaming formats consume the whole stream before
   entering `mlflow_conversation`; they record `started_at` before the loop and pass
   it in metadata; `mlflow_conversation` keeps it (the conditional above).

4. **Tool events are stamped in `ResponseAssembler.add`, on a copy.**
   Only `tool_use_start` / `tool_result`: one shallow copy per event, `ts` set with
   `setdefault` (an existing `ts` is never overwritten), and that same copy goes to
   both `events` and `tool_trace`. The caller's dict is untouched, so live
   consumers and iCoder's session JSONL get no `ts`. `llm/types.py` stays
   standard-library only (it inlines the UTC call, it does not import the helper).
   Paths that bypass the assembler (Copilot blocking, langchain blocking) get no
   event times — documented as out of scope.

5. **Readers.**
   - `_mlflow_reader.StepRecord` gains `tool_trace` (raw `raw_response["tool_trace"]`
     dicts), because the message source prefers `stream_file`, which has no `ts`.
   - `_mlflow_trace.tool_timings(trace)` — pure: one row per tool call with its `ts`
     and a duration only where a stamped `tool_result` pairs with its call (reusing
     `_pop_open`, i.e. the same pairing as `trace_to_messages`). No gap estimate.
   - `inspect_mlflow_run.py` prints a `Time:` line per step and a `Tool times:` block.
   - `workflow_timing/_sources.mlflow_steps` exposes the three fields;
     `logging_coverage.py` reports the share of steps with times.
   - Readers never compare the new aware UTC values with the existing naive local
     times (`LLMResponseDict.timestamp`, `conversation.timestamp` tag).

Constraints kept: logging stays best effort; `mlflow_logger` imports nothing new;
`stream_renderer` reads named keys only, so `ts` does not change rendered output.

## Files

### Modified
- `src/mcp_coder/llm/mlflow_logger.py` — `step_params` keys
- `src/mcp_coder/llm/mlflow_conversation_logger.py` — `utc_timestamp`, phase 1/2 times, failed/killed rewrite
- `src/mcp_coder/cli/commands/prompt.py` — `started_at` for streaming formats
- `src/mcp_coder/llm/types.py` — `ResponseAssembler.add` stamping, `StreamEvent` docstring
- `docs/configuration/mlflow-integration.md` — new params keys, `ts` on tool events, scope notes
- `tools/mlflow/_mlflow_reader.py` — `StepRecord.tool_trace`
- `tools/mlflow/_mlflow_trace.py` — `tool_timings`
- `tools/mlflow/inspect_mlflow_run.py` — `Time:` line, `Tool times:` block
- `tools/mlflow/README.md` — timing paragraph
- `tools/workflow_timing/_sources.py` — `mlflow_steps` fields
- `tools/workflow_timing/logging_coverage.py` — `step times set`
- `tools/workflow_timing/README.md` — MLflow as a timing source
- `tests/llm/test_mlflow_step_params.py`
- `tests/llm/test_mlflow_conversation_logger.py`
- `tests/cli/commands/test_prompt_streaming.py`
- `tests/llm/test_types.py` — `"ts": ANY` in two exact `tool_trace` asserts
- `tests/tools/mlflow/mlflow_fixtures.py` — optional `params` for `write_step`
- `tests/tools/mlflow/test_mlflow_trace.py`
- `tests/tools/mlflow/test_mlflow_reader.py`
- `tests/tools/mlflow/test_inspect_mlflow_run.py`
- `tests/tools/workflow_timing/test_logging_coverage.py`

### Created
- `tests/llm/test_types_tool_event_times.py` — assembler stamping tests

## Steps

1. Step start/end/status in `mlflow_conversation` + `prompt` command `started_at`.
2. `ts` on tool events in `ResponseAssembler`.
3. `inspect_mlflow_run.py`: step times and tool times.
4. `workflow_timing`: expose step times and report coverage.
