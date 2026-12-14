# Step 1 — Move the MLflow reader and tool-timing code into `mcp_coder.llm` (pure move)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> This is a pure move (Decision 8, step 1 of issue #1839): behaviour stays the
> same, except that `mlflow_steps` resolves the artifact folder with the moved
> `artifact_dir`. Move the tests first (pointing at the new module), then the
> code. One commit.

## WHERE

- Create `src/mcp_coder/llm/mlflow_reader.py`.
- Create `tests/llm/test_mlflow_reader.py`.
- Modify `tools/workflow_timing/_sources.py`, `tools/workflow_timing/logging_coverage.py`,
  `tools/mlflow/_mlflow_trace.py`, `tools/mlflow/_mlflow_reader.py`,
  `tools/mlflow/inspect_mlflow_run.py`.
- Modify `tests/tools/workflow_timing/test_logging_coverage.py`,
  `tests/tools/mlflow/test_mlflow_trace.py`, `tests/tools/mlflow/test_mlflow_reader.py`.

## WHAT

`src/mcp_coder/llm/mlflow_reader.py` (module docstring: read-only raw-SQLite
reader of mcp-coder's MLflow store; never imports `mlflow`):

```python
_STEP_FILE = re.compile(r"^step_(\d+)_prompt\.txt$")   # from _sources
_DRIVE_PATH = re.compile(r"^/[A-Za-z]:")               # from _mlflow_reader

def mlflow_db() -> Path | None: ...                    # from _sources, unchanged
def artifact_dir(artifact_uri: str) -> tuple[Path | None, str | None]: ...  # from _mlflow_reader, unchanged
def _load_json(path: Path) -> dict[str, Any]: ...      # from _sources, unchanged
def mlflow_steps(since: float) -> list[dict[str, Any]]: ...  # from _sources
def pop_open_call(open_calls: list[dict[str, Any]], event: dict[str, Any]) -> dict[str, Any] | None: ...  # was _pop_open
def parse_ts(value: Any) -> datetime | None: ...       # from _mlflow_trace, unchanged
def tool_timings(trace: list[Any]) -> list[dict[str, Any]]: ...  # from _mlflow_trace, uses pop_open_call
```

The only change in `mlflow_steps`: `_artifact_dir(uri)` is replaced by

```python
base, _ = artifact_dir(uri)
folder = base / "conversation_data" if base is not None else None
if folder is None or not folder.is_dir():
    continue
```

## HOW

- `tools/workflow_timing/_sources.py`: delete `mlflow_db`, `_artifact_dir`,
  `_load_json`, `mlflow_steps`, `_STEP_FILE` and imports only they used
  (`sqlite3`, `Path`, `Any`, `unquote`, `urlparse`, `load_mlflow_config`);
  module docstring: MLflow is read through `mcp_coder.llm.mlflow_reader`.
- `tools/workflow_timing/logging_coverage.py`:
  `from mcp_coder.llm.mlflow_reader import mlflow_steps` instead of `_sources`;
  docstring reference `_sources.mlflow_steps` → `mlflow_reader.mlflow_steps`.
- `tools/mlflow/_mlflow_trace.py`: delete `_pop_open`, `parse_ts`,
  `tool_timings`; `trace_to_messages` calls `pop_open_call` imported from
  `mcp_coder.llm.mlflow_reader`; update the module docstring (timings live in
  `src`).
- `tools/mlflow/_mlflow_reader.py`: delete `artifact_dir` and `_DRIVE_PATH`;
  `from mcp_coder.llm.mlflow_reader import artifact_dir`; drop now-unused
  `unquote` / `urlparse`. `get_mlflow_db_path` stays.
- `tools/mlflow/inspect_mlflow_run.py`: import `parse_ts`, `tool_timings` from
  `mcp_coder.llm.mlflow_reader`.

## Tests (move first)

`tests/llm/test_mlflow_reader.py` (module docstring; imports
`from mcp_coder.llm import mlflow_reader`):

- The `mlflow_steps` tests and their `_make_db` / `mlflow_run` fixture /
  `_write_step` helpers from `tests/tools/workflow_timing/test_logging_coverage.py`;
  the fixture patches `mlflow_reader.mlflow_db`.
- The `artifact_dir` tests from `tests/tools/mlflow/test_mlflow_reader.py`.
- The `parse_ts` and `tool_timings` tests from `tests/tools/mlflow/test_mlflow_trace.py`.

Remove those tests from the tool test files (the `step_field_counts`,
`trace_to_messages`, `detect_shape`, `find_run`, ... tests stay); fix their
module docstrings and drop unused imports.

## DATA

Unchanged return shapes (see the moved docstrings): `mlflow_steps` rows,
`artifact_dir` `(path, problem)`, `tool_timings` rows `{"name", "ts", "duration_s"}`.
