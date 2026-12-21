# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

`pr_info/steps/step_3.md:18` — medium — `named()` adds a second "unnamed build" test built on `parse_build_name`. The project already has one: `jenkins_operations.executor.is_unnamed(display_name, number)`. `watch/since.py` uses it, and so do the hub's waiting-build cells (`jenkins_cell.py`, `jenkins_mismatch.py`). With the new test, a build that LABEL maps to the issue but whose display name has a non-standard form never gets its `running` line. Use `not is_unnamed(b.display_name, b.number)` instead.
`pr_info/steps/step_5.md:47` — medium — `wait_start` recomputes `timestamp + timedelta(milliseconds=duration_ms)` by hand. `jenkins_operations.builds.build_end(build)` already does this and returns `None` when there is no duration; `watch/since.py` imports it. Reuse it (DRY).
`pr_info/steps/step_6.md:50` — low — The suggested check "no two consecutive output lines more than 25 min apart" fails with the existing WC-84 test. It runs `run_for(harness, timedelta(hours=3), 10 * MINUTE)`, so quiet lines come every 30 min. Name the step size to use (≤ 5 min), or assert an exact count for the 10-min step.
`pr_info/steps/step_1.md:55` — low — In `.claude/skills/jenkins_watch/SKILL.md` (line 50), "The polls are cheap and print nothing unless something changed" becomes false in epic mode. That skill's watcher runs epic mode for `/epic_run`. Add a mention of the 25-min `still watching` line (not an `EVENT:` line) to the step-1 skill edits.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 18), replace the new parse_build_name-based `named()` test with the existing `jenkins_operations.executor.is_unnamed` helper: build counts as named when `not is_unnamed(b.display_name, b.number)`. This matches watch/since.py and the hub's waiting-build cells.
- In pr_info/steps/step_5.md (around line 47), have `wait_start` call `jenkins_operations.builds.build_end(build)` instead of computing `timestamp + timedelta(milliseconds=duration_ms)` by hand. Handle its `None` return for builds without a duration.
- In pr_info/steps/step_6.md (around line 50), fix the 'no two consecutive output lines more than 25 min apart' check so it doesn't conflict with the existing WC-84 test, which uses a 10-min step. Either require a step size of 5 min or less for this check, or assert the exact expected line count for the 10-min step.
- In pr_info/steps/step_1.md (around line 55), add an edit to .claude/skills/jenkins_watch/SKILL.md (line 50). In epic mode the watcher prints a 'still watching' line every 25 min even when nothing changed, and that line is not an EVENT: line. Correct the statement that polls print nothing unless something changed.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-21

**Findings**:

`pr_info/steps/step_5.md:71` — medium — The `EVENT: waiting` dedupe key `("waiting", entry.key, es.printed, since)` uses `since` from `wait_start`, which is recomputed from `BUILD_LIST` on every step. That list holds only the 50 newest builds per job path (`RECENT_LIMIT`). During a long wait, other issues' builds can push the entry's last build out of the list. `since` then falls back to the earlier `first_seen`, the key changes, and a second `EVENT: waiting` fires for the same wait, which is what the issue says must not happen. Keep `since` from going backwards: store the wait start per entry and only ever raise it. Alternatively, key the event on the newest finished build instead of the recomputed time, and add a test for this case. Same issue in `pr_info/steps/summary.md:25`, which describes `wait_start` as "computed per step, no new state".

**Decisions**:

tasks

- Fix the duplicate 'EVENT: waiting' in pr_info/steps/step_5.md (around line 71). `since` is recomputed from BUILD_LIST, which keeps only the 50 newest builds per job path (RECENT_LIMIT). During a long wait it can fall back to the earlier first_seen, so the dedupe key changes and the event fires twice. Store the wait start per entry and only ever raise it, never lower it. Alternatively, key the event on the newest finished build rather than the recomputed time. Add a test step: the entry's last build drops out of BUILD_LIST during a wait and no second 'EVENT: waiting' is emitted. Update pr_info/steps/summary.md (around line 25) to match, since it currently says wait_start is 'computed per step, no new state'.

**Changes**:

applied
applied

## Round 3 — 2026-12-21

**Findings**:

`pr_info/steps/step_3.md:42` — medium — The plan holds back only the `running` build line. Epic `_heartbeat` and list-mode `_running_checks` still print `still {describe(build)}` for a running build that has no name yet, giving `still running  #9  #9`. An executor build that has waited longer than `--report` for an agent therefore still shows a running line that doesn't name the issue (acceptance: "`running` lines name the issue"). Skip unnamed builds in those `still` lines too, or state in the contract (WC-96) that the exception is deliberate.

**Decisions**:

dismiss

**Changes**:

dismiss
