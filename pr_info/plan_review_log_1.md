# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

`pr_info/steps/step_7.md:69` — medium — While Jenkins is unreachable, the tooltip shows the history from the last successful poll. Polls that fail during the outage are not counted until Jenkins answers again, so the tooltip can read `Failed polls: 0 of 30` in the middle of an outage. The issue asks for the error plus the statistics with "failed polls among them". `summary.md:47-50` accepts this gap on its own, without the issue allowing it. Fix it (e.g. publish the history in a way the footer can read during the outage), or at least label the lines "as of last OK <time>" and record the deviation as a question for the issue author.
`pr_info/steps/step_9.md:48` — medium — Adding three more `if` branches to `_session_action` pushes it past the project's complexity limit (C901, max 15; the function already has about 13–14 branches). A `# noqa: C901` is not allowed. The plan should put the new check in a helper, e.g. `_closed_stale_action(...) -> Next | None`, called just before `if reopenable:`.
`pr_info/steps/summary.md:4` — low — The summary says the steps do not depend on each other and can run in any order. Step 6 needs `paint_square`, `paint_mark` and `MARKS` from step 5 (`step_6.md:13`). State that step 6 must follow step 5.
`pr_info/steps/step_5.md:84` — low — The test expects corner pixel (0, 0) to be fully transparent. At 16 px the corner radius is 2.56, so an antialiased rounded rectangle still partly covers that pixel and the exact check would fail. Either specify that the square is drawn without antialiasing, or test for alpha below a threshold.

**Decisions**:

tasks

- In pr_info/steps/step_7.md (around line 69) and pr_info/steps/summary.md:47-50: change the plan so polls that fail during a Jenkins outage are recorded in the poll history, and the footer/tooltip reads that history while Jenkins is unreachable. The tooltip must then show the error together with current statistics, including the failed polls. Remove the statement in summary.md that accepts the gap, and add a test case: N failed polls during an outage -> tooltip shows 'Failed polls: N of M'.
- In pr_info/steps/step_9.md (around line 48): do not add the three new `if` branches inline in `_session_action`. Specify a helper `_closed_stale_action(...) -> Next | None` that holds the new check and is called just before `if reopenable:`, so `_session_action` stays under the C901 limit without a `# noqa`. Add unit tests for the helper.
- In pr_info/steps/summary.md:4: replace the claim that the steps are independent and can run in any order. State that step 6 depends on step 5, because it uses `paint_square`, `paint_mark` and `MARKS`.
- In pr_info/steps/step_5.md (around line 84): change the corner-pixel test so it checks that the alpha at (0, 0) is below a stated threshold, instead of requiring exact full transparency. An antialiased rounded rectangle with a 2.56 px radius at 16 px still partly covers that pixel.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

`pr_info/steps/step_7.md:34` — medium — The new `PollHistory` is a live, mutable object placed inside the published `JenkinsExecutors` fact. This breaks the rule "the engine produces an immutable snapshot" (`docs/hub/architecture.md:68`): a snapshot that was already delivered changes when the source writes to the history. The plan never names this as a deliberate exception. Record it in `architecture.md` and `data-model.md`, both already on step 7's doc list, and say why: a failed poll cannot publish a new value. Without that, the next reader will "fix" it back to an immutable value.
`pr_info/steps/step_8.md:41` — low — An open session whose issue carries an ignore label (`is_blocked`) and has moved to a failure status still reads `continue in VS Code`. The reason: `is_stale` is never computed for label-blocked issues (`assessment.py:500`), and `is_ineligible` is false. The issue wants "every other open session of a failure status" to read `new problem — type /check_branch_status <N> in the session`. Either list this case as a known gap in step 8 or summary "Decisions", or explain why it cannot occur.

**Decisions**:

tasks

- In pr_info/steps/step_7.md (around line 34): add to step 7's changes for docs/hub/architecture.md and docs/hub/data-model.md a note that the `PollHistory` inside the published `JenkinsExecutors` fact is a deliberate, mutable exception to the immutable-snapshot rule. Give the reason: a failed poll cannot publish a new value, so the footer has to read the live history during an outage. Also name this exception in the summary's 'Decisions' section.
- In pr_info/steps/step_8.md (around line 41) or the summary's 'Decisions' section: cover the case of an open session whose issue carries an ignore label (`is_blocked`) and is in a failure status. `is_stale` is not computed for it, so it still reads `continue in VS Code` instead of `new problem — type /check_branch_status <N> in the session`. Either explain why this case cannot occur, or record it as a known gap and a question for the issue author.

**Changes**:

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
