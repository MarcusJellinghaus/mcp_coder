# review-plan review log 1

## Round 1 — 2026-12-07

**Findings**:

pr_info/steps/step_3.md:93 — low — Throttle check `now < e.next_due` uses next_due = the poll's own clock + RECHECK, while the scheduler starts the next interval run at `last_started + interval` (`hub/core/scheduler.py:58`). A run triggered by `after=("issue_cache",)` shortly before next_due also restarts the interval timer. Together these can delay a non-final PR's re-assessment to up to about 2× RECHECK. Fix: compare with a few seconds of grace, or set next_due from the run's scheduled start, and add one throttle test case for an extra run triggered just before next_due.
pr_info/steps/step_5.md:58 — low — The ALGORITHM's red status-10 rule says `(alerts or trusted_feedback)`, but line 56 and the test at line 79 count alerts only when `alerts_final` is set and the list is non-empty. Change it to "final, non-empty alerts or `trusted_feedback is True`" so the code does not turn non-final alerts red.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 93), make the throttle check tolerant of scheduler jitter: compare `now < e.next_due - GRACE` with a small grace window (a few seconds, named constant). Alternatively, set next_due from the run's scheduled start. Add one throttle test case in which an extra run triggered just before next_due (for example by after=("issue_cache",)) still re-assesses the non-final PR.
- In pr_info/steps/step_5.md line 58, change the ALGORITHM's red status-10 rule from `(alerts or trusted_feedback)` to "final, non-empty alerts (alerts_final and alerts) or trusted_feedback is True". This matches line 56 and the test at line 79, so non-final alerts do not turn the row red.

**Changes**:

applied
applied
applied
