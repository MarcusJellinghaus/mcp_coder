# Step 2 — Usage and cost helpers; guarded token metrics

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> TDD: add/adjust the tests first, then change the code. Run pylint, pytest
> (fast unit markers from the summary, plus `markers=["mlflow_integration"]` for
> `tests/integration/test_mlflow_integration.py`), mypy, ruff check and
> format_code; everything must pass. Make exactly one commit for this step.

Precondition: step 1 is done, i.e. `ResponseAssembler.result()` in `src/mcp_coder/llm/types.py` writes `raw_response["cost_usd"]`. If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/llm/mlflow_metrics.py` — new helpers, rewritten `extract_performance_metrics`
- `src/mcp_coder/llm/mlflow_logger.py` — `log_conversation`, imports
- `src/mcp_coder/llm/mlflow_conversation_logger.py` — fix the stale comment `# Log tool trace artifact if present (LangChain agent mode)` → `# Log tool trace artifact if present (any provider that emits tool events)`
- `tests/llm/test_mlflow_metrics.py` — new
- `tests/llm/test_mlflow_logger.py` — `test_log_conversation`
- `tests/integration/test_mlflow_integration.py` — `TestMLflowWithRealInstallation::test_sqlite_backend_with_tilde_expansion` only
- `docs/configuration/mlflow-integration.md` — "What Gets Logged" and "Verify in MLflow UI"

## WHAT

In `mlflow_metrics.py` (add both to `__all__`):

```python
def read_usage(response_data: dict[str, Any]) -> dict[str, float]:
    """Numeric token counts from raw_response["usage"]; {} when absent/empty."""

def read_cost(response_data: dict[str, Any]) -> float | None:
    """raw_response["cost_usd"] when it is an int/float and not a bool."""
```

`ConversationMetrics.extract_performance_metrics` keeps its signature. Its docstring says:
- `total_tokens` and the ratios are `input_tokens + output_tokens`;
- Claude's `input_tokens` excludes cache tokens.

## HOW

- `mlflow_logger.py`: add `from .mlflow_metrics import read_cost, read_usage` as a plain import above the existing `try: from .mlflow_metrics import ConversationMetrics` block, so it can't drop out with that guard.
- `log_conversation`:
  - delete the `session_info` lines and the top-level `cost_usd` read;
  - `cost = read_cost(response_data)`; `if cost is not None: numeric_metrics["cost_usd"] = cost`;
  - `for key, value in read_usage(response_data).items(): numeric_metrics[f"usage_{key}"] = value`.
- The `duration_ms` reads stay unchanged (out of scope).

## ALGORITHM

```
read_usage: raw = rd.get("raw_response"); usage = raw.get("usage") if dict
            return {k: float(v) for k, v in usage.items()
                    if isinstance(v, (int, float)) and not isinstance(v, bool)}
extract_performance_metrics (inside the existing try, after the duration block):
  u = read_usage(rd); cost = read_cost(rd)
  if cost is not None: m["cost_usd"] = cost
  copy input_tokens, output_tokens, cache_read_input_tokens -> cache_tokens, each only if key in u
  if input and output present: m["total_tokens"] = in + out
      if in > 0: m["output_input_ratio"] = out / in
      if cost is not None and cost > 0 and total > 0: tokens_per_dollar, cost_per_thousand_tokens
  if input and cache_read present: denom = in + cache_read + u.get("cache_creation_input_tokens", 0.0)
      if denom > 0: m["cache_hit_ratio"] = cache_read / denom
```

## DATA

- `read_usage` → `{"input_tokens": 10.0, ...}`, or `{}`.
- `read_cost` → `float | None`.
- `extract_performance_metrics` → `dict[str, float]`. A key is present only when its value could be computed from present inputs.

## Tests (write first)

`tests/llm/test_mlflow_metrics.py` (new):
- `read_usage`:
  - present: all four keys;
  - partial: only `output_tokens`;
  - empty `usage = {}`;
  - absent: no `usage`, no `raw_response`, `raw_response` not a dict;
  - a bool value and a string value are dropped.
- `read_cost`: number; `None`; bool; absent; a top-level `response_data["cost_usd"]` is ignored.
- `extract_performance_metrics`:
  - full usage + cost → `input_tokens`, `output_tokens`, `total_tokens`, `output_input_ratio`, `cache_tokens`, `cache_hit_ratio`, `cost_usd`, `tokens_per_dollar`, `cost_per_thousand_tokens`;
  - only `output_tokens` → only `output_tokens`, with no total and no ratios;
  - empty / absent usage → no token keys;
  - `input_tokens=0` → no `output_input_ratio`;
  - `cache_read_input_tokens=0` → `cache_tokens == 0.0` is logged (no `> 0` gate);
  - `cache_hit_ratio` without `cache_creation_input_tokens` = `read / (in + read)`;
  - with it = `read / (in + read + creation)`;
  - `in=0, read=0` → no ratio (zero denominator);
  - `cost=0` → no `tokens_per_dollar`;
  - the `session_info.usage` shape yields no token metrics.

`tests/llm/test_mlflow_logger.py::test_log_conversation`:
- move `cost_usd` into `raw_response["cost_usd"]`;
- replace `session_info` with `raw_response["usage"] = {"input_tokens": 10, "output_tokens": 50}`;
- assert `cost_usd`, `usage_input_tokens`, `usage_output_tokens`, `input_tokens` and `total_tokens` are in the metrics.

Add a test: `raw_response = {}` → no `usage_*` and no `cost_usd` keys.

`tests/integration/test_mlflow_integration.py::test_sqlite_backend_with_tilde_expansion`: change `raw_response` to `{"usage": {"input_tokens": 10, "output_tokens": 20}}`. Leave `test_full_conversation_logging_flow` unchanged: it only goes through `store_session`.

## Docs — `docs/configuration/mlflow-integration.md`

- **Metrics:**
  - `prompt_length`;
  - `cost_usd`, when the provider reports it;
  - `usage_<key>` per usage key;
  - `input_tokens`, `output_tokens`, `cache_tokens`, each only when present;
  - `total_tokens`, `output_input_ratio`, `cache_hit_ratio`, `tokens_per_dollar`, `cost_per_thousand_tokens`, only when all inputs are present.
- Remove the `duration_ms` claims.
- **Parameters:** step 0 logs `model`, `provider`, `working_directory`. `branch_name`, `step_name` and `prompt_length` go to `step_N_all_params.json`.
- **Artifacts** under `conversation_data/`: `step_N_prompt.txt`, `step_N_conversation.json`, `step_N_all_params.json`, and `step_N_tool_trace.json` when tool events exist. Replace `prompt.txt` / `conversation.json`.

## Commit message

`fix(mlflow): log token usage and cost from raw_response, no false zeros`
