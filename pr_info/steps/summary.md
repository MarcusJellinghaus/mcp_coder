# #1837 — Build timeline: workflow phases of one build, on demand

## Goal

A build row in the hub's History dialog gets a context menu ("Build timeline…",
"Open console"). "Build timeline…" opens a **Build timeline** dialog for that one
build: its workflow phases (start, end, duration, status, nesting, self-time),
pipeline time before the first / after the last phase line, and time outside
phases. Nothing is loaded until the entry is clicked; double-click keeps opening
the row's URL.

## Architectural / design changes

### 1. Phase parsing and timeline maths move into `jenkins_operations`

- New module `src/mcp_coder/jenkins_operations/phase_timeline.py`. **Step 1 is a
  pure move** (per `.claude/knowledge_base/refactoring_principles.md`) of the
  phase code from `tools/workflow_timing/_sources.py` (`PHASE_LOGGER`,
  `_PHASE_LINE`, `_PHASE_FIELDS`, `_phase_event`, `PhaseSpan`, `phase_spans`) and
  `tools/workflow_timing/build_timeline.py` (`Interval`, `CONTAINMENT_TOLERANCE_S`,
  `_merged`, `covered_seconds`, `uncovered`, `_contains`, `phase_rows`,
  `select_phases`, `jsonl_logs`). Stdlib-only; `jenkins_operations` stays
  independent of git / GitHub; no tach change.
- After the move only `tools/workflow_timing/build_timeline.py` imports this
  code from the tool folder. One implementation, not two.
- **Then two new pure functions** in the same module (separate steps):
  - `pipeline_gaps(phases, llm, start, end) -> PipelineGaps(before, after, holes)`
    (epoch intervals). `build_timeline.timeline_rows` and the hub both use it;
    callers add labels and the min-gap filter.
  - `console_offset(text) -> timedelta | None`: executor UTC offset from a
    console line carrying both the Timestamper ISO `Z` prefix and the asctime,
    rounded to 15 min.
- The phase-line format is duplicated (`jenkins_operations` sits below
  `workflow_utils`), so `phase_log.py` and `phase_timeline.py` carry a "change
  both together" cross-reference.

### 2. Per-build load in `services/issue_timeline/build_phases.py`

- Qt-free, hub-free. `load_build_phases(job_path, number, now) -> BuildPhases`.
- Source order: the build's archived `mcp_coder_*.jsonl` artifacts (each file
  paired on its own, then combined — `select_phases`), else the console (through
  the on-disk `LogCache`; a running build is fetched fresh).
- Console times (naive local asctime) are corrected with `console_offset`;
  without a Timestamper prefix the hub's local zone is used and a note says so.
- Model: frozen dataclasses with aware UTC times — one row type
  `PhaseTimelineRow` (`kind` = `phase` / `pipeline` / `outside`) in one sorted
  tuple, plus `BuildPhases` (build, now, rows, source, outside total, notes,
  `phases_error` = reason of the phase part). #1839 adds an LLM part/row kind.
- Errors: `get_build` failing raises (nothing to show); every later failure
  (artifacts, download, console, malformed phase line) becomes `phases_error`,
  which greys the part.
- Wording: time outside every phase reads "outside phases" (not
  "unexplained"); gap rows only from 20 s (`MIN_GAP_S`), the total counts every
  gap.
- One cell formatter (`row_cells`) feeds the dialog and Copy as text.

### 3. Engine: one new method on the long action pool

- `ActionRunner.submit_long(fn, *args)`: public submit to `hub-action-long`.
- `HubEngine.load_build_phases(job_path, number) -> Future[BuildPhases]` (in
  `EngineCommands`). While the engine stops, the submit raises `RuntimeError` and
  the method returns an already-resolved future carrying that error.
- Also on `HubEngineLike` and `FakeEngine`.
- Not an `Action`: actions are keyed by hub rows, build rows are not hub rows.

### 4. UI

- `render.TableRow` gets `build: tuple[str, int] | None = None`
  (`(job_path, number)`), set on build rows only (a URL does not mark a build row).
- `HistoryDialog` keeps the engine and shows a context menu on build rows.
- New `hub/ui/build_timeline_dialog.py`: one non-modal dialog per build in
  `BUILD_DIALOGS`; opens at once with "loading…", calls the engine, receives the
  `Future` on the UI thread through a queued `Signal` (emit wrapped in
  `suppress(RuntimeError)`), shows a flat table indented by depth. Clicking again
  reloads and raises the same dialog. Never parented to `HistoryDialog`.

## Files

### Created

- `src/mcp_coder/jenkins_operations/phase_timeline.py`
- `src/mcp_coder/services/issue_timeline/build_phases.py`
- `src/mcp_coder/hub/ui/build_timeline_dialog.py`
- `tests/jenkins_operations/test_phase_timeline_spans.py` (moved from
  `tests/tools/workflow_timing/test_phase_spans.py`)
- `tests/jenkins_operations/test_phase_timeline_rows.py`
- `tests/services/issue_timeline/test_build_phases.py`
- `tests/hub/core/test_engine_build_phases.py`
- `tests/hub/ui/test_build_timeline_dialog.py`

### Modified

- `tools/workflow_timing/_sources.py`, `tools/workflow_timing/build_timeline.py`,
  `tools/workflow_timing/README.md`
- `tests/tools/workflow_timing/test_build_timeline.py`
- `src/mcp_coder/workflow_utils/phase_log.py` (cross-reference comment only)
- `src/mcp_coder/services/issue_timeline/render.py`, `tests/services/issue_timeline/test_render.py`
- `src/mcp_coder/hub/core/engine_actions.py`, `src/mcp_coder/hub/core/engine_commands.py`
- `src/mcp_coder/hub/ui/base.py`, `src/mcp_coder/hub/ui/history_dialog.py`
- `tests/hub/fakes.py`, `tests/hub/test_fixtures.py`, `tests/hub/ui/test_history_dialog.py`
- `docs/hub/requirements.md` (R-52), `docs/hub/data-model.md` (§4.13),
  `docs/hub/architecture.md`, `docs/hub/data-inventory/jenkins.md`

## Steps

1. Pure move of the phase code into `jenkins_operations/phase_timeline.py`.
2. Extract `pipeline_gaps`; `timeline_rows` uses it; tool README.
3. `console_offset` and the "change both together" cross-references.
4. `services/issue_timeline/build_phases.py`: model, load, renderer.
5. Engine: `ActionRunner.submit_long`, `load_build_phases`, `HubEngineLike`, `FakeEngine`.
6. `TableRow.build` on build rows.
7. Build timeline dialog.
8. History context menu on build rows; hub docs.

## Constraints that apply to every step

- Contracts stay: `jenkins_independence`, `hub_no_jenkins_tools`,
  `hub_core_ui_free`, no Qt in `services`.
- Logic is unit-tested in `jenkins_operations` / `services` / `hub.core`; dialog
  tests carry `pytest.mark.hub_ui_integration`.
- The moved tests keep naive local times (`_ts` in the spans tests).
- No CLI command (out of scope).
