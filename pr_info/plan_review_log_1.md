# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

pr_info/steps/step_5.md:52 — medium — The painting test can't fail against the old behaviour. Plain Fusion already draws an arrow when `State_Children` is set and nothing for leaves, so both assertions pass without `BranchArrowStyle`. This leaves "sized to the font" unchecked at the `drawPrimitive` level, for example if it passes the wrong font height to `triangle`. Assert the painted extent instead: it should be larger than Fusion's 4×8 px, or grow with the option's font, or be a filled triangle.

pr_info/steps/step_3.md:84 — low — "A later snapshot (refresh) keeps the collapse" only tests something if that snapshot changes the structure, for example by adding a row as `test_user_collapse_is_respected_on_later_snapshots` does. A refresh without structural change emits no `layoutChanged`, so the test would pass whatever the code does. State that the refresh must be structural.

pr_info/steps/step_3.md:7 — low — Step 3 bundles a lot: the pure `prune_collapsed` with its unit tests, `TreeExpansion`, the window wiring for save and reset, removing `favourites.py`, moving the tests, and about 10 new window tests. `prune_collapsed` has no dependencies and could be its own step before step 3, which keeps step 3 within one commit cycle.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 52), change the painting test so it fails against plain Fusion behaviour. Do not stop at checking that an arrow is drawn for State_Children and nothing for leaves. Also assert that the painted arrow extent is larger than Fusion's 4x8 px, or that it grows with the option's font size (paint with two font sizes and compare). This checks that `drawPrimitive` passes the font height to `triangle`.
- In pr_info/steps/step_3.md (around line 84), require a structural change in the test case 'A later snapshot (refresh) keeps the collapse', for example adding a row as `test_user_collapse_is_respected_on_later_snapshots` does. Without one, no `layoutChanged` is emitted and the test passes no matter what the code does. Note this explicitly in the step text.

**Changes**:

applied
applied
applied
