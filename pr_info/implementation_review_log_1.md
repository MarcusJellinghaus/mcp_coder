# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

docs/hub/watch-contract.md:107 — medium — WX-05, WX-06 and WX-07 (the `ignore_status` label, assigned to someone else, live session) are marked "engine change in #1876", but no `WC-nn` scenario cites them. #1876 builds its tests from the scenarios, so these three engine changes will have no test. Add a scenario for each (e.g. an `Overview`-labelled issue that isn't assigned to me, an issue assigned to @x, an issue with a live session), each expecting the old `your-turn` line.

docs/hub/watch-test-mapping.md:95 — medium — The group of 18 `look_back` helper tests claims "covered by WC-44, WC-45, WC-46". Those scenarios don't cover five of the rules: a `not_built` newest build is skipped (`test_not_built_newest_ignored`); a build that started before the window and ended inside it counts (`test_started_before_window_ended_inside_counts`, which is issue decision 2's end-from-`JenkinsCell`-start-plus-duration rule); a build that ended before the window is ignored; a success of another issue does not resolve a failure; unmatched build names are ignored. Add these to the `--since` scenarios or add new scenarios, so #1876 doesn't lose them.

docs/hub/watch-test-mapping.md:93 — low — `test_older_failure_status_ignored_after_success` is filed under "dropped: WX-19 (log reads)". It actually tests a status rule: a newest `success` resolves older `failure`/`aborted` builds. That rule survives in the new watch, so the test should map to WC-45, not be dropped.

docs/hub/watch-contract.md:259 — low — WC-78 contradicts the epic setting at line 248, which says a child at a non-bot label "is no entry and prints nothing". WC-78 still prints `EVENT: unresolved 44` for child 44 at `status-04:plan-review`, and its `watching` line lists only `43`. State whether an `unresolved` finding makes the child join, as the "joins it with its `problem`" rule in WC-72 does for a failing build.

docs/hub/watch-contract.md:170 — low — WC-13 (mode `any`, shown as `issue`) has no start `label:` line from the GitHub read. WX-36 and WC-14 print that line at start before the start check, and the GitHub read doesn't depend on Jenkins. Either add the line or say why it is absent when Jenkins fails from the first poll.

docs/hub/watch-test-mapping.md:131 — low — `test_epic_setup_error_exits_2` maps only to WC-16 (no token), but line 233 assigns the epic setup errors to WC-70. Make the two rows agree, e.g. map this test to WC-16 and WC-70.

**Decisions**:

tasks

