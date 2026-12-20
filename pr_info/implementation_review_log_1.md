# review-implementation review log 1

## Round 1 — 2026-12-20

**Findings**:

`src/mcp_coder/workflows/review/reviewer.py:312` — low — The new "run the checks the Fixes section … asks for (its check instructions and the tests of the code you changed)" text is also sent to plan-review fix turns (`test_reviewer.py` pins it for `REVIEW_PLAN`). The plan reviewer has no checks to run. That session's system prompt still carries the toolkit's `[check_instructions]`, which for mcp-tools-py says to run the full unit suite. A plan fix turn may read that as "its check instructions" and run tests. Adding the clause only when `config` is `REVIEW_IMPLEMENTATION` avoids this.
`src/mcp_coder/prompts/prompts.md:380` — low — The CI Fix prompt still says "Ensure all quality checks pass before finishing" (Rules) and "Repeat step 3-4 until all checks pass" (Task, line 371). The new override sentence only covers "the project's rules or the instructions above", and the Rules line sits below it. So the prompt still gives the fix turn conflicting directions about running the full suite.
`tests/workflows/review/test_reviewer.py:648` — low — The slot-filling test mocks both `get_prompt` and `resolve_prompt_slots`. No test renders the real "Review Implementation Reviewer" prompt through `_run_reviewer` and checks that no literal `[check_instructions]` reaches the LLM, which is what decision 3 is meant to prevent.

**Decisions**:

tasks

- In src/mcp_coder/workflows/review/reviewer.py around line 312, add the 'run the checks the Fixes section … asks for (its check instructions and the tests of the code you changed)' clause only when config is REVIEW_IMPLEMENTATION, so plan-review fix turns don't get it. Update tests/workflows/review/test_reviewer.py: keep the assertion that the clause is present for REVIEW_IMPLEMENTATION, and change the REVIEW_PLAN test to assert that the clause is absent.
- In src/mcp_coder/prompts/prompts.md, change the CI Fix prompt so it no longer conflicts with the targeted-tests instruction. Change the Task step at about line 371 ('Repeat step 3-4 until all checks pass') and the Rules line at about line 380 ('Ensure all quality checks pass before finishing') so they refer to the targeted checks and tests for the changed code, not all checks or the full suite. Alternatively, move the override sentence below the Rules section so it covers those lines too.
- Add a test in tests/workflows/review/test_reviewer.py that renders the real 'Review Implementation Reviewer' prompt through _run_reviewer, without mocking get_prompt or resolve_prompt_slots. Mock only the LLM call. Assert that the prompt sent to the LLM contains no literal '[check_instructions]' placeholder.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-20

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
