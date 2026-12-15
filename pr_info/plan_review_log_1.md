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

## Round 2 — 2026-12-15

**Findings**:

`pr_info/steps/step_2.md:40` — high — The `  label: <from> → <to>` line only appears with the `problem` scenario, and `summary.md:64` says other builds are "neither saved nor scanned". There is no scenario for a successful build that ends on a new label. The old watcher prints `  label:` for every finished build, including successes. The `EVENT` regex in `tools/jenkins_watch_follow.py` forwards that line to the Monitor, so it is the main progress signal. Issue decision 14 takes the label from `FinishedBuild.log_label`, so no log scan is needed. Add a scenario for a successful build with a new label (keeps watching), and say in summary decision 5 that the `  label:` line does not depend on the scan.

`pr_info/steps/summary.md:43` — high — Nothing specifies what the new watch does when GitHub reads fail. The old watcher prints `[<entry> ]GitHub check failed: <e>; watching the logs only, retrying every N min` and later `GitHub check works again` (`watch.py:347-354`). Without a token it exits 2 or watches logs only. The plan has no info line, scenario, exit code or `WX-nn` for an `IssueCacheSource` / `PrHealthSource` error (rate limit, no token). Meanwhile `step_3.md:42` lets the watch start on an issue-cache error, so its behaviour after that start is undefined for #1876.

`pr_info/steps/step_1.md:48` — medium — The line-format list has only the log-scan `  label: <from> → <to>`. It leaves out the timestamped GitHub-read line `[HH:MM:SS] [<entry> ]label: <labels|none>` (`watch.py:398`). That line comes before `PR created`, and `jenkins_watch_follow.py` forwards it. As it stands, the contract cannot pin it as unchanged or record a difference for it.

`pr_info/steps/step_3.md:37` — medium — The plan keeps `(PR lookup ambiguous)` and the per-entry `PR check failed` / `PR check works again` lines unchanged (summary decision 4), with no difference status. #1876 decision 2 only adds a typed "PR checked, none open" reason; no typed signal exists for an ambiguous lookup or a per-entry PR-read error. Under summary decision 5, each needs `engine change in #1876` or `accepted` with a `WX-nn` row.

`pr_info/steps/step_3.md:19` — medium — The plan maps 22 `test_watch_issues.py` tests to "the exit-2 scenarios", but many of them have nothing to do with entry validation: `test_waiting_is_true_while_a_build_waits`, `test_combined_pattern_*`, `test_entry_of_maps_by_prefix_and_issue`, `test_found_names_takes_the_last_found_lines`, `test_entry_read_at_*`, `test_one_repo_reads_all_its_issues`, `test_list_repo_checks_prs_single_repo_does_not`, `test_read_asks_for_always_then_current_entries_and_keeps_the_read`. That mapping would be false. Let the implementer split them by reason, as summary decision 6 allows (`internal` / `hub` / exit-2).

