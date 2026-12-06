# review-implementation review log 1

## Round 1 — 2026-12-06

**Findings**:

docs/getting-started/label-setup.md:268 — low — The "Label Reference" table lists the main-flow statuses 01–10 but leaves out the new `status-01b:analysed-awaiting-blocker`, so the setup guide never describes the label that `/approve` can now set.
src/mcp_coder/cli/commands/define_labels_actions.py:68 — low — `.catch(() => ({ data: [] }))` makes a failed `blocked_by` list request look like an empty list. The comment then says "blocked by N issue(s) the token cannot read" even when the blockers are readable and the request simply failed (e.g. a transient error).

**Decisions**:

tasks

- In docs/getting-started/label-setup.md (Label Reference table, around line 268), add a row for `status-01b:analysed-awaiting-blocker`, placed after status-01, with a short description: the issue is analysed and approved, but `/approve` parks it here while a native blocked-by issue is still open.
- In src/mcp_coder/cli/commands/define_labels_actions.py (around line 68), stop treating a failed `blocked_by` list request as an empty list. Either let the failure propagate, or catch it and mark the result as failed, then change the generated comment so it does not say the blockers are unreadable by the token when the request simply failed (e.g. say the blocker check failed and include the error). Add or update a test for the generated script text if one exists.

**Changes**:

rebase-needed

**Escalate reason**: rebase
