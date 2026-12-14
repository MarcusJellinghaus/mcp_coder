# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

pr_info/steps/step_4.md:27 — low — `COLUMNS` = Start, Duration, What, Status, Self-time, with no End column, and `row_cells`/`build_phases_text` never print an end time. Issue Decision 2 lists "start, end, duration" for each phase. Add an End cell, or state in the plan that Start + Duration stands in for it.

pr_info/steps/step_7.md:21 — low — No test fixture is planned to clear `BUILD_DIALOGS`. The step 7 tests and the step 8 History tests ("closing the History dialog leaves the Build timeline dialog open") open these dialogs, and the autouse fixture in `tests/hub/ui/test_history_dialog.py` only clears `history_dialog.DIALOGS`, so open dialogs carry over into later tests. Add a matching clear-and-close fixture to both test files.

pr_info/steps/step_1.md:20 — low — The new module `phase_timeline.py` gets two test files (`test_phase_timeline_spans.py`, `test_phase_timeline_rows.py`). `planning_principles.md` asks for one test file per module. There is precedent for the split (`test_client_*.py`), and the plan's reason is a clash between two `_record` helpers. Either rename one helper and use a single file, or note in the plan that the split is a deliberate exception.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 27), add an End column to `COLUMNS` (Start, End, Duration, What, Status, Self-time) and have `row_cells`/`build_phases_text` print each phase's end time, so the plan meets Decision 2's "start, end, duration" requirement.
- In pr_info/steps/step_7.md (around line 21) and step_8.md, plan an autouse fixture that closes and clears `BUILD_DIALOGS` before and after each test. Add it to the step 7 Build timeline dialog test file and the step 8 History dialog test file, alongside the existing `history_dialog.DIALOGS` fixture, so open dialogs don't carry over into later tests.

**Changes**:

applied
applied
applied
