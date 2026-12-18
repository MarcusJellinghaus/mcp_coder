# review-implementation review log 1

## Round 1 — 2026-12-18

**Findings**:

`src/mcp_coder/hub/core/assess/kept_merged.py:68` — low — `closed_live` reads "closed" from `facts.issue["state"]`, but `next_action._superseded_action` reads it from the session's `issue_state.is_open`. The two can disagree for a moment between the issue-cache refresh and the sessions poll. A row can then be sorted with `KEPT_RANK` and have its attention reset while it still reads `continue in VS Code`. Adding `not a.issue_state.is_open` to `has_active_session` (or to `closed_live`) makes both read the same flag.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/assess/kept_merged.py:68, make the closed-issue check use the same source as next_action._superseded_action: add `not a.issue_state.is_open` to `has_active_session`, or to `closed_live`. Then a row that still reads 'continue in VS Code' is never sorted with KEPT_RANK or has its attention reset. Add a unit test for the case where facts.issue['state'] is 'closed' but the session's issue_state.is_open is still True. The test must assert that the row keeps its active-session rank and attention.

**Changes**:

applied
applied

## Round 2 — 2026-12-18

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
