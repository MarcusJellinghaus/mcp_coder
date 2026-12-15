# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

pr_info/steps/step_4.md:20 — medium — Step 4 moves `scrub_text` into `redaction.py` but keeps exporting it from `diagnostics.__all__` "so existing imports and tests keep working". The refactoring rules forbid keeping re-exports for backward compatibility, and tests should sit next to the module they test. The `scrub_text` tests (`tests/hub/core/test_diagnostics.py:174-208`) should move to a new `tests/hub/core/test_redaction.py`, and `scrub_text` should come out of `diagnostics.__all__` (diagnostics keeps only its own import, for `clean`). Neither test file is listed under WHERE. Simplest fix: make the move its own step done with `move_symbol`, before the storage step. The same wording also appears in `pr_info/steps/summary.md:52`.

pr_info/steps/step_3.md:45 — low — `log_excerpt` repeats the 25-line cap and the 200-character warning cut that `inspect_log` (`watch_labels.py:110-116`) still does by hand. `inspect_log` could print `log_excerpt(matches).matches` and use `total` for its "... N more" line, which leaves one copy of the rule. Its output would not change.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 20) and pr_info/steps/summary.md (around line 52): drop the plan to keep `scrub_text` in `diagnostics.__all__` for backward compatibility. Make moving `scrub_text` into `redaction.py` its own step, placed before the storage step and done with `move_symbol`. In that step, move the `scrub_text` tests (tests/hub/core/test_diagnostics.py:174-208) into a new tests/hub/core/test_redaction.py, and remove `scrub_text` from `diagnostics.__all__`; diagnostics keeps only its own import, which `clean` uses. List both test files under WHERE, and renumber the later steps and the summary to match.
- In pr_info/steps/step_3.md (around line 45): add a change so that `inspect_log` (watch_labels.py:110-116) uses `log_excerpt`. It should print `log_excerpt(matches).matches` and take its "... N more" count from `total`, which removes its hand-written 25-line cap and 200-character cut. Its output must not change. List watch_labels.py and its tests under WHERE.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

pr_info/steps/step_8.md:65 — low — The Docs list leaves out two places that describe each `RowMemory` field: `docs/hub/data-inventory/hub-memory-and-settings.md`, which has one row per field (lines 24-31), and the field list in `docs/hub/architecture.md:74`. After this change neither mentions `build_excerpt`. Add a `RowMemory.build_excerpt` row to the first and name the field in the second.

**Decisions**:

tasks

- In pr_info/steps/step_8.md (Docs list, around line 65), add docs/hub/data-inventory/hub-memory-and-settings.md and docs/hub/architecture.md. The step must add a `RowMemory.build_excerpt` row to the per-field table in hub-memory-and-settings.md (lines 24-31). It must also add `build_excerpt` to the RowMemory field list in architecture.md (line 74).

**Changes**:

applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
