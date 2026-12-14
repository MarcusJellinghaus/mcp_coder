# Step 5 — Dialog tests, engine docstring and docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`
> (issue #1839, Changes: dialog and docs). Add the dialog tests first; the
> dialog code should need no change — change it only if a test shows it must.
> Then update the engine docstring and the docs. One commit.

## WHERE

- `tests/hub/ui/test_build_timeline_dialog.py`
- `src/mcp_coder/hub/core/engine_commands.py` (docstrings of
  `_load_build_phases_now` and `EngineCommands.load_build_phases`)
- `docs/hub/requirements.md` (R-52)
- `docs/hub/data-model.md` (§4.13, "Build phases" paragraph and field lists)
- `docs/hub/architecture.md` (`services/issue_timeline` row)
- `docs/hub/data-inventory/jenkins.md` (`build_phases` row)
- `tools/mlflow/README.md`, `tools/workflow_timing/README.md`

## WHAT

Dialog tests (build `BuildPhases` with `llm_error` / `llm_store` and LLM rows):

- LLM step and tool rows appear in the tree in `rows` order, with indented
  What cells (`"    LLM implement_task workflow=implement"`, tool one level
  deeper) and status `finished` / `no end time`.
- Greyed LLM part: the notes label contains `LLM steps: <reason>`; Copy as text
  contains the same line.

## HOW (docs)

- R-52: after the phase sentence — the dialog also lists the build's LLM steps
  from the hub user's MLflow store (`[mlflow] tracking_uri`, also when
  `enabled = false`; runs found by `ci.job_name` / `ci.build_number`) under the
  innermost phase containing their start, else at top level, with start, end,
  duration, status and tool calls; LLM time is excluded from self-time and
  the remainder then reads "outside phases and LLM"; the LLM part fails on its
  own with a greyed reason (store path when the build has no runs, artifact
  path when artifacts can't be read); a hub on another machine than the
  executor needs a shared store.
- data-model §4.13: `BuildPhases.llm_error`, `llm_store`, `llm_loaded`;
  `PhaseTimelineRow` kinds `llm` / `tool`, optional `start` / `end`, `self_time`
  wording; the LLM reader `llm/mlflow_reader.py` and `build_llm.py`.
- architecture: `services/issue_timeline` row adds `build_llm.py` (LLM part,
  read via `llm/mlflow_reader.py`).
- data-inventory jenkins `build_phases` row: source adds the MLflow SQLite DB
  (read-only) and the runs' artifact folders.
- `tools/mlflow/README.md`: `parse_ts` / `tool_timings` / `artifact_dir` live in
  `mcp_coder.llm.mlflow_reader`; the hub build timeline shows the same step
  and tool times.
- `tools/workflow_timing/README.md`: the MLflow source is read through
  `mcp_coder.llm.mlflow_reader`.

## DATA

No new data; the engine method's signature stays
`load_build_phases(job_path, number) -> Future[BuildPhases]`.
