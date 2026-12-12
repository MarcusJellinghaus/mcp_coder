# review-plan review log 1

## Round 1 — 2026-12-12

**Findings**:

`pr_info/steps/step_6.md:82` — medium — Acceptance check 4 diffs the whole branch against the base and blocks if "anything else shows". The branch diff always includes the committed `pr_info/` plan and tracker files, so a literal reading always writes `.blocked.txt`. Limit the diff to `tests/` (pathspec) or exclude `pr_info/` explicitly.
`pr_info/steps/summary.md:45` — low — The rule that `git status` may show "only the step's files changed" (repeated in each step's HOW, e.g. `pr_info/steps/step_1.md:40`) does not exempt `pr_info/TASK_TRACKER.md`. The implement workflow edits that file, so the check can block for no reason. Limit the check to `tests/`.
`pr_info/steps/step_6.md:33` — low — "Do not run the ruff fix on the conftest" conflicts with `pr_info/steps/step_6.md:62`, which runs `run_ruff_fix(select=["F401"], target_directories=["tests/jenkins_operations"])` and so includes `conftest.py`. It is harmless because the conftest imports stay used and the aliased re-exports are exempt, but the instructions should not contradict each other: drop the sentence or scope the fix to the two test files.
`pr_info/steps/step_6.md:13` — low — The precondition says the local `FIXTURE_ERROR` must be "byte-identical" to the conftest one. The assignment lines match, but the comment above each differs, so a strict compare could block for no reason. Say that only the assignment statements and the `_response` function must match.

**Decisions**:

tasks

- In pr_info/steps/step_6.md:82 (acceptance check 4), restrict the branch-vs-base diff to the tests/ pathspec (or explicitly exclude pr_info/) so the committed plan and tracker files do not trigger a .blocked.txt.
- In pr_info/steps/summary.md:45 and every step's HOW section that repeats the 'only the step's files changed' git status rule (e.g. pr_info/steps/step_1.md:40), limit the check to changes under tests/ so edits to pr_info/TASK_TRACKER.md do not block.
- Resolve the contradiction in pr_info/steps/step_6.md: either drop the 'Do not run the ruff fix on the conftest' sentence at line 33, or scope the run_ruff_fix call at line 62 to the two test files instead of the whole tests/jenkins_operations directory.
- In pr_info/steps/step_6.md:13, replace the 'byte-identical' precondition with a requirement that only the FIXTURE_ERROR assignment statements and the _response function match the conftest versions (comments may differ).

**Changes**:

applied
applied
applied
applied
applied
