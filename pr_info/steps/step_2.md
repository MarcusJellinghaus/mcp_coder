# Step 2 — Part A: `duration_ms` metric from `raw_response`

## LLM prompt
Read `pr_info/steps/summary.md` (Part A) and this file. Step 1 is done
(`ResponseAssembler` stores `raw_response["duration_ms"]`). Implement step 2
only, test-first. One commit.

## WHERE
- `src/mcp_coder/llm/mlflow_metrics.py`
- `src/mcp_coder/llm/mlflow_logger.py` — `log_conversation`
- `docs/configuration/mlflow-integration.md`

## WHAT
```python
# mlflow_metrics.py
def read_duration_ms(response_data: dict[str, Any]) -> float | None: ...  # add to __all__
```
- `MLflowLogger.log_conversation`: `duration_ms` metric from `read_duration_ms()`
  instead of the top-level `response_data["duration_ms"]`.
- `ConversationMetrics.extract_performance_metrics`: remove the duration block
  (`duration_seconds`, `duration_minutes`) and its docstring line.

## HOW
`read_duration_ms` sits next to `read_cost()` and follows it: reads
`raw_response["duration_ms"]`, returns a float when the value is an int or
float and not a bool, else None (also for a `raw_response` that is not a dict).
`mlflow_logger.py` imports it with `read_cost` / `read_usage`.

## ALGORITHM
```
read_duration_ms(rd):
  raw = rd.get("raw_response"); value = raw.get("duration_ms") if dict else None
  return float(value) if numeric and not bool else None
log_conversation: d = read_duration_ms(rd); if d is not None: metrics["duration_ms"] = d
```

## DATA
`duration_ms` is the only duration metric; `duration_seconds` /
`duration_minutes` are no longer produced.

## Docs / docstrings
- `extract_performance_metrics` docstring: drop the duration line.
- `mlflow-integration.md`: add `duration_ms` (from `raw_response`) to the
  metrics list.

## TESTS
- `tests/llm/test_mlflow_metrics.py`: `read_duration_ms` for int, float, bool
  (None), missing key, non-dict `raw_response`; `extract_performance_metrics`
  returns no `duration_seconds` / `duration_minutes`.
- `tests/llm/test_mlflow_logger.py`, `tests/llm/test_mlflow_logger_sessions.py`:
  move `duration_ms` from the top level into `raw_response`; the metric is
  logged from there, and not logged when absent.
- Integration tests: none.
