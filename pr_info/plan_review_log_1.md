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

## Round 2 — 2026-12-25

**Findings**:

pr_info/steps/step_2.md:18 — medium — The CI file-size check (`check file-size --max-lines 750`) is not mentioned. `docs/repository-setup/github.md` already has 746 lines and `docs/cli-reference.md` has 745, so the new Epic Branches rules (blocked by the epic, dropped epic, multi-repo) and the `merge-pr` sentence can push them over 750. The step should extend the existing numbered items and table rows in place rather than add new paragraphs, and its TESTS item should list the file-size check.
pr_info/steps/step_1.md:81 — low — The first paragraph of the `hub/core/actions/merge.py` module docstring says only `merged` / `merge_failed` write a label, and only `merge_failed` writes a comment. After this change that is wrong for `MERGE` too, because `squash_merge` now closes the issue and comments on it. The plan only rewords the `MERGE_PR` paragraph and `_run_pr`.
pr_info/steps/step_3.md:68 — low — In "Writes outside the flow", the exception is attached only to "closing … an issue". The clause "writes in another repo beyond … the `merge-pr` merge and `status-99:merged` after it" also needs the close and comment that `merge-pr --repo` now makes in a sibling repo. Otherwise those writes still read as needing the user.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (near line 18), note that CI enforces `check file-size --max-lines 750` and that docs/repository-setup/github.md (746 lines) and docs/cli-reference.md (745 lines) are close to it. Tell the step to fit the new Epic Branches rules (blocked by the epic, dropped epic, multi-repo) and the `merge-pr` sentence into the existing numbered items and table rows instead of adding new paragraphs. Add the file-size check to the step's TESTS item.
- In pr_info/steps/step_1.md (near line 81), add an edit to the first paragraph of the hub/core/actions/merge.py module docstring. It must say that `MERGE` (via `squash_merge`) now also closes the issue and comments on it, so the docstring no longer claims that only `merged`/`merge_failed` write a label and only `merge_failed` writes a comment.
- In pr_info/steps/step_3.md (near line 68), extend the 'Writes outside the flow' edit so the cross-repo exception ('writes in another repo beyond … the `merge-pr` merge and `status-99:merged` after it') also covers the issue close and comment that `merge-pr --repo` now makes in a sibling repo.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
