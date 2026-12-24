# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

pr_info/steps/step_1.md:55 — medium — The algorithm says a failed comment after a successful close (`add_comment` returns id 0, or raises) logs a plain warning without the `close it by hand` phrase. No TESTS item covers this, so nothing checks that this warning stays apart from the failed-close warning that `/epic_run` matches.
pr_info/steps/step_3.md:53 — low — Issue scope 6 asks to update "the notes on merges into a non-default base", but the edit list skips the Final-round note in `.claude/skills/epic_run/SKILL.md:113` ("also one at `status-99:merged` (merged into a non-default base)"). That note should say that such blockers are now normally closed, and that the rule applies only when the close did not happen.

**Decisions**:

tasks

- In pr_info/steps/step_1.md TESTS section (near line 55), add a test item for a close that succeeds followed by a failed comment (add_comment returns id 0, and add_comment raises). The test must assert that the logged warning is a plain warning and does NOT contain the 'close it by hand' phrase, so it stays separate from the failed-close warning that /epic_run matches.
- In pr_info/steps/step_3.md edit list (near line 53), add an edit for the Final-round note in .claude/skills/epic_run/SKILL.md:113 ('also one at status-99:merged (merged into a non-default base)'). The edit must say that such blockers are now normally closed after the merge, and that the rule applies only when the close did not happen.

**Changes**:

applied
applied
applied
