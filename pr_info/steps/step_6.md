# Step 6 — Permission harvest (`_source_mlflow.py`) on the shared reader

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> TDD: write `tests/tools/mlflow/test_source_mlflow_reader.py` first, then change
> `_source_mlflow.py`. Run pylint, pytest (fast unit markers from the summary),
> mypy, ruff check and format_code; everything must pass. Make exactly one commit
> for this step.

Precondition: `tools/mlflow/_mlflow_reader.py` exists (step 4). If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/mlflow/_source_mlflow.py`
- `tests/tools/mlflow/test_source_mlflow_reader.py` — new. The existing `test_extract_permission_events.py` stays green unchanged.

## WHAT

- Delete `get_mlflow_db_path` and `get_artifact_base`; import `get_mlflow_db_path`, `read_run_steps` and `source_summary` from `_mlflow_reader`.
- `extract_run_events(run: dict[str, Any], records: list[dict[str, Any]]) -> list[dict[str, Any]]`. It takes the run's step records instead of reading files itself.
- `collect_headless(args)` reads each run's steps, passes them to `extract_run_events`, then prints `source_summary(all_records, run_problems)`.
- `index_step`, the event schema and `print_summary_headless` are unchanged.
- Update the module docstring: denials come from the `result` message in `messages` or `stream_file`. `tool_trace` has neither `permission_denials` nor native ids.

## ALGORITHM

```
collect_headless: for run in runs: records, problem = read_run_steps(run.artifact_uri)
    if problem: run_problems.append(problem); continue
    all_records += records; events += extract_run_events(run, records)
  print("\n".join(source_summary(all_records, run_problems)))
extract_run_events: for rec in records:
    if rec["source"] not in ("messages", "stream_file"): continue
    idx = index_step(rec["messages"]); ...existing logic...
    params = rec["params"]; workflow_prompt = first non-empty line of rec["prompt"] or ""
```

## DATA

The event dicts are unchanged. `step` = `rec["step"]`.

## Tests (write first)

Drive `extract_permission_events.main()` with `--source headless --db-path ... --output tmp_path/out`, `sys.argv` patched and `capsys`. Use `importlib.import_module("extract_permission_events")`.

- A run whose step 0 has a Claude `stream_file` NDJSON with a `result` line carrying `permission_denials` and a matching `tool_result` → `permission_events.jsonl` has the event with `user_reply`, `step`, `workflow_prompt` and `branch_name` from `step_0_all_params.json`.
- A pre-#1014 run with `raw_response.messages` → its denial is harvested too.
- A run with only a `tool_trace` → no events; the summary line shows `tool_trace found 1`.
- A run with an `s3://` artifact URI → counted under `unsupported artifact URI (s3)` in the summary.

## Commit message

`fix(tools/mlflow): harvest permission denials from stream_file via the shared reader`
