# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

`pr_info/steps/step_1.md:122` — medium — The `several_matches` case can't catch a wrong tie-break. The smallest linked key (5) and the smallest group key (min of 4 and 7 = 4) both give `2 → 4`, so a version that picks the smallest group key, or the first link found, also passes. Rule 3 / Decision 7 says the smallest linked `IssueKey` wins. Use data where the two disagree, e.g. put 5 under epic 9 and leave 7 alone: the correct answer is `2 → 9`, while picking the smallest group key would give 7.
`pr_info/steps/step_1.md:88` — low — If a parent loop runs through an open issue (closed 1 `parent=2`, open 2 `parent=1`), the walk applies rule 1 and returns `components[2]`. The issue says closed issues on a parent loop skip rules 1 and 2. Either check `seen` before applying rule 1, or note that this case is accepted.
`pr_info/steps/step_1.md:62` — low — `parent_of` is computed over all issues, and `_children` builds the same parent map again (`by_parent`). The spelling is in one place, but the map is built twice. Build `parent_of` once in `build_work_groups` and pass it to `_children` (DRY; matches the issue's single-pass constraint).

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 122), change the `several_matches` test data so that picking the smallest linked IssueKey gives a different result from picking the smallest group key or the first link found. Example: put linked issue 5 under epic 9 and leave 7 alone, so the expected result is `2 → 9`. Picking the smallest group key would give 7. Update the expected assertion to match.
- In pr_info/steps/step_1.md (around line 88), make the walk check `seen` before it applies rule 1. A closed issue on a parent loop that runs through an open issue (closed 1 `parent=2`, open 2 `parent=1`) must then skip rules 1 and 2, as the issue requires. Add a test case for this loop.

**Changes**:

applied
applied
applied — a seen check before rule 1 can't catch this loop: the walk reaches open parent 2, and so rule 1, before it gets back to 1. The step now finds loop members first, in one linear pass (_loop_members), and a closed issue on a loop skips rules 1 and 2. Added the test "parent loop through an open issue" ({1: 1, 3: 1}, same result in both issue orders). Updated summary.md to match.
