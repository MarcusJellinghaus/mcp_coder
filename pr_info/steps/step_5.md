# Step 5 — `extract_mlflow_tool_calls.py` on the shared reader

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> TDD: write `tests/tools/mlflow/test_extract_mlflow_tool_calls.py` first, then
> change the script. Run pylint, pytest (fast unit markers from the summary),
> mypy, ruff check and format_code; everything must pass. Make exactly one commit
> for this step.

Precondition: `tools/mlflow/_mlflow_reader.py` exists (step 4). If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/mlflow/extract_mlflow_tool_calls.py`
- `tests/tools/mlflow/test_extract_mlflow_tool_calls.py` — new; uses `mlflow_fixtures`

## WHAT

- Delete `get_mlflow_db_path`, `get_artifact_base`, `load_messages` and `find_run`. Import `find_run`, `get_mlflow_db_path`, `read_run_steps`, `format_sources` and `source_summary` from `_mlflow_reader` (`# type: ignore[import-not-found]`).
- `extract_pairs(msgs: list[dict[str, Any]]) -> list[dict[str, Any]]`: same signature, pairs by `tool_use_id`.
- `extract_run(conn, run_id_prefix, output_dir) -> None`: all steps, per-step sources.
- `extract_unique(conn, limit, output_dir) -> None`: all steps of each run, prefers pairs with a result, prints the source summary.
- Update the module docstring: all steps, and the result rule.

## ALGORITHM

```
extract_pairs:
  results = {}
  for user msg with list content: blocks = tool_result blocks
     for b in blocks: results[b.tool_use_id] = msg["tool_use_result"] if len(blocks) == 1 and "tool_use_result" in msg else b.get("content")
  for each tool_use block in assistant msgs (in order):
     pairs.append({"tool_call": block, "tool_result": results.get(block.id)})   # missing -> None
extract_run: run, err = find_run(...); err -> print("Error: " + err); return
  records, problem = read_run_steps(run["artifact_uri"])
  problem -> print(f"Conversation: {problem}"); return   (never reaches "No tool calls found.")
  for rec in records: print step header + format_sources(rec); for p in extract_pairs(rec.messages): p["step"], p["source"] = ...
  no pairs -> print("No tool calls found.") (the sources were already printed)
extract_unique: run_problems = []; all_records = []
  for each run: records, problem = read_run_steps(run["artifact_uri"])
     problem -> run_problems.append(problem); continue
     all_records += records
     for each step/pair: replace seen[name] if absent or (seen has None result and pair has one)
  print source_summary(all_records, run_problems)   (always, so the run problems are shown when nothing is found)
```

## DATA

Each pair written: `{"tool_call": {...}, "tool_result": <any JSON> | null, "step": int, "source": "messages" | "stream_file" | "tool_trace"}`. File names stay `{i:02d}_{safe_filename(name)}.json`, numbered across all steps in order.

## Tests (write first)

Drive `main()` with `monkeypatch.setattr(sys, "argv", [...])`, `--db-path`, `--output tmp_path/out` and `capsys`.

- `extract_pairs`:
  - single-block user message → `tool_use_result` value;
  - parallel calls answered in one user message with two `tool_result` blocks → each block's `content`, matched by id even in reverse order;
  - call without a result → `tool_result is None`.
- `--run` over two steps (step 0 `stream_file` NDJSON with a call and result; step 1 `tool_trace` StreamEvents without results):
  - files for both steps are written;
  - the step-1 file has `"tool_result": null` and `"source": "tool_trace"`;
  - stdout has the per-step source lines.
- `--run` on a run with no sources → stdout lists `messages: missing`, `stream_file: missing`, `tool_trace: missing`.
- `--run` on a run whose artifact directory is missing → stdout has `Conversation: artifact directory missing` and not `No tool calls found.`; no files written.
- `--run` ambiguous prefix → error with both ids; no files written.
- `--unique`:
  - newer run has tool `X` only in a `tool_trace` (no result); older run has `X` with a result in `messages` → the written `tool_X.json` has the result;
  - the summary line is printed.

## Commit message

`fix(tools/mlflow): read tool calls from all steps and sources in extract_mlflow_tool_calls`
