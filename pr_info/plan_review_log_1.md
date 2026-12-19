# review-plan review log 1

## Round 1 — 2026-12-19

**Findings**:

`pr_info/steps/step_6.md:38` — low — `analyse_issue` gets a separate `auto_approve` flag, but step 2 already picks `ANALYSE_ISSUE_AUTO` from that same flag, so the mode lives in two places that could disagree. Derive it from `run.definition` instead (KISS, one source of truth).
`pr_info/steps/step_6.md:47` — low — Only `get_comments_or_raise` is mapped to None → `11q`. `IssueManager(...)` is created outside that guard, so if it raises, the run aborts to `11f` after the body was written. The issue says a failed second read must give `11q`, not an abort; put the manager creation inside the same guard.
`pr_info/steps/step_9.md:29` — low — `docs/cli-reference.md` is already at 729 lines and this row adds four items (option, statuses, dispatched workflow, generated files). The 750-line check could fail here, but the step only names `docs/repository-setup/github.md` as near the limit; name this file too.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 38), remove the separate `auto_approve` flag passed to `analyse_issue`; derive the auto-approve mode from `run.definition` (the same source step 2 uses to pick `ANALYSE_ISSUE_AUTO`) so the mode has a single source of truth.
- In pr_info/steps/step_6.md (around line 47), move the `IssueManager(...)` creation inside the same guard as `get_comments_or_raise`, so a failure in either during the second read maps to None → status `11q` rather than aborting to `11f`; state in the step's tests that a raising `IssueManager` constructor yields `11q`.

**Changes**:

applied
applied
applied
