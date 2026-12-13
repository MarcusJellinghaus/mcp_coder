# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_2.md:19 — medium — WHERE leaves out `docs/hub/architecture.md:97`. That line defines `ToggleKind` `filter` as "state shown by the pressed look", and the switch to ✓/✗ makes it wrong. Add it to Step 2's files and to the summary's Modified list.
pr_info/steps/step_6.md:36 — medium — `_marker_rect(self, option, index)` takes an outside `option`, but the issue says to compute it "like `link_rect`", which takes only `index` and builds its option from the view. The Step 6 test (line 107) never says where its option comes from, so the hit test checked there may not use the layout that `helpEvent` and paint use. Make it index-only like `link_rect`, sharing its option setup, or state exactly how the test builds the option.
pr_info/steps/step_6.md:116 — low — The paint tests only check that `grab()` raises nothing. Nothing tests the marker colour rule (selected → `HighlightedText`, dark → `dark_marker`, light → `marker`), and the Acceptance criteria require the "!" to be readable on selected rows and in both themes. Split it into a small `_marker_colour(opt, level)` helper and give it a parametrized test.

**Decisions**:

tasks

- In pr_info/steps/step_2.md WHERE (around line 19), add `docs/hub/architecture.md`: line 97 defines `ToggleKind` `filter` as "state shown by the pressed look", which the switch to ✓/✗ makes wrong. Say that Step 2 updates that definition to describe the ✓/✗ state. Add the file to the summary's Modified list too.
- In pr_info/steps/step_6.md (around line 36), make the marker hit-rect helper index-only like `link_rect`: `_marker_rect(self, index)`. It should build its style option from the view the same way `link_rect` does, sharing that setup, so `helpEvent`, paint and the hit test use the same layout. Change the Step 6 test (around line 107) to call it with only an index.
- In pr_info/steps/step_6.md (around line 116), split the marker colour choice into a small helper, `_marker_colour(opt, level)`. Selected rows get `HighlightedText`, dark theme gets `dark_marker`, light theme gets `marker`. Have paint call the helper, and add a parametrized test that covers all three cases.

**Changes**:

applied
applied
applied
applied
