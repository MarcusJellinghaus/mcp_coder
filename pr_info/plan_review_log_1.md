# review-plan review log 1

## Round 1 — 2026-12-05

**Findings**:

pr_info/steps/step_9.md:14 — medium — Step 9 is too large for one commit: it adds the `LaunchOutcome` type and `record_outcome`, threads `outcomes` through four modules (process_eligible_issues, restart, cleanup with the retry dedupe and the changed `_retry_to_be_deleted` return value, cycle with HOLD), touches five test files and both hub docs. Split it, e.g. (a) `LaunchOutcome`/`record_outcome` plus the launch and restart emitters, (b) the cleanup emitters plus the retry dedupe, (c) cycle wiring, HOLD and docs.
pr_info/steps/step_9.md:84 — medium — Acceptance requires REMOVE_MISSING to be recorded "exactly once per session" across cleanup and restart. The plan tests each emitter on its own with mocks. No test runs real `cleanup_stale_sessions(dry_run=False)` and then real `restart_closed_sessions` on the same missing-folder session to show that restart's re-read of the store skips it, so only one `removed_missing` is recorded. Add one such test, plus the same for `cleanup=False` (one record, from restart).
pr_info/steps/step_9.md:109 — low — `docs/hub/data-inventory/session.md:6` also says "Only G2's changes are missing: the strict loader, `fetch_missing=False`, and outcomes". The plan corrects line 3 and rows 48–49 but leaves line 6 stale.
pr_info/steps/step_1.md:153 — low — The new `test_intervention.py` raises `_rest_rate_limit()`, but the plan gives only `test_cycle.py` its own copy of the helper (line 138). `test_module_independence` forbids importing it from `tests.cli`, so `test_intervention.py` needs its own copy too.

**Decisions**:

tasks

- Split pr_info/steps/step_9.md into smaller steps (renumbering later steps and updating any cross-references and the summary/TASK_TRACKER as needed): (a) `LaunchOutcome`/`record_outcome` plus the launch (process_eligible_issues) and restart emitters with their tests; (b) the cleanup emitters plus the retry dedupe and the changed `_retry_to_be_deleted` return value with their tests; (c) cycle wiring, HOLD, and the hub docs updates.
- In the step covering cleanup/restart outcomes (currently pr_info/steps/step_9.md near line 84), add a planned test that runs real `cleanup_stale_sessions(dry_run=False)` followed by real `restart_closed_sessions` on the same missing-folder session and asserts exactly one `removed_missing` outcome is recorded; add a second planned test for `cleanup=False` asserting exactly one `removed_missing` record, emitted by restart.
- In the docs step (currently pr_info/steps/step_9.md near line 109), also plan the correction of `docs/hub/data-inventory/session.md:6` ("Only G2's changes are missing: the strict loader, `fetch_missing=False`, and outcomes") so it matches the corrected line 3 and rows 48–49.
- In pr_info/steps/step_1.md (near line 153), plan a local copy of the `_rest_rate_limit()` helper inside the new `test_intervention.py`, as done for `test_cycle.py` (line 138), since `test_module_independence` forbids importing it from `tests.cli`.

**Changes**:

applied
applied
applied
applied
applied
