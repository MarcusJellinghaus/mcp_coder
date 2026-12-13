# Step 4: `workflow_timing` exposes step times and reports coverage

## LLM prompt

Read `pr_info/steps/summary.md` (design change 5) and this file. Implement step 4
only, test-first: adjust the tests below, then `_sources.py`, `logging_coverage.py`
and the README. One commit for the step.

## WHERE

- `tools/workflow_timing/_sources.py` — `mlflow_steps`
- `tools/workflow_timing/logging_coverage.py` — `_STEP_FIELDS`, module docstring
- `tools/workflow_timing/README.md` — Sources table row and the paragraph below it
- Tests: `tests/tools/workflow_timing/test_logging_coverage.py`

## WHAT

- `mlflow_steps(since: float) -> list[dict[str, Any]]` — signature unchanged; each
  row gains `started_at`, `ended_at`, `status` read from `step_N_all_params.json`
  (`params.get(...)`). Update the docstring's row description.
- `_STEP_FIELDS` gains `("step times set", "started_at")`.

## HOW

No new imports. `step_field_counts` already iterates `_STEP_FIELDS`, and
`mlflow_coverage` prints every label, so the new percentage appears with no other
change.

## ALGORITHM

```
row = {..., "stream_file_url": params.get("stream_file_url"),
       "started_at": params.get("started_at"), "ended_at": params.get("ended_at"),
       "status": params.get("status"), "tags": ..., "has_duration_metric": ...}
```

## DATA

Row keys: `run_id, step, session_id, workflow, step_name, branch_name,
stream_file_url, started_at, ended_at, status, tags, has_duration_metric`.

## Tests (write first)

`tests/tools/workflow_timing/test_logging_coverage.py`:
- `_step` helper: add `started_at`, `ended_at`, `status` (all `None`).
- New: `mlflow_steps` returns the three values from a step's params file; a step
  whose params lack them returns `None` (extend an existing case).
- `test_step_field_counts_only_jenkins_workflows`: give the `implement` step a
  `started_at` and assert `fields["step times set"] == 1`.

## Docs

`tools/workflow_timing/README.md`:
- Sources table, MLflow row: what it gives now — which prompts were logged and with
  which fields, plus per-step `started_at` / `ended_at` / `status` (UTC) and `ts` on
  streamed tool events.
- Replace "MLflow is not a timing source: its events carry no timestamps" with:
  MLflow times steps and streamed tool events only for runs logged since these
  fields exist; the transcripts stay the source for per-turn timing and older runs;
  `logging_coverage.py` reports the share of steps with times. Note that MLflow's
  new times are aware UTC (with offset), unlike the naive local times MLflow
  already holds (`response_data.timestamp`, the `conversation.timestamp` tag).
