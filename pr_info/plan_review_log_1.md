# review-plan review log 1

## Round 1 — 2026-12-12

**Findings**:

pr_info/steps/step_1.md:187 — medium — Step 1 is the only step that changes source, but its "Done when" runs only `tests/hub/core/test_engine*.py`. It leaves out four checks that apply to step 1: the `hub_ui_integration` tests the issue requires (UI callers reach the moved methods through `HubEngineLike` / `ToggleTarget`), the full unit suite, pylint R0401 (the no-import-cycle constraint for `engine_publish.py` / `engine_commands.py`), and the compact-diff "only moves" check. Step 2, which only moves tests, does list the integration and full-suite runs (step_2.md:137).

pr_info/steps/step_1.md:90 — low — Several names in the "Expected imports" lists are grouped under the wrong module: `HubOptions` is under `.publish` (it is in `.options`), `RepoRegistry` under `.rows.favourites` (it is in `.repos`), `LOCAL_FAVOURITES_KEY` under `.filters` (it is in `.favourite_entries`, line 133–137), and `ColumnSpec` under `.engine_actions` (it is in `.columns.base`). The implementer should copy the import lines from `engine.py`'s current imports, not from these lists.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, extend the "Done when" section (around line 187) so it also requires: the hub_ui_integration tests passing (UI callers reach the moved methods through HubEngineLike / ToggleTarget), the full unit suite passing, a pylint R0401 (cyclic-import) check with no findings for engine_publish.py / engine_commands.py, and a compact-diff review confirming the source change only moves code. Use step_2.md:137 as the model for the integration and full-suite entries.
- In pr_info/steps/step_1.md, fix the "Expected imports" lists (around line 90 and lines 133-137) so each name is listed under the module it is defined in: HubOptions under .options (not .publish), RepoRegistry under .repos (not .rows.favourites), LOCAL_FAVOURITES_KEY under .favourite_entries (not .filters), and ColumnSpec under .columns.base (not .engine_actions). Also add a note telling the implementer to take import lines from engine.py's current imports.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-12

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
