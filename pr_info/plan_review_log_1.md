# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

`pr_info/steps/step_1.md:70` — medium — The Docs list leaves out `docs/hub/data-model.md:253`. That is the `pr_range` row of the §4.x status table, and its "Shown as" cell still says "PR source selection". After step 1 this is wrong, because the range now gates only the `no PR: branch …` why-line and the held rule. Add this row to step 1's doc edits, with the same new wording as the `status-label.md` `pr_range` row.

`pr_info/steps/summary.md:65` — low — The steps are in the wrong order. Step 1 widens the selection before step 2 adds the range gates, so the step-1 commit shows the `no PR: branch …` why-line and the `held: automation won't handle …` RED on early-status rows. The summary itself says step 2's code doesn't need step 1, so swap the two steps (gates first, then the selection) and every commit behaves correctly.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (Docs list, ~line 70), add an edit for the `pr_range` row of the §4.x status table at docs/hub/data-model.md:253. Its 'Shown as' cell must stop saying 'PR source selection' and use the same new wording as the `pr_range` row in status-label.md: the range now gates only the `no PR: branch …` why-line and the held rule.
- Swap the order of steps 1 and 2 so the range gates (current step 2) land before the widened PR selection (current step 1). That way the `no PR: branch …` why-line and the `held: automation won't handle …` RED never show on early-status rows in an intermediate commit. Rename or renumber the step files to match, and update pr_info/steps/summary.md (around line 65) and any cross-references between the steps.

**Changes**:

applied
applied
applied
