# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

`pr_info/steps/step_2.md:53` — low — The skip clause (if a TESTS entry can't be run: skip it, write no `.blocked.txt`, still tick the sub-task) has no test pinning it. `_STEP_TESTS_PRECEDENCE` pins only the first sentence of the paragraph, so this decision from the issue could be lost without any test failing. Consider pinning the clause, for example "that is not a block, write no `.blocked.txt`", as a second entry for the implement prompt in `_TESTS_ITEM_PINS`.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 53), add a second implement-prompt entry to `_TESTS_ITEM_PINS` that pins the skip clause, e.g. the phrase "that is not a block, write no `.blocked.txt`". The test then fails if the rule is dropped. The rule: when a TESTS entry can't be run, skip it, write no `.blocked.txt`, and still tick the sub-task.

**Changes**:

applied
applied

## Round 2 — 2026-12-21

**Findings**:

`pr_info/steps/step_2.md:53` — medium — No test pins the new bullet that tells the implement prompt to read the step file ("Read the step file for the tracker's current `### Step N` (`pr_info/steps/step_N.md`)…"). This bullet is how the implement LLM finds TESTS at all (issue: "How the implement LLM finds TESTS"; acceptance: "The implementation prompt references them"). If someone reverts it to "Read linked files … if referenced", no test fails, because `_STEP_TESTS_PRECEDENCE` and `_STEP_TESTS_SKIP` still match. Fix: add a third implement-prompt entry to `_TESTS_ITEM_PINS` (step_2.md:45-49), for example `"(`pr_info/steps/step_N.md`), if it exists, and run the tests its TESTS item names"`.

**Decisions**:

tasks

- In pr_info/steps/step_2.md, add a third implement-prompt entry to `_TESTS_ITEM_PINS` (lines 45-49). It must pin the bullet that tells the implement LLM to read the current step's file, e.g. the phrase "(`pr_info/steps/step_N.md`), if it exists, and run the tests its TESTS item names". The test then fails if that bullet goes back to the generic "Read linked files … if referenced" wording.

**Changes**:

applied
applied

## Round 3 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
