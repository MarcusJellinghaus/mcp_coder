# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

pr_info/steps/step_3.md:65 — medium — `last_started` is set by requested runs as well as timer runs, so every requested run pushes back the fallback timer (`next_due = last_started + interval`). If triggers keep coming (each acting run causes one follow-up, plus issue_cache and sessions changes), the full fallback pass can be put off indefinitely. That pass is the only place the `.to_be_deleted` retry, the orphan warnings and the HOLD outcomes run (step 8). Track a separate last timer-run time for `next_due`, or define that a requested run never postpones the timer.

pr_info/steps/step_8.md:67 — medium — The per-issue back-off is only checked in requested runs (via `plan_ops`). The timer run is a full `run_launch_cycle` that ignores `self._backoff`, so a failing launch or restart is retried on every fallback interval and the 1→30 min back-off has no effect. Nothing wakes the cycle when a back-off expires either, although the issue's phase 2 says `due()` checks back-off expiry. Either apply the back-off on the timer path too or state the accepted limitation, and say how an expired back-off is retried.

pr_info/steps/step_5.md:13 — medium — Step 5 makes `split_enabled` / `record_hold_outcomes` public "for the reconciler", but step 8's reuse list (pr_info/steps/step_8.md:46-51) never uses them. The renames are dead, and requested runs record no HOLD outcomes. Either use `record_hold_outcomes` in `_reconcile`, or drop the renames from step 5.

pr_info/steps/step_6.md:55 — low — In `run_launch_cycle`, `apply_assessments` / `stamp_inactive_since` runs after the restarts using the assessments taken before them. A just-restarted session (still inactive, outside grace in that old assessment, stamp just cleared by `update_session_pid`) is stamped again straight away. That contradicts "restart clears `inactive_since`" (pr_info/steps/summary.md, step 2's `session.md` row). Skip restarted folders when stamping, or correct the doc wording.

**Decisions**:

tasks

- pr_info/steps/step_3.md:65 — compute the fallback timer from a separate `last_timer_run` timestamp, set only by timer (full) runs, so `next_due = last_timer_run + interval`. Requested runs must not push the timer back. Update the step's tests so a stream of requested runs cannot stop the full fallback pass (`.to_be_deleted` retry, orphan warnings, HOLD outcomes) from running.
- pr_info/steps/step_8.md:67 — make the timer path (`run_launch_cycle`) honour `self._backoff` too: skip launches and restarts for issues still in back-off. State how an expired back-off is retried: make `due()` check back-off expiry, as phase 2 of the issue says. Add a test for each: the timer run skips an issue in back-off, and an expired back-off makes the cycle due.
- pr_info/steps/step_5.md:13 — remove the public renames of `split_enabled` / `record_hold_outcomes` from step 5. Step 8's reconciler never uses them, and HOLD outcomes stay in the full fallback pass.
- pr_info/steps/step_6.md:55 — in `run_launch_cycle`, leave out the folders restarted in this cycle when calling `apply_assessments` / `stamp_inactive_since`. Otherwise a restarted session is stamped again at once, which contradicts 'restart clears `inactive_since`' in summary.md and step 2. Add a test that a restarted session has no `inactive_since` after the cycle.

**Changes**:

applied
applied
applied
applied
applied
