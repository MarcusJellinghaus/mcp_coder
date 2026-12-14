# Summary — #1839 feat(hub): build timeline shows the LLM steps from MLflow

## Goal

The hub's build timeline dialog (#1837) lists the build's LLM steps from
MLflow under the workflow phases they ran in: start, end, duration, status and
their tool calls. The LLM part fails on its own and then shows a greyed reason
(not configured, not SQLite, DB missing / locked / unreadable, no runs for the
build with the store path, unreadable artifacts with the artifact path). When
the LLM part is loaded, LLM time is subtracted from phase self-time and from
the holes between phases, and the remainder reads "outside phases and LLM".

## Architectural / design changes

- **New read-only MLflow reader in `mcp_coder.llm`** (`llm/mlflow_reader.py`),
  next to `mlflow_db_utils.py`. Raw `sqlite3`, never imports `mlflow`.
  - Step 1 moves existing tool code into it unchanged: `mlflow_db`,
    `mlflow_steps` (+ `_load_json`, `_STEP_FILE`) from
    `tools/workflow_timing/_sources.py`; `artifact_dir` from
    `tools/mlflow/_mlflow_reader.py`; `parse_ts`, `tool_timings` and
    `_pop_open` (public as `pop_open_call`) from `tools/mlflow/_mlflow_trace.py`.
    The tool folders import these from `src`. `tools/mlflow`'s own DB-path
    lookups stay (accepted duplication).
  - Step 2 adds shared helpers (`connect_ro` with `mode=ro` + timeout,
    `step_numbers`, `read_step_params`, `read_tool_trace`), used by
    `mlflow_steps` and by the new `find_build_runs(job_path, number)`. That
    lookup finds runs with one tag-intersect query (`ci.job_name`,
    `ci.build_number`, active runs only) and returns typed reasons
    (`StoreProblem(kind, message)`).
- **New LLM part in `mcp_coder.services.issue_timeline`** (`build_llm.py`):
  turns the runs into `LlmStep`s (times, status, open end, tool calls), gives
  the LLM intervals (epoch floats) and the placement depth of a step in the
  phase tree. It does not import `build_phases` (no import cycle); it returns
  plain data.
- **`build_phases.py` carries the LLM part** (Decision 9), with no second row
  type:
  - `PhaseTimelineRow` gets two more kinds, `"llm"` and `"tool"`; `start` /
    `end` become `datetime | None` (tool calls without `ts`, older steps
    without times). LLM rows sit in `BuildPhases.rows`, so the dialog, Copy as
    text and `build_phases_text` need no new code path.
  - `BuildPhases` gets `llm_error: str | None = None` and
    `llm_store: str | None = None` at the end (tests build it positionally).
    The LLM part counts as loaded when `llm_store is not None and llm_error is
    None`, defined once as `build_llm.is_loaded` and used through
    `LlmPart.loaded` / `BuildPhases.llm_loaded` for intervals, hole labels and
    the header, so default-constructed values keep #1837's labels.
  - `load_build_phases` loads the LLM part on every path (also when the phase
    part failed) and passes its intervals to #1837's `phase_rows` /
    `pipeline_gaps` (`_rows`). Remainder label: `OUTSIDE_PHASES_AND_LLM` when
    loaded, else `OUTSIDE_PHASES`; `header_lines` uses the constants.
- **Hub dialog**: no code change; the LLM rows come through `phases.rows` and
  the reason through `header_lines` (the notes label is already grey). Engine
  method `load_build_phases`: docstring only.
- No tach / import-linter change (`services` → `llm` → `utils` are downward).

## Decisions taken in this plan (beyond the issue)

- Runs found but any run's artifact folder unreadable → the whole LLM part is
  greyed with that run's artifact URI (all runs of one build share a store, so
  a partial result is rare and not worth a second code path).
- Steps without `started_at` (logged before #1847) are top-level rows at the
  end, in run / step order, without times; they add no LLM interval.
- An open step (has `started_at`, no `ended_at`) ends at its run's `end_time`,
  else at the build's end (now while running); its Status cell reads
  `no end time`.
- An LLM step row reads `LLM <step_name> workflow=<workflow>` in the What
  column; tool rows read the tool name, one level deeper than their step.

## Files

Created:

- `src/mcp_coder/llm/mlflow_reader.py`
- `src/mcp_coder/services/issue_timeline/build_llm.py`
- `tests/llm/test_mlflow_reader.py`
- `tests/services/issue_timeline/test_build_llm.py`

Modified:

- `src/mcp_coder/services/issue_timeline/build_phases.py`
- `src/mcp_coder/hub/core/engine_commands.py` (docstring)
- `tools/workflow_timing/_sources.py`, `tools/workflow_timing/logging_coverage.py`
- `tools/mlflow/_mlflow_trace.py`, `tools/mlflow/_mlflow_reader.py`,
  `tools/mlflow/inspect_mlflow_run.py`
- `tests/tools/workflow_timing/test_logging_coverage.py`,
  `tests/tools/mlflow/test_mlflow_trace.py`, `tests/tools/mlflow/test_mlflow_reader.py`
- `tests/services/issue_timeline/test_build_phases.py`
- `tests/hub/ui/test_build_timeline_dialog.py`
- `docs/hub/requirements.md` (R-52), `docs/hub/data-model.md` (§4.13),
  `docs/hub/architecture.md` (services row), `docs/hub/data-inventory/jenkins.md`
  (`build_phases` row), `tools/mlflow/README.md`, `tools/workflow_timing/README.md`

## Steps

1. Move MLflow reader and tool-timing code into `mcp_coder.llm.mlflow_reader` (pure move).
2. Shared read-only helpers and `find_build_runs` with typed reasons.
3. `services/issue_timeline/build_llm.py`: LLM steps, intervals, placement.
4. `build_phases`: LLM rows, LLM-aware gaps / self-time, labels and header.
5. Dialog tests, engine docstring and docs.
