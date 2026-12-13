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
