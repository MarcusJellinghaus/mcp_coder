# Step 1: Step start/end/status in `step_N_all_params.json`

## LLM prompt

Read `pr_info/steps/summary.md` (design changes 1–3) and this file. Implement
step 1 only, test-first: write/adjust the tests listed below, then change the code
until they pass. One commit for the step.

## WHERE

- `src/mcp_coder/llm/mlflow_logger.py` — `step_params`
- `src/mcp_coder/llm/mlflow_conversation_logger.py` — `utc_timestamp`, `mlflow_conversation`
- `src/mcp_coder/cli/commands/prompt.py` — streaming branch of `execute_prompt`
- `docs/configuration/mlflow-integration.md` — "Parameters" section
- Tests: `tests/llm/test_mlflow_step_params.py`,
  `tests/llm/test_mlflow_conversation_logger.py`,
  `tests/cli/commands/test_prompt_streaming.py`

## WHAT

```python
# mlflow_conversation_logger.py  (add to __all__)
def utc_timestamp() -> str:
    """Current time, aware UTC, ISO 8601 (e.g. 2026-12-13T09:00:00.123456+00:00)."""
    return datetime.now(timezone.utc).isoformat()
```

`step_params(prompt, metadata, provider)` — signature unchanged; append after
`"prompt_length"`:

```python
"started_at": metadata.get("started_at"),
"ended_at": metadata.get("ended_at"),
"status": metadata.get("status"),
```

Update its docstring's metadata key list.

## HOW

- `mlflow_conversation` calls `utc_timestamp()` via the module global (tests patch
  `mcp_coder.llm.mlflow_conversation_logger.utc_timestamp`).
- `prompt.py`: `from ...llm.mlflow_conversation_logger import mlflow_conversation, utc_timestamp`;
  `started_at = utc_timestamp()` immediately before `for event in prompt_llm_stream(...)`;
  add `"started_at": started_at` to the `metadata` dict passed to `mlflow_conversation`.
- No new imports in `mlflow_logger.py`.

## ALGORITHM (`mlflow_conversation`, enabled path)

```
metadata = {**(metadata or {})}; setdefault("workflow", ...); if "started_at" not in metadata: metadata["started_at"] = utc_timestamp()
... start_run; step = current_step(); log prompt artifact
def write_params(): log_artifact(json.dumps(step_params(prompt, metadata, provider), ...), f"step_{step}_all_params.json")
write_params()                                   # phase 1
finally: ended_at = utc_timestamp()              # first statement
  try: metadata["ended_at"] = ended_at; status = finished | failed | killed (by branch); metadata["status"] = status
       success: unchanged (stream_file_url, log_conversation, tool_trace, end_run FINISHED)
       else: write_params(); failed -> log_error_metrics + end_run FAILED; killed -> end_run KILLED
```

Never call `current_step()` in phase 2; the closure uses the phase-1 `step`.

## DATA

`step_N_all_params.json` key order: `model, provider, working_directory,
branch_name, workflow, step_name, stream_file_url, prompt_length, started_at,
ended_at, status`. Phase 1: `ended_at`/`status` are `null`. Phase 2: `status` is
`"finished" | "failed" | "killed"`.

## Tests (write first)

`test_mlflow_step_params.py`
- `test_all_keys_in_order`: metadata with the three keys; new keys in order and values.
- `test_missing_metadata_defaults`: the three keys are `None` when missing.

`test_mlflow_conversation_logger.py`
- Replace `_phase1_params` with `_params_writes(mock_logger) -> list[dict]` (all
  parsed `step_0_all_params.json` writes, in order); existing callers use `[0]`.
- Happy-path exact metadata (`log_conversation.assert_called_once_with`): add
  `started_at`, `ended_at`, `status: "finished"` (patch `utc_timestamp` with
  `side_effect=["T0", "T1"]` → `"T0"`, `"T1"`).
- `test_failed_step_keeps_phase1_params`: two writes; `[0]` keeps workflow/step_name
  with `status None`; `[-1]` has `status "failed"`, `ended_at "T1"`, same workflow/step_name.
- New: phase-1 write has `started_at "T0"`, `ended_at None`, `status None`.
- New: failed rewrite happens before `log_error_metrics` (order in
  `mock_logger.mock_calls`) and uses the phase-1 step even when
  `current_step.side_effect = [0, 5]` (file name stays `step_0_...`).
- New: killed path rewrites with `status "killed"` and `ended_at "T1"`.
- New: caller's `started_at` in metadata wins (only one `utc_timestamp` call, for `ended_at`).
- New: `utc_timestamp()` parses with `datetime.fromisoformat` and has `utcoffset() == timedelta(0)`.

`test_prompt_streaming.py` (class `TestStreamingMlflowLogging`)
- New: patch `mcp_coder.cli.commands.prompt.utc_timestamp` with a side effect that
  appends `"started_at"` to a shared list and returns `"T0"`; the patched stream is a
  generator that appends `"stream"` before its first yield. Assert the list starts
  `["started_at", "stream"]` and `mock_mlflow.call_args[0][3]["started_at"] == "T0"`.

Tests never assert elapsed time.

## Docs

`mlflow-integration.md` "Parameters": list `started_at`, `ended_at` (aware UTC ISO 8601)
and `status` (`finished`/`failed`/`killed`, mirrors the run end status); the file is
written before the call (with `started_at` only) and rewritten in every outcome
that reaches phase 2; a hard kill leaves `started_at` only; a `prompt`-command
streaming run whose stream had an `error` event logs `finished`.
