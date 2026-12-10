# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

`pr_info/steps/summary.md:63` — medium — The issue says to implement after #1721 merges, but the plan says step 2 is "written to work with or without" #1721. #1721 is still at `status-06:implementing`. Step 2 rewrites text that #1721 also rewrites: the `filters.py` module docstring ("three predicates with a favourites exemption"), the `_passes` docstring, and the Show-filter exemption sentence at `docs/hub/data-model.md:158`, which #1721 is told to revise. This will cause rebase conflicts. Step 2 should either wait until #1721 has merged or say to rebase onto it first.
`pr_info/steps/step_1.md:104` — low — This "full-pipeline case" overlaps the existing `test_assign_to_a_human` in `tests/hub/core/assess/test_next_action.py:634`. Extend that test with the YELLOW and `UNOWNED_REASON` assertions instead of adding a near-duplicate.
`pr_info/steps/step_2.md:43` — low — The issue's acceptance includes the tray ("yellow only when no red row; no count, no notification") and asks for "unit tests for each case". No step tests it. One parametrised case in the `notify` tests, a yellow unowned row with and without a red row checked through `worst_level` and `attention_count`, would cover it with no code change.

**Decisions**:

tasks

- In pr_info/steps/summary.md (around line 63) and pr_info/steps/step_2.md, remove the 'written to work with or without #1721' wording. State that step 2 must not start until #1721 has merged, and that the branch must first be rebased onto main with #1721 included. Then revise the filters.py module docstring, the _passes docstring and the Show-filter exemption sentence in docs/hub/data-model.md on top of #1721's wording, not the current text.
- In pr_info/steps/step_1.md (around line 104), replace the new 'full-pipeline case' test with an instruction to extend the existing test_assign_to_a_human in tests/hub/core/assess/test_next_action.py with the YELLOW level and UNOWNED_REASON assertions. Do not add a near-duplicate test.
- In pr_info/steps/step_2.md (around line 43), add one parametrised test to the notify tests covering the tray acceptance criterion. Use a yellow unowned row with a red row and without one. Assert through worst_level that the tray is yellow only when no red row is present, and through attention_count that the unowned row adds no count and triggers no notification.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

Plan review for #1730, round 2: no critical, high or medium findings, and no plan files were changed.

pr_info/steps/step_2.md:79 — low — The tray test's "with a red row" case builds two `make_row(...)` rows without saying to give them different `key=` values. Both would default to `(owner/repo, 1)`, and `notify.compared_rows` keys rows by `row.key`, so the yellow row would silently disappear from the comparison. The expected `RED` / `1` would then pass without testing the unowned row. The step should require distinct keys.
pr_info/steps/step_2.md:74 — low — The tray acceptance test only exercises the yellow level from step 1 and `notify.py`, which is unchanged. It does not depend on #1721. Putting it in step 2 means it waits on the #1721 prerequisite for no reason; it belongs in step 1.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 79), require distinct key= values in the tray test's 'with a red row' case for the yellow unowned row and the red row, e.g. issue numbers 1 and 2. Otherwise notify.compared_rows collapses them by row.key and the yellow row is never compared.

**Changes**:

applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
