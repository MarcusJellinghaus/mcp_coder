# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

`pr_info/steps/summary.md:62` — medium — Summary decision 5 says the logs of failed and stalled builds are "saved and scanned". Step 1 (`pr_info/steps/step_1.md:41`) writes the `--log-dir` rule as "from the log cache". Both contradict #1876 decision 8 and #1873 decision 9: `LogCache` stores finished builds only, so a stalled build's saved file is #1873's 20-line tail, which is never scanned. The contract should give stalled builds the tail rule.

`pr_info/steps/step_2.md:32` — medium — The start check "reports the newest build's bad end as `problem`" and "applies the label rule". Under #1872 decision 3, a build that finished before start gets no log read. So the start-check `problem` has no `log:` block, no `  label:` line and no saved log, and its label must come from the GitHub read instead of the newest build's log label. The old start check took that label from the log (`test_first_check_applies_the_label_of_the_newest_build`). No `WX-nn` covers this; summary decision 5 only records the missing log read for `--since`.

`pr_info/steps/step_1.md:54` — medium — The `WX-nn` sources are limited to "Findings b" and decisions 2, 8, 9, 11, 12 and 13. #1899's constraints say that "the contract (#1875) records the effect" of switching `LAUNCH_PREVIEW` off: no launch status rows, so `select_active` picks nothing from `status_rows` and `_launch_action` changes. They also say launch toggles are read from `hub.json` only at construction. Without these as sources, both differences can be left out.

`pr_info/steps/summary.md:48` — medium — The default "unnamed waiting executor build counts as the step queued → engine change in #1876" rests on #1874's statement that the hub counts only queue items, which #1874 itself marks as analytical and unverified. The change would also alter the hub UI's M1, and #1876's decisions don't list it. Step 2 line 39 should require checking `hub/core/assess/jenkins_mismatch.py` before the scenario and its status are written.

`pr_info/steps/step_3.md:19` — low — `test_watch_issues.py` gets "one grouped row" but also `logs-only` for the no-token and no-section tests. One row can't carry both, so the rows won't add up to the file's count in completeness check 4. Either split the file into two grouped rows with their counts, or say which reason the single row carries.

`pr_info/steps/step_1.md:50` — low — "An `Error:` on the first listing → exit 3" copies today's rule. In the hub-based watch, a Jenkins error is a `JENKINS` fact error, and the 5-min window is a front-end timer. The step should decide whether a failing first poll exits 3 at once or goes through the window, and add a `WX-nn` row if that differs from today.

`pr_info/steps/step_3.md:41` — low — The exit-2 "not in the issue cache" scenario leaves out #1876's constraint that an issue-cache error must not give exit 2. The start gate opens on a source error too. Add the negative case to the scenario.

**Decisions**:

tasks

- In pr_info/steps/summary.md:62 (decision 5) and pr_info/steps/step_1.md:41 (the `--log-dir` rule), separate finished builds from stalled ones, as #1876 decision 8 and #1873 decision 9 require. Failed (finished) builds: the log comes from `LogCache` and is scanned. Stalled builds: the saved file is the 20-line tail from #1873 and is not scanned. Write the tail rule for stalled builds into the contract text.
- In pr_info/steps/step_2.md:32, rewrite the start-check `problem` scenario to follow #1872 decision 3. A build that finished before start gets no log read, so the scenario has no `log:` block, no `  label:` line and no saved log, and the label comes from the GitHub read. Add a `WX-nn` deliberate-difference row recording that the old start check took the label from the newest build's log (`test_first_check_applies_the_label_of_the_newest_build`), and update summary decision 5 so it covers the start check as well as `--since`.
- In pr_info/steps/step_1.md:54, add #1899's constraints to the `WX-nn` sources. First: with `LAUNCH_PREVIEW` off there are no launch status rows, so `select_active` picks nothing from `status_rows` and `_launch_action` changes. Second: launch toggles are read from `hub.json` only at construction. Make sure each effect gets a `WX-nn` row.
- In pr_info/steps/step_2.md:39, before the scenario and its status are written, require a check of `hub/core/assess/jenkins_mismatch.py` to confirm whether the hub counts only queue items. In pr_info/steps/summary.md:48, mark the default 'unnamed waiting executor build counts as the step queued → engine change in #1876' as depending on that check, and say it would also change the hub UI's M1.
- In pr_info/steps/step_3.md:19, split `test_watch_issues.py` into separate grouped rows by reason: one for the `logs-only` no-token and no-section tests, one for the rest. Give each row its test count so the rows add up to the file's total in completeness check 4.
- In pr_info/steps/step_1.md:50, decide whether a failing first poll (a `JENKINS` fact error in the hub-based watch) exits 3 at once or runs through the 5-min front-end window. State the rule, and add a `WX-nn` row if it differs from today's 'An `Error:` on the first listing → exit 3'.
- In pr_info/steps/step_3.md:41, add the negative case to the exit-2 'not in the issue cache' scenario: per #1876, an issue-cache source error must not give exit 2, and the start gate opens on a source error.

**Changes**:

applied
applied
applied
applied
applied
applied
applied: a Jenkins error on the first poll now runs through the 5-min window and ends RESULT: jenkins-error, exit 3; it gets an accepted WX-nn row
applied
