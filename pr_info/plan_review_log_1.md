# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

`pr_info/steps/step_5.md:45` — medium — Item 7 (Scenario 6) only rewrites the fix text. It leaves `Display: "!! Multi-branch"` (doc line 392), but the issue says to drop that indicator everywhere it appears and keep only the reason. Add "drop the `Display:` line" to item 7, or add Scenario 6 to item 6.
`pr_info/steps/step_2.md:26` — medium — `test_session_restart_closed_sessions.py::TestRestartClosedSessionsOutcomes::test_records_restarted_and_removed_missing` checks that restart records a `removed_missing` outcome and removes the orphan. It breaks as soon as step 2 lands, yet step 2 lists that file only as "only if a test there expects…" and its TESTS section doesn't name it. List it under TESTS: restart now records only `restarted`, and the REMOVE_MISSING session stays in the store.
`pr_info/steps/step_5.md:53` — low — The new priority list says `ignore label / stale -> Delete`. Item 10 of the same step and the issue both say a dirty stale folder is kept, not deleted. Word it as `Delete (clean) / Skip (dirty)` so the doc matches the behaviour.

**Decisions**:

tasks

- In pr_info/steps/step_5.md item 7 (Scenario 6), add an instruction to drop the `Display: "!! Multi-branch"` line (doc line ~392) so only the reason remains, matching the issue's requirement to remove that indicator everywhere.
- In pr_info/steps/step_2.md TESTS section, list tests/.../test_session_restart_closed_sessions.py::TestRestartClosedSessionsOutcomes::test_records_restarted_and_removed_missing as a required update: restart now records only `restarted`, and the REMOVE_MISSING session stays in the store (no `removed_missing` outcome).
- In pr_info/steps/step_5.md line ~53, change the priority-list entry `ignore label / stale -> Delete` to `ignore label / stale -> Delete (clean) / Skip (dirty)` so it matches item 10 and the issue.

**Changes**:

applied
applied
applied
applied
