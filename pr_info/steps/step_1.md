# Step 1 — Pure move of the phase code into `jenkins_operations/phase_timeline.py`

## LLM prompt

Read `pr_info/steps/summary.md` and this file, and
`.claude/knowledge_base/refactoring_principles.md`. Implement only this step: a
**pure move** — no logic change. Move whole top-level statements by hand (the
tool modules are imported by bare name, so the refactoring tools cannot move
them); inside them change nothing except the edits that document allows
(imports, stale names in comments/docstrings). Move the tests with the code. Run
the checks, then commit once.

## WHERE

- New: `src/mcp_coder/jenkins_operations/phase_timeline.py`
- Modified: `tools/workflow_timing/_sources.py`, `tools/workflow_timing/build_timeline.py`
- Tests:
  - `tests/tools/workflow_timing/test_phase_spans.py` → **moved** with
    `move_file` to `tests/jenkins_operations/test_phase_timeline_spans.py`
  - New: `tests/jenkins_operations/test_phase_timeline_rows.py` (tests moved
    out of `tests/tools/workflow_timing/test_build_timeline.py`)
  - Modified: `tests/tools/workflow_timing/test_build_timeline.py`

## WHAT moves (verbatim, in this order)

From `tools/workflow_timing/_sources.py`:
`PHASE_LOGGER`, the comment + `_PHASE_LINE`, the comment + `_PHASE_FIELDS`,
`_phase_event`, `PhaseSpan`, `phase_spans`.

From `tools/workflow_timing/build_timeline.py`:
`Interval = tuple[float, float]`, the comment + `CONTAINMENT_TOLERANCE_S`,
`_merged`, `covered_seconds`, `uncovered`, `_contains`, `phase_rows`,
`select_phases`, `jsonl_logs`.

Stay in the tool: `NO_PHASES_NOTICE`, `OUTSIDE_LLM`, `Row`, `_fmt`,
`timeline_rows`, `is_mcp_server_log`, `_turns_of`, `main`, and everything else
in `_sources.py` (`artifact_text`, `server_check_spans`, MLflow readers).

## HOW

- `phase_timeline.py`: a module docstring (what it holds: phase-line parsing
  into spans, and the timeline maths over spans), then the stdlib imports the
  moved code needs (`json`, `re`, `collections.defaultdict`,
  `dataclasses.dataclass`, `datetime.datetime`), then the moved statements.
- `_sources.py`: delete the moved statements, the "Phase lines" bullet of the
  module docstring, and imports left unused (`defaultdict`, `dataclass`; keep
  `datetime`, `json`, `re` — still used).
- `build_timeline.py`: delete the moved statements; drop `PhaseSpan` and
  `phase_spans` from the `_sources` import; add
  `from mcp_coder.jenkins_operations.phase_timeline import (Interval, PhaseSpan, jsonl_logs, phase_rows, select_phases, uncovered)`
  (only the names the remaining code uses). Keep `Row` where it is.
- Tests:
  - `test_phase_timeline_spans.py`: replace the `importlib` lines (and their
    comment) with
    `from mcp_coder.jenkins_operations.phase_timeline import PhaseSpan, phase_spans`;
    update the module docstring's module name only.
  - `test_phase_timeline_rows.py`: move the tests of `covered_seconds`,
    `uncovered`, `phase_rows` (5 tests), `select_phases` (3 tests) and
    `jsonl_logs` with the helpers they use (`_phase`, `_T0`, `_record`,
    `_CONSOLE`, `_PATHS`); import from `mcp_coder.jenkins_operations.phase_timeline`.
    A separate file avoids the clash of the two `_record` helpers.
  - `test_build_timeline.py` keeps the `timeline_rows` tests and the
    `is_mcp_server_log` test; it keeps a copy of `_phase` and `_PATHS` (used by
    both sides), imports `PhaseSpan` from
    `mcp_coder.jenkins_operations.phase_timeline`, and drops imports left unused.

## ALGORITHM

None — moved code is unchanged.

## DATA

Unchanged: `PhaseSpan(name, start, end, status, workflow, step)` with epoch
floats; `phase_rows -> list[tuple[PhaseSpan, int, float]]`;
`select_phases -> tuple[list[PhaseSpan], str]`.

## Done when

- Compact diff shows only moves, imports and allowed edits.
- Test count across the three test files equals the count before the move
  (`test_phase_spans.py` + `test_build_timeline.py`); all pass.
- `tools/workflow_timing/build_timeline.py` still runs its `main` path (its
  remaining tests pass); no other file imports the phase code from the tool folder.
