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

## Round 2 — 2026-12-12

**Findings**:

`pr_info/steps/step_6.md:84` — medium — Final acceptance check 4 lists what the compact diff may contain and says to write `.blocked.txt` if anything else shows. The list leaves out three edits the issue allows: the deletion of the local `BASE_URL`, `FIXTURE_ERROR` and `_response` in `test_diagnostics.py`, and the two intentional copies of `full_labels_config` (step 2) and `MALFORMED_TOML` (step 5). In a diff, a copy is an addition with no matching deletion, and a dropped copy is a deletion with no matching addition. A literal reading therefore blocks the final step. Add these three edits to the list.
`pr_info/steps/step_6.md:45` — low — "They are byte-identical to the conftest ones" contradicts the round-1 precondition at `pr_info/steps/step_6.md:14-16`, which says only the assignments and `_response` must match because the comments differ. The local `FIXTURE_ERROR` has the comment "The single sentence the hostile fixture must yield." and the conftest one does not. Change the sentence to "equivalent (assignments match)".

**Decisions**:

tasks

- In pr_info/steps/step_6.md:84 (final acceptance check 4), extend the list of allowed diff contents with: the removal of the local BASE_URL, FIXTURE_ERROR and _response from test_diagnostics.py; the intentional copy of full_labels_config (step 2); and the intentional copy of MALFORMED_TOML (step 5). Without these, a literal reading blocks the final step.
- In pr_info/steps/step_6.md:45, replace 'They are byte-identical to the conftest ones' with wording that matches the precondition at lines 14-16: they are equivalent, meaning the assignments and _response match (comments may differ).

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-12

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
