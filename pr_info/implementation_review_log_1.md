# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

`src/mcp_coder/hub/ui/tree_model.py:111` — low — `NEXT_ACTION_HEADER_TIP` hard-codes "!" instead of using `ATTENTION_MARKER` (`hub/core/notify.py:18`). Decision 18 makes that constant the one source of the glyph, and `legend.py` already builds its text from it.
`src/mcp_coder/hub/ui/legend.py:58` — low — The Jenkins swatches (`JENKINS_CELLS`) are labelled waiting / running / success / failed, but nothing checks these states against the Jenkins column's real state-to-colour mapping in `hub/core/columns/jenkins.py`.
`src/mcp_coder/hub/core/ui_registry.py:81` — low — The Unassigned tooltip leaves out that pinned and starred rows stay visible while View → Pinned & starred group is on. `_passes` exempts those rows from all three Show buttons (`filters.py:171`), and the Bot and Human tooltips do mention it.

**Decisions**:

tasks

- In src/mcp_coder/hub/ui/tree_model.py:111, build NEXT_ACTION_HEADER_TIP from ATTENTION_MARKER (imported from mcp_coder.hub.core.notify) instead of a hard-coded "!", the same way legend.py builds its text.
- Add a unit test that checks every state in legend.py's JENKINS_CELLS (waiting / running / success / failed) against the Jenkins column's state-to-colour mapping in hub/core/columns/jenkins.py. The test must fail if a label or colour drifts from what the column actually paints. If the mapping is exposed, derive JENKINS_CELLS from it instead.
- In src/mcp_coder/hub/core/ui_registry.py:81, extend the Unassigned Show-button tooltip to say that pinned and starred rows stay visible while View → Pinned & starred group is on. Match the wording of the Bot and Human tooltips. Update any test that asserts the tooltip text.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

`src/mcp_coder/hub/core/publish.py:390` — low — Publish works out the hidden-by-Show count as `len(scope_rows) - len(shown_rows)` and never calls `count_hidden_by_show`. Decision 15 says publish and diagnostics' `_hidden_rows` share that one helper, so there are now two code paths for the same number. The `HubSnapshot.hidden_by_show` docstring (`model.py:351`) also names a helper that publish does not call.
`src/mcp_coder/hub/core/filters.py:228` — low — `apply_filters` has no production caller now that publish uses `apply_show` + `apply_column_filters`; only tests still call it. This branch created that dead code: remove it and point its tests at the two new functions, or have publish call it again.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/publish.py:390, get the hidden-by-Show count from count_hidden_by_show instead of len(scope_rows) - len(shown_rows), so publish and diagnostics' _hidden_rows share one helper (Decision 15). Check that the HubSnapshot.hidden_by_show docstring at model.py:351 names the helper publish now calls, and keep or adjust the tests that cover the count.
- Remove apply_filters from src/mcp_coder/hub/core/filters.py:228, since it has no production caller. Move its tests to apply_show + apply_column_filters, keeping the behaviour they cover, and delete tests that only duplicate existing coverage of those two functions. Also drop any leftover re-exports or references to apply_filters.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
