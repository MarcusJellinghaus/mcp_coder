# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

pr_info/steps/step_9.md:21 — medium — Step 9 makes kept rows greyed in every mode and ranked last (rank 6), but four existing doc statements contradict that and are not on the edit list: the `dimmed` row (~l.365) and `priority` "rank 1–5" row (~l.362) in `docs/hub/data-model.md`, the view-modes line (~l.73) in `docs/hub/architecture.md`, and the `context` / `dimmed` rows (~l.17, ~l.30) in `docs/hub/data-inventory/row-view.md`. Add them to WHAT. The step-9 check (search the four files for "merged", "last_pr", "RowMemory") will not find them.
pr_info/steps/step_8.md:47 — low — The issue's Decision says to pass the kept keys plus `ctx.active_keys`. The plan passes every scope row of the last snapshot instead, which in the All view is every open issue of the shown repos. That makes the `additional_issues` list much longer, and "no extra request" rests only on reasoning about `_needs_fetch` and cache timestamps. Limit it to scope rows that are in `ctx.active_keys` or closed: that matches the issue and needs no import from `rows`.

**Decisions**:

tasks

- In pr_info/steps/step_9.md, add the four contradicting doc statements to the WHAT list: the `dimmed` row (~l.365) and the `priority` "rank 1–5" row (~l.362) in docs/hub/data-model.md, the view-modes line (~l.73) in docs/hub/architecture.md, and the `context` / `dimmed` rows (~l.17, ~l.30) in docs/hub/data-inventory/row-view.md. Each must be updated to say that kept rows are greyed in every mode and ranked last (rank 6). Extend the step-9 check so it also searches for "dimmed", "rank" and the view-modes wording, so it catches these statements.
- In pr_info/steps/step_8.md (~l.47), follow the issue's Decision for `additional_issues`: pass only the scope rows of the last snapshot that are in `ctx.active_keys` or closed (the kept keys plus the active keys), not every scope row. Update the step's description and tests to match, and drop any import from `rows` that this makes unnecessary.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
