# review-plan review log 1

## Round 1 — 2026-12-03

**Findings**:

pr_info/steps/step_7.md:65 — medium — Step 7 puts the cleanup tests (`get_stale_sessions`, `cleanup_stale_sessions`, tests 8–9), the `ACTION_DISPLAY` test (test 7) and the `restart_closed_sessions` test (test 10) in the new file `test_assessment_hold.py`. That file would also import the private `_assessment`, `_patch_sessions_file` and `_session` helpers from `test_cleanup.py`. This breaks the knowledge-base rule that tests mirror source structure. Move tests 8–9 into `test_cleanup.py`, test 10 into `test_session_restart_issue_status.py` and test 7 into the status test module. Only the `decide()` tests (1–6) should stay in `test_assessment_hold.py`.
pr_info/steps/step_9.md:34 — low — The `Blocked = Yes` rows of the `__init__.py` "Restart Behavior" table also show `Skip` in the Action column. The plan changes only the Indicator to `→ Delete (with --cleanup)`. Change the Action column to `Delete (with --cleanup)` as well, or the updated matrix will still contradict itself.

**Decisions**:

tasks

- In pr_info/steps/step_7.md (around line 65), change where the tests go so they mirror the source structure. Move tests 8–9 (`get_stale_sessions` / `cleanup_stale_sessions`) into `test_cleanup.py`. Move test 10 (`restart_closed_sessions`) into `test_session_restart_issue_status.py`. Move test 7 (`ACTION_DISPLAY`) into the existing status test module. Keep only the `decide()` tests (1–6) in `test_assessment_hold.py`, and remove its planned imports of the private `_assessment`, `_patch_sessions_file` and `_session` helpers from `test_cleanup.py`.
- In pr_info/steps/step_9.md (around line 34), extend the planned `__init__.py` 'Restart Behavior' table update to the Action column. For the `Blocked = Yes` rows, set Action to `Delete (with --cleanup)` instead of `Skip`, so it matches the updated Indicator `→ Delete (with --cleanup)`.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-03

**Findings**:

pr_info/steps/step_9.md:37 — medium — The plan puts "open native blocker → Blocked (dependency)" at item 3 of the `__init__.py` "Priority Order for Restart Decisions", above item 4 (Stale → Delete). That reverses the order the plan implements in step 7. A stale, closed or unassigned session that is also natively blocked is DELETED, and the guard's SKIP also beats HOLD. Change item 3 to the label case only (→ Delete (with --cleanup)). Add the native blocker as the last check before "Normal flow → Restart", stating that it replaces only a RESTART that passed the guard.
pr_info/steps/step_7.md:79 — low — Test 8 (`get_stale_sessions` skips HOLD) is planned for `test_cleanup.py`. The `get_stale_sessions` tests already live in `tests/workflows/vscodeclaude/test_cleanup_get_stale_sessions.py`, next to the RESTART-skip case at line 82. Put the HOLD case there, so all of that function's filter rules stay in one file.

**Decisions**:

tasks

- In pr_info/steps/step_9.md (around line 37), make the planned `__init__.py` 'Priority Order for Restart Decisions' match the step 7 decision order. Limit item 3 to the blocked-label case (→ Delete (with --cleanup)). Move the open native blocker → Blocked (dependency) case to the last check before 'Normal flow → Restart', and say that it replaces only a RESTART that already passed the guard. Stale, closed and unassigned sessions are deleted, and the guard's SKIP still beats HOLD.
- In pr_info/steps/step_7.md (around line 79), put test 8 (`get_stale_sessions` skips HOLD) in `tests/workflows/vscodeclaude/test_cleanup_get_stale_sessions.py`, next to the existing RESTART-skip case, instead of `test_cleanup.py`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-03

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
