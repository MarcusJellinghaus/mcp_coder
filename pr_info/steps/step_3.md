# Step 3: `inspect_mlflow_run.py` shows step times and tool times

## LLM prompt

Read `pr_info/steps/summary.md` (design change 5) and this file. Implement step 3
only, test-first: write the tests below, then the reader, trace and display code.
One commit for the step.

## WHERE

- `tools/mlflow/_mlflow_reader.py` — `StepRecord`, `_record`
- `tools/mlflow/_mlflow_trace.py` — new `tool_timings`
- `tools/mlflow/inspect_mlflow_run.py` — `_print_step` plus two small helpers
- `tools/mlflow/README.md` — "Duration analysis and log coverage" paragraph
- Tests: `tests/tools/mlflow/mlflow_fixtures.py`, `test_mlflow_reader.py`,
  `test_mlflow_trace.py`, `test_inspect_mlflow_run.py`

## WHAT

```python
# _mlflow_reader.py
class StepRecord(TypedDict):
    ...
    tool_trace: list[dict[str, Any]]   # raw_response["tool_trace"] dicts; [] when absent

# _mlflow_trace.py  (pure, no I/O)
def parse_ts(value: Any) -> datetime | None:
    """Parse an aware ISO 8601 time; None when missing, invalid or naive."""

def tool_timings(trace: list[Any]) -> list[dict[str, Any]]:
    """One row per tool_use_start: {"name", "ts", "duration_s"}."""

# inspect_mlflow_run.py  (imports parse_ts; no parser of its own)
def _local(value: Any) -> str:                          # "%Y-%m-%d %H:%M:%S" local, or "unknown"
def _print_step_time(params: dict[str, Any]) -> None: ...
def _print_tool_times(trace: list[dict[str, Any]]) -> None: ...
```

## HOW

- `_record`: initialise `"tool_trace": []`; after reading `response_data`, set it to
  the dict entries of `raw_response["tool_trace"]` when that is a list.
- `parse_ts`: `datetime.fromisoformat` on a `str`; returns None for non-strings,
  `ValueError`, and results with `tzinfo is None` (naive), so aware and naive times
  are never subtracted (no `TypeError`; mixed-format constraint of the issue).
- `tool_timings` reuses `_pop_open` (same pairing as `trace_to_messages`: `tool_use_id`,
  then `tool_run_id`, else name FIFO) and `parse_ts` for both times.
- `inspect_mlflow_run` imports `parse_ts` and `tool_timings` from `_mlflow_trace` (same
  `# type: ignore[import-not-found]` style as the existing imports); `_local` and
  `_print_step_time` use `parse_ts`.
- `_print_step`: call `_print_step_time(rec["params"])` right after the step header,
  before the prompt and before the early `return` on `rec["conversation_error"]`, so
  failed steps (no conversation artifact) still show their times; call
  `_print_tool_times(rec["tool_trace"])` after `print_tool_trace`.

## ALGORITHM

`tool_timings`:
```
open_calls, rows = [], []
for dict event: tool_use_start -> row {name, ts, duration_s: None}; rows += row; open_calls += {use_id, run_id, name, row}
                tool_result    -> call = _pop_open(open_calls, event)
                                  if call: start, end = parse_ts(call.row.ts), parse_ts(event.ts)
                                           if start and end: call.row.duration_s = (end - start).total_seconds()
return rows
```

Display:
```
Time: <local started_at|unknown> -> <local ended_at|unknown> | duration <N.Ns|unknown> | status <status|unknown>
Tool times: unknown                      # trace non-empty but no row has ts
Tool times:                              # otherwise, one line per call
  <local ts|unknown>  <name>  (<N.Ns>)   # duration part only when paired
```
No output for `Tool times` when the trace is empty. Step duration only when both
step times parse. Local conversion: `dt.astimezone().strftime("%Y-%m-%d %H:%M:%S")`.

## DATA

`tool_timings` rows: `{"name": Any, "ts": str | None, "duration_s": float | None}`.

## Tests (write first)

- `mlflow_fixtures.write_step`: add optional `params: dict[str, Any] | None = None`;
  when given, write `step_{step}_all_params.json`.
- `test_mlflow_trace.py`: `parse_ts` (parametrized) — aware ISO string → datetime
  with `utcoffset() == timedelta(0)`; naive ISO string (`"2026-12-13T09:00:00"`),
  invalid string, `None` and a non-string → `None`. `tool_timings` — paired stamped
  call gets a duration (two fixed ISO strings 2.5 s apart → `2.5`); unstamped result
  → `None`; call stamped aware with a naive-stamped result → `None`, no exception;
  unpaired call → `None`; `tool_run_id` pairing; non-dicts skipped.
- `test_mlflow_reader.py`: `read_step` fills `tool_trace` from `raw_response`; `[]`
  when absent.
- `test_inspect_mlflow_run.py`:
  - Step with params times: `Time:` line contains the local strings (compute the
    expected value with the same `astimezone()` conversion; never hard-code a zone),
    `duration 90.0s`, `status finished`.
  - Old step without params: `Time: unknown -> unknown | duration unknown | status unknown`.
  - Failed step: `write_step(conv, 0, None, params={"started_at": ..., "ended_at": ...,
    "status": "failed"})` (no conversation artifact). Output still contains the
    `Time:` line with `status failed`, and it appears before the conversation-missing
    source line (the early return on `conversation_error` comes after it).
  - Stamped `tool_trace` with a paired result: `Tool times:` line with name and `(2.5s)`.
  - Trace without `ts`: `Tool times: unknown`.

## Docs

`tools/mlflow/README.md`: replace "MLflow events carry no timestamps." with: steps
carry `started_at` / `ended_at` / `status` in `step_N_all_params.json` and streamed
tool events a `ts` (UTC; shown in local time by `inspect_mlflow_run.py`, with a
duration where a stamped result pairs with its call); runs logged before this have
neither; the Copilot and langchain blocking paths have no tool event times. Keep the
pointer to `tools/workflow_timing/`.
