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