- docs/hub/watch-contract.md: add one WC scenario each for WX-05, WX-06 and WX-07 (an issue with the `ignore_status` label, e.g. `Overview`, that isn't assigned to me; an issue assigned to another user, e.g. @x; an issue with a live session). Each scenario must expect the old `your-turn` line. Cite the WX ids in the scenarios and add them to the test mapping so #1876 has a test for each engine change.
- docs/hub/watch-test-mapping.md:95: the `look_back` helper group claims WC-44/45/46 cover all 18 tests, but five rules have no scenario. Extend the `--since` scenarios or add new ones for: (a) a `not_built` newest build is skipped; (b) a build that started before the window and ended inside it counts, with the end computed from the JenkinsCell start plus duration (issue decision 2); (c) a build that ended before the window is ignored; (d) another issue's success does not resolve a failure; (e) unmatched build names are ignored. Then map `test_not_built_newest_ignored`, `test_started_before_window_ended_inside_counts` and the other affected tests to those scenarios.
- docs/hub/watch-test-mapping.md:93: move `test_older_failure_status_ignored_after_success` out of 'dropped: WX-19 (log reads)' and map it to WC-45. It tests a status rule that the new watch keeps: a newest `success` resolves older `failure`/`aborted` builds.
- docs/hub/watch-contract.md:248/259: make WC-78 agree with the epic rule. Line 248 says a child at a non-bot label is no entry and prints nothing, but WC-78 prints `EVENT: unresolved 44` for child 44 at `status-04:plan-review`. State explicitly whether an `unresolved` finding makes the child join (as WC-72 does for a failing build). Then fix either the line-248 rule or WC-78's output and `watching` line so the two match.
- docs/hub/watch-contract.md:170: WC-13 (mode `any`, shown as `issue`) has no start `label:` line. Add the start `label:` line from the GitHub read, as WX-36 and WC-14 have, or add a sentence saying why it is absent when Jenkins fails from the first poll.
- docs/hub/watch-test-mapping.md:131: map `test_epic_setup_error_exits_2` to both WC-16 and WC-70, so it agrees with line 233, which assigns epic setup errors to WC-70.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

docs/hub/watch-contract.md:214 — medium — Issue decision 2 (repeated in WX-19 at line 121) says that under `--since`, a failure label shows up as `your-turn`, taken from the GitHub label (`StatusInfo.failure`) rather than from the log. No `--since` scenario in mode `all`, `issues` or `epic` shows this. WC-44 only says that a newest `success` resolves its issue "whatever label its log ends on". The mapping drops `test_success_ending_on_failure_label_reported` under WX-19 (watch-test-mapping.md:93) with nothing replacing it, so #1876 gets no test for the replacement. Add a scenario, e.g. `all --since 120` where issue 43's newest build #11 ended `success` on `status-06f:implementing-failed` and the GitHub read shows that label, with the expected `next:` and `RESULT: your-turn status-06f:implementing-failed …` lines. Map the dropped test to it.
docs/hub/watch-contract.md:158 — low — WC-01 (issue output) prints no GitHub-read `label:` line before `RESULT: problem`, and neither does WC-68 at line 248 for entries 43 and 12. But WC-02, WC-52 and WC-53 print `label:` lines at start before the start-check result, and the not-in-cache exit 2 waits for the first issue-cache poll (WC-64). State whether a start-check `problem` waits for the first issue read. Then add the `label:` lines to WC-01 and WC-68, or say why they are absent, so the tests written from these rows agree with WC-64.
docs/hub/watch-contract.md:28 — low — The `--idle` row says "Not in epic mode", but WC-75 and WC-76 (lines 262–263) trigger `EVENT: waiting` after "`--idle` minutes pass at the label", and the old `waiting_key` uses `idle_minutes`. Say in the row that in epic mode `--idle` sets the `EVENT: waiting` delay instead of an `idle` result.

**Decisions**:

tasks

- docs/hub/watch-contract.md: add a `--since` scenario that shows issue decision 2 (WX-19, line 121): under `--since`, a failure label shows up as `your-turn`, read from the GitHub label (`StatusInfo.failure`) rather than the log. Example: `all --since 120`, where issue 43's newest build #11 ended `success` on `status-06f:implementing-failed` and the GitHub read shows that label. Give the expected `next:` and `RESULT: your-turn status-06f:implementing-failed …` lines. Then in docs/hub/watch-test-mapping.md:93, map `test_success_ending_on_failure_label_reported` to the new scenario instead of dropping it under WX-19.
- docs/hub/watch-contract.md:158 and :248: state whether a start-check `problem` waits for the first issue read, matching WC-64 (the not-in-cache exit 2 waits for the first issue-cache poll). Then either add the GitHub-read `label:` lines to WC-01 (before `RESULT: problem`) and to WC-68 for entries 43 and 12, as WC-02, WC-52 and WC-53 have, or add a note to those rows saying why they have none.
- docs/hub/watch-contract.md:28: the `--idle` row says 'Not in epic mode', which contradicts WC-75 and WC-76. Change it to say that in epic mode `--idle` sets the delay before `EVENT: waiting` (minutes at the label), instead of producing an `idle` result.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

The branch changes only docs and `pr_info/`, but issue #1875 asks for docs only, so I reviewed the two contract files. Neither has a critical or high finding. All 315 `def test_` functions in the 17 `tests/jenkins_tools/test_watch*.py` files have a mapping row. Every result type and every mode has at least one scenario. Both files are under 750 lines.

docs/hub/watch-contract.md:159 — medium — WC-02 is marked mode `any`, but its output can't happen in mode `all`. That mode prints no GitHub-read `label:` line (WC-01 says so), and it ends only on a log label with `failure: true` (line 16), so `status-07:code-review` gives no `next:` or `RESULT: your-turn`. A #1876 test that runs WC-02 in every mode would expect wrong lines in `all`. Fix: change the mode to `issue`, or add an exception for `all` as WC-01 has.

**Decisions**:

dismiss

**Changes**:

dismiss
