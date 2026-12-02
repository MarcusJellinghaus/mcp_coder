# Step 8 — `search_mlflow_artifacts.py` on the shared reader

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`.
> TDD: write `tests/tools/mlflow/test_search_mlflow_artifacts.py` first, then
> change the script. Run pylint, pytest (fast unit markers from the summary),
> mypy, ruff check and format_code; everything must pass. Make exactly one commit
> for this step.

Precondition: `tools/mlflow/_mlflow_reader.py` exists (step 4). If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/mlflow/search_mlflow_artifacts.py`
- `tests/tools/mlflow/test_search_mlflow_artifacts.py` — new

## WHAT

- Delete `get_mlflow_db_path`, `get_artifact_base` and `load_step_conversations`. Import `get_mlflow_db_path`, `read_run_steps` and `source_summary` from `_mlflow_reader`.
- `extract_searchable_text(step: dict[str, Any], field: str) -> list[dict[str, str]]` takes a `StepRecord`:
  - `prompt` ← `step["prompt"] or ""`;
  - `response` ← `step["response"] or ""`;
  - tools / assistant text / results ← `step["messages"]`, with the existing block loop.
- `search_runs(runs, query, field, case_sensitive) -> tuple[list[dict[str, Any]], list[str]]` also returns the source summary lines.
- `main` prints the summary after the matches.

## ALGORITHM

```
search_runs: records_all = []; problems = []
  for run: records, problem = read_run_steps(run.artifact_uri)
     problem -> problems.append(problem); continue
     records_all += records; existing per-step matching over extract_searchable_text(rec, field)
  return matches, source_summary(records_all, problems)
```

A failed step has a prompt and no conversation, so its prompt is still searchable.

## DATA

Match entries are unchanged: `{"step", "field", "context"}`.

## Tests (write first)

Drive `main()` with `[script, <query>, "--field", <f>, "--db-path", db]` and `capsys`.

- `--field prompt` finds text in the prompt of a step that has no conversation artifact.
- `--field tools` finds a tool name that exists only in a `tool_trace`.
- `--field results` finds text that exists only in a `stream_file` `tool_result`.
- `--field response` finds `response_data.text`.
- No match → `Found 0 runs with matches.` and the source summary line is printed.

## Commit message

`fix(tools/mlflow): search all sources and failed-step prompts in search_mlflow_artifacts`
