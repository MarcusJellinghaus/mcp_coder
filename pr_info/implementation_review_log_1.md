# review-implementation review log 1

## Round 1 — 2026-12-10

**Findings**:

`src/mcp_coder/hub/core/cycles/interactive_launch.py:470` — low — When a timer run retries an issue whose back-off has expired, the back-off is renewed for every retried issue that has no success outcome. That includes issues the run never actually tried and that did not fail, e.g. the full pass's fresh decision held a planned restart as SKIP. The requested path treats those cases as neutral (`"skipped"`), so the two paths disagree, and such issues wait a longer back-off for no reason.

`src/mcp_coder/hub/core/cycles/interactive_launch.py:508` — low — A requested run counts occupied slots once, at the start of the batch. Each launch op (`:633`) checks that count instead of recounting under its own `SESSIONS_LOCK`. A session that a user Open-session action or the CLI starts while the batch runs is missed, so the run can launch past `max_sessions`.

`src/mcp_coder/hub/core/cycles/interactive_launch.py:330` — low — The interactive signature only covers `STATUS_ROWS` of the cycle's own repos. When a slot frees up in a hidden repo or one with the interactive toggle off, no run is requested. Launches queued at capacity in covered repos then wait for the 3-min fallback timer instead of reconciling on the change.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/cycles/interactive_launch.py around line 470 (timer-path retry of issues whose back-off expired), renew the back-off only for issues the run actually tried that ended in a failure outcome. Treat outcomes where the issue was not tried or did not fail (e.g. a planned restart held as SKIP by the full pass's fresh decision) as neutral, the same way the requested path treats "skipped". Add a unit test covering a retried issue whose fresh decision is SKIP: assert its back-off is not renewed.
- In src/mcp_coder/hub/core/cycles/interactive_launch.py, the requested-run batch counts occupied slots once at line ~508. Make each launch op (~line 633) recount occupied sessions under its own SESSIONS_LOCK before launching, and stop launching once max_sessions is reached. A session started during the batch by a user Open-session action or the CLI must then count against capacity. Add a unit test where a session is started between batch start and a launch op: assert the batch does not exceed max_sessions.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

`src/mcp_coder/workflows/vscodeclaude/assessment.py:300` — low — A session that goes inactive during launch grace is left without an `inactive_since` stamp. When grace ends its STATUS_ROWS kind stays SKIP, so the interactive signature does not change and no run is requested. Stamping, and with it the 5-min clock, waits for the 3-min fallback timer run. A launch whose window closes or fails within 60 s can therefore take up to about 8 min to restart or clean up, not 5.

`src/mcp_coder/workflows/vscodeclaude/assessment_layers.py:177` — low — `CONFIRMING_REASON` hard-codes "5 min" instead of deriving it from `INACTIVE_CONFIRM_SECONDS`. Changing the constant would make the why-line, the cleanup "Skipping" line and the docs that quote it wrong without any error.

**Decisions**:

tasks

- In src/mcp_coder/workflows/vscodeclaude/assessment.py around line 300, make sure a session that goes inactive during launch grace gets reconciled when grace ends, without waiting for the 3-min fallback timer. Either stamp `inactive_since` while the session is still in grace, so the 5-min confirm clock starts at once, or have the interactive signature or wake schedule account for the grace expiry so that grace ending requests a run. Add a unit test: a session goes inactive during launch grace, and once grace expires it is stamped or reconciled without a fallback timer run.
- In src/mcp_coder/workflows/vscodeclaude/assessment_layers.py at line 177, build `CONFIRMING_REASON` from `INACTIVE_CONFIRM_SECONDS` (e.g. minutes = INACTIVE_CONFIRM_SECONDS // 60) instead of hard-coding "5 min", so the why-line and the cleanup "Skipping" line follow the constant.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
