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

## Round 2 — 2026-12-25

**Findings**:

`pr_info/steps/step_5.md:27` — medium — The new skip-reason list says `No branch` applies to "status-04/07". The real rule is the `requires_branch` flag in `labels.json`, which is also set for status-73, 74, 83, 84, 91 and one more status. Since "the docs match the behaviour" is a done-when criterion, word it by that flag (statuses that need a linked branch), not by two status numbers.
`pr_info/steps/step_5.md:26` — low — The list names branch reasons as bare `No branch` / `Multi-branch` / `Git error`. In the log, hub and "Open session" message the user actually sees `branch check: No branch` (step 3 DATA). Say once that branch reasons carry the `branch check:` prefix, so a reader can match the doc to the message.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (~line 27), describe when `No branch` applies by the `requires_branch` flag in labels.json (statuses that need a linked branch), not as "status-04/07".
- In pr_info/steps/step_5.md (~line 26), add one sentence saying the branch reasons (`No branch`, `Multi-branch`, `Git error`) carry the `branch check:` prefix in the log, the hub and the "Open session" message, as defined in step 3 DATA.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-25

**Findings**:

`pr_info/steps/step_2.md:87` — medium — The existing `test_cleanup_missing_dry_run_keeps_orphan_workspace_file` (`tests/workflows/vscodeclaude/test_cleanup.py:467`) does not patch `cleanup.remove_session`, and no autouse fixture isolates the session store. Once the dry run removes orphans, that test would write to the real user sessions file. The TESTS item should say to patch `cleanup.remove_session` (and `load_sessions`) onto a fake before flipping it, as `test_cleanup_session.py` already does.

**Decisions**:

dismiss

**Changes**:

dismiss
