# Step 7 — `inspect_mlflow_run.py` on the shared reader; tags in the header

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> TDD: write `tests/tools/mlflow/test_inspect_mlflow_run.py` first, then change
> the script. Run pylint, pytest (fast unit markers from the summary), mypy, ruff
> check and format_code; everything must pass. Make exactly one commit for this
> step.

Precondition: `tools/mlflow/_mlflow_reader.py` exists (step 4). If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/mlflow/inspect_mlflow_run.py`
- `tests/tools/mlflow/test_inspect_mlflow_run.py` — new

## WHAT

- Delete `get_mlflow_db_path`, `get_artifact_base`, `load_step` and `list_steps`. Import `find_run`, `get_mlflow_db_path`, `read_run_steps` and `format_sources` from `_mlflow_reader`.
- `get_run_info(conn, run_id) -> tuple[dict[str, Any] | None, str | None]`: `find_run`, plus `params`, `metrics` and `tags`.
- `get_run_tags(conn: sqlite3.Connection, run_id: str) -> dict[str, str]`: `SELECT key, value FROM tags WHERE run_uuid = ?`.
- `print_tool_trace(messages: list[dict[str, Any]], response: str | None, filter_text=None, show_content=False, content_limit=500) -> None`: takes the step's messages instead of the raw step dict. The loop body stays unchanged; with no messages it prints the response text, or `(no message data available)`.
- Module docstring: "the single-run lookup".

## ALGORITHM

```
main: run, err = get_run_info(conn, prefix); err -> print("Error: " + err); return
  header: existing fields + "Tags:" with sorted(run["tags"].items())
  records, problem = read_run_steps(run.artifact_uri); problem -> print(problem); return
  --step filters records by rec["step"] (not found -> list available step numbers)
  per rec: step header; prompt (or "Prompt: missing"); print("Sources:") + format_sources(rec)
    if rec["conversation_error"]: print it; continue
    unless --prompt-only: print_tool_trace(rec["messages"], rec["response"], ...)
```

## DATA

`run` dict = `find_run` fields + `params: dict[str, str]`, `metrics: dict[str, float]`, `tags: dict[str, str]`.

## Tests (write first)

Drive `main()` with `[script, <prefix>, "--db-path", db]` and `capsys`.

- The header lists all tags sorted by key (e.g. `a.tag` before `mlflow.runName` before `provider`).
- A `stream_file` step → output has `CALL:` and `RESULT:` lines and `stream_file: found`.
- A `tool_trace` step → `CALL:` lines and `tool_trace: found`.
- A step with a prompt but no conversation → `conversation artifact missing (step failed?)` and its prompt shown.
- A step with no sources → the three `missing` lines.
- Ambiguous prefix → error listing both runs. Prefix matching only a deleted run → the deleted-only error.
- An artifact directory that doesn't exist → `artifact directory missing`.

## Commit message

`fix(tools/mlflow): inspect_mlflow_run reads all sources and shows run tags`
