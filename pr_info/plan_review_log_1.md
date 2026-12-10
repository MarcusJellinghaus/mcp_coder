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

## Round 2 — 2026-12-10

**Findings**:

pr_info/steps/step_2.md:71 — low — The Docs list leaves out `docs/hub/data-model.md:463` (the PR / branch row of the unknown-vs-empty table). That row says `branch_status` `not_found` / `ambiguous` gives an "empty cell with a why line". After this change the why-line appears only in the PR range, so add a short qualifier there.
pr_info/steps/step_2.md:88 — low — "Leave the other cells alone" keeps the meaning cell of the `pr_range` row in `docs/hub/data-inventory/status-label.md:39`, "status where the PR column applies". That is wrong once the PR column applies at every status. Reword it to "statuses that gate the branch why-line and the held rule".
pr_info/steps/step_1.md:7 — low — The prompt says to "see the new ones fail", but the new `"status-07 untrusted author"` and `"status-07 untrusted feedback"` cases already pass: those rules have no gate. Only the S07 / no-status `test_branch_not_resolved` variants and `"status-07 held problems ignored"` fail first. Say this in the prompt so the implementer doesn't try to make the untrusted cases fail.
pr_info/steps/summary.md:40 — low — The before/after measurement of the core and GraphQL budget is an acceptance criterion, but no step or tracker item owns it. It depends on someone remembering it when the PR is created. Add an entry to the `## Pull Request` section of `pr_info/TASK_TRACKER.md` (or a note in step 2) so it reaches the PR description.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (Docs list, ~line 71), add an edit for docs/hub/data-model.md:463, the PR / branch row of the unknown-vs-empty table. Add a short qualifier: `branch_status` `not_found` / `ambiguous` gives an empty cell with a why-line only when the status is in the PR range, and an empty cell without a why-line otherwise.
- In pr_info/steps/step_2.md (~line 88), replace 'Leave the other cells alone' with an instruction to reword the meaning cell of the `pr_range` row in docs/hub/data-inventory/status-label.md:39. Change it from 'status where the PR column applies' to 'statuses that gate the branch why-line and the held rule'.
- In pr_info/steps/step_1.md (~line 7), fix the 'see the new ones fail' prompt. State that only the S07 / no-status `test_branch_not_resolved` variants and `"status-07 held problems ignored"` are expected to fail first. Also state that the new `"status-07 untrusted author"` and `"status-07 untrusted feedback"` cases already pass, because those rules have no gate.
- Add an entry to the `## Pull Request` section of pr_info/TASK_TRACKER.md to measure the core and GraphQL API budget before and after the change and put the numbers in the PR description. This makes sure the acceptance criterion from pr_info/steps/summary.md:40 has an owner.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
