# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

`pr_info/steps/step_2.md:132` — medium — The issue's acceptance tests want marks put back both "when the poll raises" and "after an ERROR outcome". Tests 6–8 only cover a raising poll. Nothing covers the other ERROR path, where the poll succeeds but `_state.merge` raises in `_finish_source`. Add a test: patch `engine._state.merge` to raise, then check that the next run gets `{K1}` again.

`pr_info/steps/step_2.md:134` — low — Test 7 (rate-limit put-back) needs a fake clock, `_limit()` and `RESET`. Those helpers live in `tests/hub/core/test_engine_rate_limit.py`, not in `test_engine_sources.py`, so the test belongs in `test_engine_rate_limit.py`. The test should also say that `tick()` only starts the source once `last_started + interval` has passed, as well as `reset_at`. With `RESET = NOW + 10 min` and the default 1-minute interval, both hold.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 132), add a test case for the ERROR outcome where the poll succeeds but `_state.merge` raises in `_finish_source`: patch `engine._state.merge` to raise, run the source, then assert the next run receives `{K1}` again (marks put back).
- In pr_info/steps/step_2.md (around line 134), move Test 7 (rate-limit put-back) to `tests/hub/core/test_engine_rate_limit.py`, where the fake clock, `_limit()` and `RESET` helpers already live. State that `tick()` starts the source only after both `reset_at` and `last_started + interval` have passed, and note that both hold with `RESET = NOW + 10 min` and the default 1-minute interval.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
