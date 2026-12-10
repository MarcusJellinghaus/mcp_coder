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

## Round 2 — 2026-12-10

**Findings**:

pr_info/steps/step_8.md:82 — high — The timer (fallback) path still calls `run_launch_cycle` unchanged, and its capacity is still `sum(verdict.active) + len(restarted)` (`workflows/vscodeclaude/cycle.py:315`). Step 3's `due()` applies `min_gap` only to requests, so a timer run can start seconds after a requested run that just launched a session. That session can assess as inactive inside `LAUNCH_GRACE_SECONDS` (the stored PID is the short-lived cmd.exe), so the timer run does not count it and launches past `max_sessions`. The issue requires a capacity helper that counts sessions in grace as occupied, "else fast runs over-launch", but the plan uses `occupied_count` (step_7.md:63) only on the requested path. Fix: make `run_launch_cycle`'s `current_count` count active-or-within-grace sessions (put the helper in vscodeclaude so both paths share it), or apply the gap to timer runs too. Add a test where a within-grace inactive session blocks a timer-path launch at capacity.
pr_info/steps/step_9.md:41 — medium — `bot_work_pending` and `bot_signature` read all of `snapshot.issues`, which covers every shown repo, not only the bot-enabled repos in `ctx.repos`. A shown repo with `bot` off that has a `WORKFLOW_MAPPING`/`status-10` issue keeps the 1-min timer dispatching forever, which defeats the step's timer gate and costs one incremental GitHub list per bot repo on each run. Status-label changes in non-bot repos also trigger bot runs. Fix: limit the pending check (step_9.md:44) to issues of `ctx.repos`, and filter the signature the same way.
pr_info/steps/step_8.md:87 — low — The timer path honours the back-off (`skip_issues`) but never updates it. When a timer run retries an expired key and it fails again, the key gets no renewed back-off and `failures` does not grow. When it succeeds, the stale entry is not popped. Fix: derive the per-key result from the timer run's outcomes (as `_run_op` does), or state that only requested runs update the back-off.

**Decisions**:

tasks

- pr_info/steps/step_8.md:82 — move the capacity helper (active or within `LAUNCH_GRACE_SECONDS` counts as occupied) into vscodeclaude so both paths share it. Use it for `current_count` in `run_launch_cycle` (workflows/vscodeclaude/cycle.py:315) in place of `sum(verdict.active) + len(restarted)`, and in place of `occupied_count` on the requested path (step_7.md:63). Add a test where an inactive session still within grace blocks a timer-path launch at `max_sessions`.
- pr_info/steps/step_9.md:41 — limit `bot_work_pending` and `bot_signature` to issues of the bot-enabled repos in `ctx.repos`, not all of `snapshot.issues`, so a shown repo with bot off neither keeps the 1-min timer dispatching nor triggers bot runs. Add a test where a pending-status issue in a non-bot repo does not make the bot due and does not change the signature.
- pr_info/steps/step_8.md:87 — have the timer path update `self._backoff` from its own launch and restart outcomes, the same way `_run_op` does: a failure renews the back-off and increases `failures`, a success pops the entry. Add a test that a failed retry on the timer path extends the back-off and a successful one clears it.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

pr_info/steps/step_8.md:16 — high — Step 8 is too big for one TDD commit. It touches six source modules and five test files across three separate mechanisms: (a) the requested-run reconciler (`_reconcile`, `_run_op`, `sessions_lock`, outcome accumulation); (b) timer-path back-off (`run_launch_cycle(skip_issues=...)` in vscodeclaude, `_settle_timer_backoff` with its own `plan_ops` replay); (c) wake on back-off expiry (`due(wakes=...)` in scheduler.py, `wake_at` in engine_cycles.py). Split it: 8a = requested path with back-off on that path only; 8b = `skip_issues`, timer-path settlement and `wake_at`/`due(wakes)`. Each part can be tested on its own and leaves the checks green.
pr_info/steps/step_8.md:83 — medium — On the requested path, "launch without a `started` outcome" counts as a failure (back-off plus the outcome "session not started — see hub.log"). But `process_eligible_issues` also skips an issue on purpose, without logging, when it re-filters eligibility (`_filter_eligible_vscodeclaude_issues` / `is_status_eligible_for_session`). This happens when `snapshot.issues` has moved past the `LAUNCH_PREVIEW`-derived `create` row: a bot label swap or an Assign/Unassign updates issues at once, while the preview is only rebuilt at the next `issue_cache` poll. The user then sees a false failure that points to an empty hub.log, and the key gets backed off. Fix: before `_run_op` launches, check eligibility against `ctx.snapshot.issues[key]` with the same filters, and treat "not eligible" as `skipped` (no back-off, no outcome).

**Decisions**:

tasks

- pr_info/steps/step_8.md:16 — split step 8 into two TDD steps. 8a: the requested-run reconciler (`_reconcile`, `_run_op`, `sessions_lock`, outcome accumulation), with back-off applied and updated on the requested path only. 8b: timer-path back-off (`run_launch_cycle(skip_issues=...)`, `_settle_timer_backoff`) plus wake on back-off expiry (`due(wakes=...)` in scheduler.py, `wake_at` in engine_cycles.py). Give each step its own source and test lists so it leaves the checks green. Renumber the later steps and update their references, and summary.md.

**Changes**:

applied
applied

## Round 4 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