`pr_info/steps/step_2.md:24` — medium — `test_watch_stuck.py` is forced into one grouped `hub` row. Two of its tests don't fit: `test_waiting_executor_build_counts_as_own_step_queued` depends on step 2's own unnamed-build check (if the hub counts only queue items, the hub tests don't cover it). `test_without_executor_job_the_first_result_stays` is the dropped no-listing stuck. Allow one grouped row per reason (summary decision 6).

`pr_info/steps/step_2.md:18` — medium — The 26 `test_watch_since.py` helper tests are one grouped "covered" row. Several of them test log reads that issue decision 2 drops: `test_unreadable_log_stops_search`, `test_label_search_stops_at_first_label`, `test_success_ending_on_failure_label_reported`, `test_older_failure_status_ignored_after_success`. The 100-build truncation tests change to 50 builds. These need their own grouped row: dropped, with the `WX-nn`.

`pr_info/steps/summary.md:56` — medium — The epic `EVENT: waiting` difference is accepted with "#1877 updates `watch_list_mode.md`", but #1877 does not list that file. The skill's stop rule depends on `running builds: epic E, executor job X` both being 0. The `WX-nn` row should name the hub text that replaces "both 0" (e.g. "nothing running or queued"), so the consumer rule can be rewritten.

**Decisions**:

tasks

- In pr_info/steps/step_2.md near line 40, add a scenario for a successful build that ends on a new label: the watch prints `  label: <from> → <to>` and keeps watching. Take the label from `FinishedBuild.log_label`, per issue decision 14. In pr_info/steps/summary.md decision 5 (around line 64), state that the `  label:` line is printed for every finished build that changes the label and does not depend on the log scan.
- In pr_info/steps/summary.md near line 43 and the matching step, define what the watch does when an `IssueCacheSource` / `PrHealthSource` read fails (rate limit, no token), including after the start allowed by step_3.md:42. Cover the info lines (`[<entry> ]GitHub check failed: <e>; watching the logs only, retrying every N min` and `GitHub check works again`), the exit code, and a scenario. Give each a status: unchanged, `engine change in #1876`, or accepted with a `WX-nn` row.
- In pr_info/steps/step_1.md near line 48, add the timestamped GitHub-read line `[HH:MM:SS] [<entry> ]label: <labels|none>` to the line-format list, separate from the log-scan `  label: <from> → <to>`. Mark it unchanged or record a `WX-nn` difference for it.
- In pr_info/steps/step_3.md near line 37, give `(PR lookup ambiguous)` and the per-entry `PR check failed` / `PR check works again` lines an explicit status: `engine change in #1876` or accepted with a `WX-nn` row. #1876 decision 2 only adds the typed 'PR checked, none open' reason, so these lines have no typed signal yet. Update summary decision 4 to match.
- In pr_info/steps/step_3.md near line 19, drop the claim that all 22 `test_watch_issues.py` tests map to the exit-2 scenarios. Split the file into grouped rows by reason (`internal` / `hub` / exit-2 / `logs-only`), each with its own count, as summary decision 6 allows. Map the helper tests to `internal` or `hub`, not exit-2: `test_waiting_is_true_while_a_build_waits`, `test_combined_pattern_*`, `test_entry_of_maps_by_prefix_and_issue`, `test_found_names_takes_the_last_found_lines`, `test_entry_read_at_*`, `test_one_repo_reads_all_its_issues`, `test_list_repo_checks_prs_single_repo_does_not` and `test_read_asks_for_always_then_current_entries_and_keeps_the_read`.
- In pr_info/steps/step_2.md near line 24, allow `test_watch_stuck.py` more than one grouped row, one per reason. Map `test_waiting_executor_build_counts_as_own_step_queued` to the unnamed-waiting-build scenario and its check. Map `test_without_executor_job_the_first_result_stays` to the dropped no-listing stuck, with its `WX-nn`.
- In pr_info/steps/step_2.md near line 18, take these `test_watch_since.py` tests out of the 'covered' grouped row and put them in their own 'dropped' grouped row with the `WX-nn` for issue decision 2: `test_unreadable_log_stops_search`, `test_label_search_stops_at_first_label`, `test_success_ending_on_failure_label_reported` and `test_older_failure_status_ignored_after_success`. Give the 100-build truncation tests a row of their own recording the change to 50 builds.
- In pr_info/steps/summary.md near line 56, have the epic `EVENT: waiting` `WX-nn` row name the hub text that replaces `running builds: epic E, executor job X` both being 0 (e.g. 'nothing running or queued'), so the `watch_list_mode.md` stop rule can be rewritten. Drop the claim that #1877 updates `watch_list_mode.md`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

`pr_info/steps/summary.md:60` — medium — The epic `EVENT: waiting` row has the implementer take the exact hub text from `hub/core/assess/jenkins_mismatch.py`, but that text isn't there. `waiting: nothing running or queued` and `waiting: executors busy N/M` / `queue: N` come from `_wait_reason` in `jenkins_operations/label_mismatch.py:140-157`. Point both places at that file.
`pr_info/steps/step_1.md:66` — medium — Same wrong source file for the `EVENT: waiting` replacement text; it should be `jenkins_operations/label_mismatch.py` (`_wait_reason`).
`pr_info/steps/step_3.md:20` — medium — All 33 `test_watch_epic.py` tests go into one grouped row mapped to "the epic scenarios", but some of them are about setup, not the epic loop: `test_no_github_token_is_an_error` (the no-token exit-2 `WX-nn`), `test_setup_issues_errors_propagate` and `test_bare_epic_resolves_to_*` (the exit-2 / argument scenarios). That mapping is wrong in the same way round 2 fixed for `test_watch_issues.py`. Split the file into grouped rows by reason, each with its count.

**Decisions**:

dismiss

**Changes**:

dismiss
