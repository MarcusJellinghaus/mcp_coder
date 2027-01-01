# Step 5: MLflow run reader

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5
> only, tests first.

## WHERE

- `tools/mlflow/_mlflow_reader.py`, `_source_mlflow.py`,
  `get_latest_mlflow_db_entries.py`, `search_mlflow_artifacts.py`,
  `inspect_mlflow_run.py`, `extract_mlflow_tool_calls.py`, `README.md`
- `tests/tools/mlflow/test_mlflow_reader.py`, `test_mlflow_reader_sources.py`
- `tests/tools/test_tool_scripts_start.py`

## WHAT

`skipped: Skipped` becomes a required last argument of:

```python
read_ndjson(path, skipped) -> list[dict[str, Any]] | None
read_step(conv_dir, step, skipped) -> StepRecord
read_run_steps(artifact_uri, skipped) -> tuple[list[StepRecord], str | None]
_read_text, _read_json_object, _record, _sources, _stream_file_source
```

and of the script functions that lead to them (`_print_conversation`,
`print_runs`, `search_runs`, `extract_unique`, `extract_run`; in `print_runs` it
goes before the defaulted `show_conversation`).

## HOW

- `_mlflow_reader.py`: `sys.path.append(str(Path(__file__).resolve().parents[1]))`,
  then `from _log_input import Skipped, json_objects, read_text`.
- The scripts and `_source_mlflow.py` import `Skipped` **from `_mlflow_reader`**.
- Each entry point (the four script mains, `collect_headless`) wraps its reading
  in `with Skipped() as skipped:`.

## ALGORITHM

```
read_ndjson: not is_file -> None; text = read_text(...); None -> None
    else list(json_objects(text, path, skipped))
_stream_file_source: items is None -> status "unreadable" (not "missing")
_read_text: not is_file -> None; else read_text(path, skipped)
_read_json_object: bad JSON or not an object -> add(reason, path, kind="file"), None
```

## DATA

Add `"unreadable"` to `_STATUS_ORDER` and to the status list in the module
docstring. Return types are unchanged.

## Docs

`README.md`: the warning, and `unreadable` in the list of source statuses.

## TESTS

- `test_mlflow_reader.py`: broken and non-object NDJSON lines counted; U+2028
  inside a string stays one line; unreadable stream file gives status
  `unreadable` and a named warning; unreadable prompt file and broken or
  non-object `step_N_all_params.json` reported; legacy `conversation.json` read
  twice counts once; missing files give no warning. Update existing calls in
  both test files.
- Also in `test_mlflow_reader.py`: one test each for `collect_headless` and at
  least one of the four script mains, run over two broken files, asserting with
  `capsys` that each prints exactly one skip-summary warning.
- `test_tool_scripts_start.py`: add the four scripts and
  `extract_permission_events.py`.
- Slow or integration tests: none.
