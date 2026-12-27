# Step 6 — Part B: `tools/mlflow` opens the stream file of failed steps

## LLM prompt
Read `pr_info/steps/summary.md` (Part B) and this file. Step 5 is done
(`step_N_all_params.json` carries `stream_file`). Implement step 6 only,
test-first. One commit.

## WHERE
- `tools/mlflow/_mlflow_reader.py` — `_record`
- `tools/mlflow/inspect_mlflow_run.py` — `_print_step`
- `tools/mlflow/README.md` — "Failed steps"

## WHAT
In `_record(step, prompt, params, conv_file)`, the branch for a missing
conversation file also checks `params["stream_file"]` and reuses the existing
`_stream_file_source`.

In `inspect_mlflow_run._print_step`, return early on `conversation_error` only
when the step has no messages, so a failed step read from `stream_file` still
prints its tool trace:
`if (rec["conversation_error"] and not rec["messages"]) or args.prompt_only: return`.

## ALGORITHM
```
if not conv_file.is_file():
    record["conversation_error"] = CONVERSATION_MISSING
    path = params.get("stream_file")
    if isinstance(path, str) and path:
        status, messages = _stream_file_source({"stream_file": path}, False)
        record["sources"] = [status]
        if messages is not None: record["source"], record["messages"] = "stream_file", messages
    return record
```

## DATA
A failed step with `stream_file` gets `source == "stream_file"` and its
messages (or a `missing` status with the path when the file is gone). A failed
step without `stream_file` is unchanged: no sources, the single
`conversation artifact missing (step failed?)` line.

## Docs / docstrings
- `_mlflow_reader.py` module docstring: failed steps are read from
  `step_N_all_params.json`'s `stream_file`.
- `_print_step` docstring: a step without a readable conversation stops after
  the sources only when no messages were found.
- `README.md` "Failed steps": Claude steps on the `prompt_llm` path record
  `stream_file` from the start, so their stream is read even when the step
  failed or was killed; errors before the stream started and the streaming
  `prompt` command's MCP-unavailable case still leave nothing.

## TESTS
- `tests/tools/mlflow/test_mlflow_reader_sources.py`:
  - step with prompt and params `stream_file` pointing at a Claude NDJSON file,
    no conversation file → `source == "stream_file"`, messages read,
    `conversation_error` still set;
  - same with a path that does not exist → `stream_file: missing (<path>)` status;
  - no `stream_file` in params → no sources (current output).
- `tests/tools/mlflow/test_inspect_mlflow_run.py`: a failed step (prompt, params
  with `stream_file` pointing at a Claude NDJSON file, no conversation file)
  shows its tool calls and results; a failed step without `stream_file` still
  stops after the sources (existing `test_prompt_without_conversation`).
- `tests/tools/mlflow/test_source_mlflow_reader.py`: a failed step (params with
  `stream_file` pointing at a Claude NDJSON file whose `result` message has
  `permission_denials`, no conversation file, so `raw_response` is `{}`) →
  `extract_run_events` returns one event per denial from that `result` message.
- Integration tests: none.
