# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

`pr_info/steps/summary.md:50` — low — Step 2 makes three one-line doc edits in its own commit. The planning principles say to merge tiny steps, so fold it into step 1 as a single commit.
`pr_info/steps/step_2.md:41` — low — In D2 the list-mode parenthetical sits right before "in epic order and gated by native blockers", so the sentence reads as if list mode runs in epic order. Move the parenthetical to the end of the clause, or give it its own short sentence.

**Decisions**:

tasks

- Merge step 2 into step 1 so they land as one commit: move step_2.md's three one-line doc edits into step_1.md, delete pr_info/steps/step_2.md, renumber any later steps, and update the step list in pr_info/steps/summary.md (around line 50).
- In the D2 doc edit (pr_info/steps/step_2.md:41, or wherever it lands after the merge), reword the sentence so that 'in epic order and gated by native blockers' applies only to epic mode. Either move the list-mode parenthetical to the end of the clause or make it a short sentence of its own.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`pr_info/steps/step_1.md:68` — medium — E4 replaces both copies of the journal-read parenthetical (`replace_all`), and E11 (`pr_info/steps/step_1.md:130`) then asks for that same replacement in "Logs" again. By then that anchor is gone, so the rule at `pr_info/steps/step_1.md:21` ("anchor not found → write `.blocked.txt` and stop") would stop the implementation partway. Fix: say once that both copies are replaced, and mark E11's item as already done by E4.
`pr_info/steps/step_1.md:124` — medium — The run key is built from "the first entry", but the plan never says which list that means. After `drop <first entry>` or a re-ordered resume, the first entry of the current list changes. If the key follows it, the resume looks for a different journal, Bash log and run folder, and silently starts a new run. Fix: say the run key comes from the first entry of the starting list (the journal's `list` line) and never changes on `add` / `drop`.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, settle the E4/E11 overlap (lines 68 and 130). E4 already replaces both copies of the journal-read parenthetical with replace_all, so state that in E4. Then remove the duplicate replacement from E11's 'Logs' item, or mark it as done by E4, so the anchor-not-found rule at line 21 cannot halt the implementation.
- In pr_info/steps/step_1.md around line 124, state that the run key is derived from the first entry of the starting list, as recorded in the journal's `list` line. Also state that the key never changes on `add`, `drop` or a re-ordered resume, so resume finds the same journal, Bash log and run folder.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
