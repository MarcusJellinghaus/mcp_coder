# Step 3 — Part A: `tools/mlflow` reads denials from `raw_response`

## LLM prompt
Read `pr_info/steps/summary.md` (Part A) and this file. Steps 1–2 are done
(`raw_response` carries `permission_denials`). Implement step 3 only,
test-first. One commit.

## WHERE
- `tools/mlflow/_mlflow_reader.py`
- `tools/mlflow/_source_mlflow.py`
- `tools/mlflow/_mlflow_trace.py` (module docstring only)
- `tools/mlflow/README.md`

## WHAT
- `StepRecord` gains `raw_response: dict[str, Any]` (`{}` when the conversation
  is missing/unreadable or `raw_response` is not a dict); set in `_record`.
- `_source_mlflow.extract_run_events`: drop `_DENIAL_SOURCES` and the source
  filter; take denials and init as below. Import `init_message` from
  `_mlflow_trace` (same `# type: ignore[import-not-found]` style as the others).

## ALGORITHM
```
raw = rec["raw_response"]
idx = index_step(rec["messages"])
init = idx["init"] or init_message(raw.get("system")) or {}
result = idx["result"]
denials = raw["permission_denials"] if "permission_denials" in raw else result.get("permission_denials")
if not denials: continue          # never read from tool_trace
```

## DATA
Event dicts unchanged. Steps whose only source is `tool_trace` now yield
denial events when `raw_response` has the key, with `was_available` /
`mcp_servers` from the synthesised init (so `analyze_permission_events.py`
reports `allowlist_gap`, not `not_connected`).

## Docs / docstrings
- `_source_mlflow.py` module docstring: denials come from
  `raw_response["permission_denials"]` when present, else from the `result`
  message (`messages` / `stream_file`); init falls back to `raw_response["system"]`.
- `_mlflow_reader.py` module docstring: mention `raw_response` on `StepRecord`.
- `_mlflow_trace.py` module docstring: Claude traces now carry `tool_use_id`
  on both events.
- `README.md`: the denials source rule above.

## TESTS
- `tests/tools/mlflow/test_source_mlflow_reader.py`:
  - tool_trace-only step with `raw_response["permission_denials"]` → events,
    with `was_available` / `mcp_servers` from `raw_response["system"]`;
  - tool_trace-only step without the key → no events (replaces
    `test_tool_trace_only_yields_no_events`);
  - key present and empty → no events even if the stream `result` has denials;
  - existing stream_file / messages tests still pass (key absent → `result` message).
- `tests/tools/mlflow/test_mlflow_reader_sources.py`: `StepRecord["raw_response"]`
  is the logged dict, `{}` for a missing conversation.
- Integration tests: none.
