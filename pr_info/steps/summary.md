# Issue #2047: log readers ignore additional fields and never skip lines silently

## Goal

- The analysis tools report on stderr what they could not read.
- The GitHub traffic tools accept lines with 12 **or more** fields.
- 304 answers are not counted as logged spend.

The issue is the specification; these steps say how to build it.

## Architectural / design changes

1. **One shared, stdlib-only module, `tools/_log_input.py`.** It holds all
   reading rules, so no reader implements its own:
   - `Skipped`: collects what was left out and prints one summary per run.
   - `read_text`: reads a file, replaces invalid bytes, records an unreadable file.
   - `json_objects`: splits at `\n`, drops blank lines, records broken and
     non-object lines.
2. **`skipped` is a required argument** of every reader, never a default or a
   module global. A forgotten call fails loudly, and no state is shared between
   runs or tests.
3. **Reporting is per run.** Mains use `with Skipped() as skipped:`, which
   reports on leaving the block, early returns included. Three scripts call
   `report()` themselves: `unlogged_spend.py` and `hub_log_report.py` (special
   "nothing usable" messages) and `live_spenders.py` (last read only).
4. **Import rule.** A module that imports `_log_input` first does
   `sys.path.append(<tools dir>)` (`append`, so `tools/mlflow` never hides the
   installed `mlflow`). Other scripts of the same folder import `Skipped` from
   that module (`_mlflow_reader`, `_sources`), not from `_log_input`: import
   sorting could otherwise place `_log_input` before the module that sets the path.
5. **304 is one number.** `Request.cost` is 0 for a 304 line, else 1. The
   formulas subtract `cost` instead of branching.
6. **New source status `unreadable`** for a stream file that exists but can't be
   read (today reported as `missing`). The only visible change to the MLflow
   reports.

## Warning format (stderr)

```
Warning: 3 line(s) left out (invalid JSON: 2, not a JSON object: 1) in a.jsonl, b.jsonl
Warning: 1 file(s) left out (PermissionError: 1) in step_1_prompt.txt
Note: 5 line(s) left out (no rate-limit headers: 5) in github_requests_2026-12-31.log
```

At most 5 file names (name only), then `and N more`. Never line content. The exit
code does not change.

## Files

Created:

- `tools/_log_input.py`
- `tests/tools/test_log_input.py`
- `tests/tools/test_tool_scripts_start.py` (scripts start as real processes;
  in-process tests can't catch a missing `sys.path.append`, because
  `tests/tools/conftest.py` already adds `tools/`)

Modified:

- `tools/github_traffic/`: `unlogged_spend.py`, `live_spenders.py`, `hub_log_report.py`, `README.md`
- `tools/mlflow/`: `_mlflow_reader.py`, `_source_transcripts.py`, `_source_mlflow.py`,
  `get_latest_mlflow_db_entries.py`, `search_mlflow_artifacts.py`,
  `inspect_mlflow_run.py`, `extract_mlflow_tool_calls.py`, `README.md`
- `tools/workflow_timing/`: `extract_llm_timing.py`, `_sources.py`, `build_timeline.py`, `README.md`
- `docs/configuration/config.md`
- `tests/tools/github_traffic/test_github_traffic.py`
- `tests/tools/mlflow/`: `test_mlflow_reader.py`, `test_mlflow_reader_sources.py`,
  `test_extract_permission_events.py`
- `tests/tools/workflow_timing/test_llm_timing.py`

No changes under `src/`, no dependency changes.

## Steps

| Step | Content |
|---|---|
| 1 | Shared module `_log_input.py` |
| 2 | Traffic log: additional fields, warnings, messages |
| 3 | Traffic log: 304 counting |
| 4 | `hub_log_report.py` |
| 5 | MLflow run reader |
| 6 | Transcript and settings reader |
| 7 | Workflow timing: transcripts and dropped turns |
| 8 | Workflow timing: MCP server logs |
