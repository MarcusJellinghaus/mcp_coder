# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

`src/mcp_coder/hub/core/chart_layout.py:93` — medium — `_elbow` assumes the blocker's bar ends to the left of the blocked bar. That fails for dashed parent edges. Parent edges never move steps (Decision 10), so a parent's summary span often ends at or after the step of the issue it blocks. Example: epic #10 over steps 1–1 blocks #5, which is at step 1. The last segment then runs right to left across the target bar and the arrowhead lands inside it. No layout test covers a blocker bar that ends after the target starts.

`src/mcp_coder/hub/ui/chart_dialog.py:233` — low — Bars in a cycle get an orange (`cycle` colour) outline, but `notes_html` (`chart_dialog.py:129`) only explains the "(cycle)" text marker. The outline has no swatch or legend line, so "the window's legend explains every mark" is not fully met.

`src/mcp_coder/hub/ui/chart_dialog.py:392` — low — An existing dialog is reused only when the clicked key is in its stale `payload.members`. If two open charts' groups merge in a later snapshot, both refresh to the same group. Two windows then show one group, against "one per group" (Decision 3/16).

**Decisions**:

tasks

- Fix `_elbow` in src/mcp_coder/hub/core/chart_layout.py:93 so it handles a blocker bar that ends at or after the start of the blocked bar, as dashed parent edges can (e.g. epic #10 over steps 1–1 blocking #5 at step 1). Route the connector so the arrowhead stops at the target bar's left edge from outside, and never runs right to left across or into the target bar. Add a layout test in the chart_layout tests for a blocker bar that overlaps or ends after the target's start, and assert the final segment and the arrowhead end outside the target bar.
- Add the orange cycle outline used on bars at src/mcp_coder/hub/ui/chart_dialog.py:233 to the legend in `notes_html` (chart_dialog.py:129): give it a swatch or legend line in the `cycle` colour, saying the outline marks bars that are part of a dependency cycle, so the legend explains every mark. Update the dialog test that checks the legend content.
- Keep one chart window per group when groups merge (src/mcp_coder/hub/ui/chart_dialog.py:392). When a refresh would leave two open dialogs showing the same group (both stale `payload.members` now resolve to one group), keep one dialog and close the other, or bring the existing one to the front, so no two windows show the same group. Add a test where two open charts' groups merge in a later snapshot, and assert that only one dialog remains for the merged group.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
