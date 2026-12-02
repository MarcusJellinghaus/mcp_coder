# Summary — #1447 tools/mlflow: silent-empty results for tool calls, token usage, cost and run lookup

## Problem

- The `tools/mlflow/` scripts read `raw_response["messages"]`. Claude runs logged since #1014 don't have that key: their `raw_response` is the `ResponseAssembler` shape `{events, stream_file, system, usage, tool_trace, error}`. The scripts therefore print "nothing" for data that exists.
- `src/` reads token usage from `raw_response["session_info"]["usage"]`, which no provider writes, and cost from the top-level `response_data["cost_usd"]`, which `LLMResponseDict` never has. The result: false-zero token metrics and no cost metric.

## Architectural / design changes

### 1. One shared reader for the tools (two modules)

```
tools/mlflow/_mlflow_reader.py   DB path, artifact URI -> dir, run lookup by prefix,
                                 step enumeration, NDJSON parser, source order,
                                 step record, source-status output helpers
tools/mlflow/_mlflow_trace.py    shape detection, tool_trace parsing, pairing,
                                 synthesis of Claude-style messages (no I/O)
```

- **One data representation.** For every step, the reader returns a Claude-style message list, whichever source it came from:
  1. `raw_response.messages` (Claude shape) — pre-#1014 runs
  2. the NDJSON at `raw_response.stream_file` (Claude shape), with a system init message synthesised from `raw_response["system"]` when the file has none
  3. `raw_response.tool_trace`, turned into `assistant` `tool_use` / `user` `tool_result` messages
- **Scripts only swap their loaders.** Their existing message-walking code (`index_step`, `print_tool_trace`, `extract_searchable_text`, `extract_pairs`) keeps reading `type`, `message.content[]` blocks and `tool_use_result`.
- **Plain dicts, no classes.** `StepRecord` and `SourceStatus` are `TypedDict`s. The scripts import the reader by bare name (`# type: ignore[import-not-found]`), the same way `_source_mlflow.py` imports `_permission_common`, and `cast` where a typed value is needed.
- **No silent empty results.** Every step record lists the sources it checked, each with exactly one status: `found`, `also present`, `missing`, `empty` or `unsupported shape (<kind>)`, plus the count of unpaired results. Single-run commands print these per step; multi-run scans print one summary of counts.
- **Small return shapes.** Artifact URI and run lookup each return `(value | None, problem | None)`.

### 2. Metrics in `src/` read the keys that exist

- `ResponseAssembler` copies the `done` event's numeric `cost_usd` into `raw_response["cost_usd"]`.
- `mlflow_metrics.py` gets two helpers:
  - `read_usage(response_data)` reads `raw_response["usage"]` only and returns only numeric, non-bool keys;
  - `read_cost(response_data)` reads `raw_response["cost_usd"]`.
- `extract_performance_metrics` and `MLflowLogger.log_conversation` both use these helpers. `mlflow_logger.py` imports them outside its existing `ImportError` guard.
- A token metric is logged only when its key is present. A derived metric is logged only when all its inputs are present and each denominator is > 0. There are no false zeros.
- `cache_hit_ratio` = `cache_read` / (`input` + `cache_read` + `cache_creation`, the last only when present).

### Out of scope (unchanged)

- No stream-mapping change in `src/`.
- `duration_ms` is still read from the top level.
- langchain's `_sum_usage` zero-fill.
- `get_recent_mlflow_runs.py`.
- Copilot JSONL parsing: such sources are reported as `unsupported shape (copilot)`.

## Files

### Created

| Path | Step |
|---|---|
| `tests/llm/test_mlflow_metrics.py` | 2 |
| `tools/mlflow/_mlflow_trace.py` | 3 |
| `tests/tools/mlflow/test_mlflow_trace.py` | 3 |
| `tools/mlflow/_mlflow_reader.py` | 4 |
| `tests/tools/mlflow/conftest.py` (puts `tools/mlflow` on `sys.path`) | 4 |
| `tests/tools/mlflow/mlflow_fixtures.py` (DB / artifact / NDJSON builders) | 4 |
| `tests/tools/mlflow/test_mlflow_reader.py` | 4 |
| `tests/tools/mlflow/test_mlflow_reader_sources.py` | 4 |
| `tests/tools/mlflow/test_extract_mlflow_tool_calls.py` | 5 |
| `tests/tools/mlflow/test_source_mlflow_reader.py` | 6 |
| `tests/tools/mlflow/test_inspect_mlflow_run.py` | 7 |
| `tests/tools/mlflow/test_search_mlflow_artifacts.py` | 8 |
| `tests/tools/mlflow/test_get_latest_mlflow_db_entries.py` | 9 |

### Modified

| Path | Step |
|---|---|
| `src/mcp_coder/llm/types.py` | 1 |
| `src/mcp_coder/llm/providers/claude/claude_code_cli.py` (docstring only) | 1 |
| `tests/llm/test_types.py` | 1 |
| `src/mcp_coder/llm/mlflow_metrics.py` | 2 |
| `src/mcp_coder/llm/mlflow_logger.py` | 2 |
| `src/mcp_coder/llm/mlflow_conversation_logger.py` (comment only) | 2 |
| `tests/llm/test_mlflow_logger.py` | 2 |
| `tests/integration/test_mlflow_integration.py` | 2 |
| `docs/configuration/mlflow-integration.md` | 2 |
| `tools/mlflow/extract_mlflow_tool_calls.py` | 5 |
| `tools/mlflow/_source_mlflow.py` | 6 |
| `tools/mlflow/inspect_mlflow_run.py` | 7 |
| `tools/mlflow/search_mlflow_artifacts.py` | 8 |
| `tools/mlflow/get_latest_mlflow_db_entries.py` | 9 |
| `tools/mlflow/README.md` | 9 |

## Steps

1. `ResponseAssembler` passes `cost_usd` through.
2. Usage/cost helpers and guarded metrics in `mlflow_metrics.py` / `mlflow_logger.py`; docs.
3. `_mlflow_trace.py`: shape detection, `tool_trace` → messages, pairing.
4. `_mlflow_reader.py`: I/O, run lookup, steps, source order, source output; test fixtures.
5. `extract_mlflow_tool_calls.py` on the reader.
6. `_source_mlflow.py` (permission harvest) on the reader.
7. `inspect_mlflow_run.py` on the reader, with tags in the header.
8. `search_mlflow_artifacts.py` on the reader.
9. `get_latest_mlflow_db_entries.py` on the reader; `tools/mlflow/README.md`.

## Conventions for every step

- TDD: write the step's tests first, then the code.
- Checks before the commit:
  - `mcp__mcp-tools-py__run_pylint_check`
  - `mcp__mcp-tools-py__run_pytest_check` (`extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]`)
  - `mcp__mcp-tools-py__run_mypy_check`
  - `mcp__mcp-tools-py__run_ruff_check`
  - `mcp__mcp-tools-py__run_format_code`
- `tools/` is checked with `mypy --strict`, pylint and ruff (`D`, `ANN`, `S`, `DOC`) in CI: full annotations and Google-style docstrings.
- Files stay under 750 lines.
- Tests for `tools/`:
  - build their own SQLite DB and artifacts under `tmp_path`, with no real MLflow;
  - use artifact URIs from `tmp_path.as_uri()` and `stream_file` paths built from `tmp_path`;
  - drive scripts through `main()` with a patched `sys.argv`, `--db-path` and `capsys`;
  - pass `--output` under `tmp_path` where the script has it;
  - never patch the reader modules.
- One commit per step.
