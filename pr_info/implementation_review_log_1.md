# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

`src/mcp_coder/hub/core/assess/interactive_session.py:140` — low — "launches next cycle" only checks `capacity.current < capacity.max_sessions`. With one free slot and several `create` rows, every one of those rows says it launches next cycle, but the cycle starts only one.
`src/mcp_coder/hub/core/assess/interactive_session.py:70` — low — An active single session gets `open_mode="workspace"` before `issue_open` is checked. Open session is therefore offered on rows whose issue is closed, though the issue limits R-50 to "open rows of configured repos".

**Decisions**:

tasks

- In src/mcp_coder/hub/core/assess/interactive_session.py around line 140, stop labelling every `create` row "launches next cycle" when there is only one free slot. Label only as many rows as `capacity.max_sessions - capacity.current`, in the order the cycle launches them; give the rest a queued or waiting label. If the launch order isn't available at that point, change the wording so it doesn't promise a launch. Add a test with one free slot and several `create` rows.
- In src/mcp_coder/hub/core/assess/interactive_session.py around line 70, check `issue_open` before setting `open_mode="workspace"` for an active single session, so rows whose issue is closed don't offer Open session (R-50 covers only open rows of configured repos). Add a test showing that a closed-issue row with an active session gets no open_mode.

**Changes**:

rebase-needed

**Escalate reason**: rebase
