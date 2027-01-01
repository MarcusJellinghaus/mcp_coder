# review-plan review log 1

## Round 1 — 2027-01-01

**Findings**:

pr_info/steps/step_3.md:52 — medium — TESTS don't cover two of the places where 304 lines must leave the logged count: the `main` header (`N logged requests, K answered with 304`) and the logged column of `print_rhythm`. Add a `capsys` test with a 304 line that asserts both.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (TESTS), add a `capsys` test with a 304 line in the input that asserts 304 lines are left out of the logged count in both the `main` header (`N logged requests, K answered with 304`) and the logged column of `print_rhythm`.

**Changes**:

applied
applied
