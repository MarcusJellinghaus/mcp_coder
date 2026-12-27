# Step 5 — Part B: record `stream_file` in step params from the first event

## LLM prompt
Read `pr_info/steps/summary.md` (Part B) and this file. Implement step 5 only,
test-first. One commit.

## WHERE
- `src/mcp_coder/llm/mlflow_logger.py` — `step_params`
- `src/mcp_coder/llm/mlflow_conversation_logger.py`
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py` — `ask_claude_code_cli`
- `src/mcp_coder/llm/interface.py` — `prompt_llm` Claude branch
- `docs/configuration/mlflow-integration.md`

## WHAT
```python
# mlflow_logger.py
def step_params(prompt, metadata, provider) -> dict[str, Any]:
    # new key "stream_file": metadata.get("stream_file"), placed before "stream_file_url"

# mlflow_conversation_logger.py
def _archived_stream_url(stream_file: str | None) -> str | None: ...  # takes a path now

# claude_code_cli.py
def ask_claude_code_cli(..., bash_grants=None,
                        on_stream_file: Callable[[str], None] | None = None) -> LLMResponseDict
```
- `mlflow_conversation` yields `{"response_data": None, "error": None,
  "on_stream_file": <callable>}` in both branches; disabled branch:
  `lambda _path: None`.
- `prompt_llm` passes `on_stream_file=mlflow_ctx["on_stream_file"]` to
  `ask_claude_code_cli` (Claude branch only).

## HOW
- `on_stream_file` is a closure inside `mlflow_conversation`, defined after
  `write_params()`, reusing it (same phase-1 `step`).
- `ask_claude_code_cli` calls `on_stream_file(path)` in the existing
  `event_type == "stream_file"` branch, before any later event. Errors before
  the first event (MCP config, settings, CLI not found) never call it →
  `stream_file` stays null.

## ALGORITHM
```
def on_stream_file(path):
    try: metadata["stream_file"] = path; write_params()
    except Exception: logger.warning("Recording the stream file failed", exc_info=True)
phase 2 (inside the existing try):
    if status == "finished" and raw_response has a non-empty str stream_file:
        metadata.setdefault("stream_file", it)        # prompt command path
    metadata["stream_file_url"] = _archived_stream_url(metadata.get("stream_file"))
    ...existing finished / failed / killed branches (remove the old url line)
```

## DATA
`step_N_all_params.json` keys: `model, provider, working_directory, branch_name,
workflow, step_name, stream_file, stream_file_url, prompt_length, started_at,
ended_at, status`. The conversation `metadata` dict gains `stream_file`.

## Docs / docstrings
- `step_params` docstring: lists `stream_file`.
- `ask_claude_code_cli` Args: `on_stream_file`.
- `mlflow-integration.md`: `stream_file` — local path of the NDJSON stream,
  written as soon as it is known (so present for failed and hard-killed Claude
  steps on the `prompt_llm` path); `null` for errors before the stream starts and
  for providers without one. `stream_file_url` is filled for failed steps too; a
  hard kill may leave it `null`.

## TESTS
- `tests/llm/test_mlflow_step_params.py`: key order with `stream_file`.
- `tests/llm/test_mlflow_conversation_logger.py`:
  - calling `ctx["on_stream_file"]("<path>")` inside the `with` block rewrites
    `step_0_all_params.json` with `stream_file` while the step still runs;
  - parametrized over `LLMTimeoutError`, `CalledProcessError`, `LLMAuthError`,
    `McpServersUnavailableError` (callback called, then raised): final params
    have `stream_file`, and `stream_file_url` when `BUILD_URL` / `WORKSPACE` are
    set and the file lies under `WORKSPACE`;
  - a failure without a callback call leaves `stream_file` null;
  - success: `stream_file` from `raw_response` when no callback ran;
  - a callback whose write fails does not raise;
  - disabled MLflow: yielded dict has a callable `on_stream_file`;
  - update the whole-metadata-dict assertion.
- `tests/llm/test_mlflow_run_tags.py`: `_archived_stream_url` gets a path.
- `tests/llm/providers/claude/test_claude_code_cli.py`: parametrized over the error
  reasons `inactivity_timeout`, `nonzero_exit`, `result_error`, `auth` and the
  MCP-unavailable raise — `on_stream_file` is called with the path before the
  exception; not called when the generator raises before the first event.
- `tests/llm/test_interface_prompt_llm.py`: `prompt_llm` passes the context's
  callback to `ask_claude_code_cli`.
- `tests/llm/test_interface.py`, `tests/llm/test_interface_logs_dir.py`,
  `tests/llm/test_interface_system_prompts.py`, `tests/llm/test_interface_prompt_llm.py`:
  add `on_stream_file=ANY` to exact-call assertions.
- `tests/llm/test_interface_mlflow.py`: add `"on_stream_file"` to the mocked
  context dicts.
- Integration tests: none.
