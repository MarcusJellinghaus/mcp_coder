# Step 2 — `step_name` in `prompt_llm`, workflow in metadata, per-step params in phase 1

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> TDD: write/adjust the tests first, then the code. Keep it minimal. Run format, mypy, ruff,
> the targeted unit tests for `tests/llm/`, `run_lint_imports_check` and `run_tach_check`. One commit.

## WHERE

- `src/mcp_coder/llm/mlflow_logger.py` — new module-level function `step_params`;
  `_log_step_params_and_artifacts` uses it.
- `src/mcp_coder/llm/mlflow_conversation_logger.py` — workflow fallback + phase-1 params artifact.
- `src/mcp_coder/llm/interface.py` — `prompt_llm(..., step_name=None)`.
- Tests: new `tests/llm/test_mlflow_step_params.py`; adjust `tests/llm/test_interface_mlflow.py`
  and `tests/llm/test_mlflow_conversation_logger.py`.

## WHAT

```python
# mlflow_logger.py
def step_params(prompt: str, metadata: dict[str, Any], provider: str) -> dict[str, Any]:
    """Per-step fields written to step_N_all_params.json (phase 1 and phase 2)."""

# interface.py
def prompt_llm(question: str, *, ..., bash_grants: Sequence[str] | None = None,
               step_name: str | None = None) -> LLMResponseDict: ...
```

Add `step_params` to `mlflow_logger.__all__`. Document `step_name` in the `prompt_llm` docstring
("workflow step label logged to MLflow; unrelated to MLflow's step_N artifact counter").

## HOW

- `interface.py`: `metadata = {"branch_name": branch_name, "working_directory": cwd, "step_name": step_name}`.
  `prompt_llm` does **not** read the context variable.
- `mlflow_conversation_logger.py`: `from .mlflow_logger import get_mlflow_logger, step_params`
  and `from .run_context import get_workflow`.
- `_log_step_params_and_artifacts`: replace the inline `all_params` dict with
  `step_params(prompt, metadata, response_data.get("provider", "unknown"))`. Stable params at
  step 0 and the three artifacts stay unchanged.

## ALGORITHM

```
step_params: return {model: md.get("model","unknown"), provider, working_directory: md.get(...),
                     branch_name, workflow, step_name, stream_file_url: md.get(...),
                     prompt_length: len(prompt)}
mlflow_conversation (after the enabled check):
    metadata = {**(metadata or {})}; metadata.setdefault("workflow", get_workflow())
    ... start_run ...; step = current_step(); log_artifact(prompt, f"step_{step}_prompt.txt")
    log_artifact(json.dumps(step_params(prompt, metadata, provider), indent=2, default=str),
                 f"step_{step}_all_params.json")
    phase 2: log_conversation(prompt, response_data, metadata)   # the copied metadata
```

## DATA

`step_N_all_params.json` keys (in this order): `model`, `provider`, `working_directory`,
`branch_name`, `workflow`, `step_name`, `stream_file_url`, `prompt_length`.
`stream_file_url` is `null` until step 4 fills it.

## Tests (write first)

`tests/llm/test_mlflow_step_params.py`:
- `step_params` returns all keys; missing metadata → `None` / `"unknown"` model; `prompt_length`.
- `MLflowLogger._log_step_params_and_artifacts` (logger with `log_artifact`/`log_params` patched):
  the `step_N_all_params.json` content equals `step_params(...)` and contains `workflow`.

`tests/llm/test_mlflow_conversation_logger.py` (adjust + add):
- phase 1 now logs two artifacts: `step_0_prompt.txt` and `step_0_all_params.json`
  (replace the `assert_called_once_with` on `log_artifact` accordingly).
- phase-2 metadata passed to `log_conversation` now includes `"workflow": None` (context unset).
- with `set_workflow("implement")`: phase-1 params JSON has `"workflow": "implement"`, and an
  explicit `metadata["workflow"]` wins over the context.
- failed step (exception in the body): the phase-1 `step_0_all_params.json` was logged with
  `workflow` and `step_name`; `log_conversation` not called.
- caller's metadata dict is not mutated.

`tests/llm/test_interface_mlflow.py`:
- exact metadata dict now `{"branch_name": ..., "working_directory": ..., "step_name": None}`;
  add one case passing `step_name="plan_create"`.

`tests/llm/test_mlflow_logger.py` and `tests/llm/test_mlflow_logger_sessions.py` must pass unchanged.
