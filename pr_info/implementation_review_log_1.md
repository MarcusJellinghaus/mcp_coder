# review-implementation review log 1

## Round 1 — 2026-12-06

**Findings**:

src/mcp_coder/workflows/vscodeclaude/cleanup.py:357 — medium — The stale pass's SKIP branch records a `skipped` outcome even when `_retry_to_be_deleted` already deleted that folder and recorded `deleted` for it. The retry checks only liveness and `guard_reason`, so a queued folder whose decision is SKIP for "dirty", "unverified git status (...)" or "issue facts unknown" gets both `deleted` and `skipped` in the same run. That breaks the issue's "exactly one emitter per action, no duplicates" rule. The `folder not in retried` check at line 323 covers only the DELETE branch; apply the same check here, and add a test with a retried folder whose decision is SKIP.
docs/hub/data-inventory/session.md:49 — low — The `session_capacity` row still points to `commands_vscodeclaude.py:431-448` for the capacity line. That line is now in `cycle.py` (`_launch_for_repos`), so the reference is out of date in the doc this PR updates.

**Decisions**:

tasks

- In src/mcp_coder/workflows/vscodeclaude/cleanup.py around line 357, guard the stale pass's SKIP branch with the same `folder not in retried` check used for the DELETE branch at line 323, so a folder that `_retry_to_be_deleted` already deleted (and recorded as `deleted`) does not also record a `skipped` outcome in the same run. Add a test where a queued folder is deleted by the retry and its stale-pass decision is SKIP (e.g. reason "dirty"); assert exactly one outcome (`deleted`) is emitted for it.
- In docs/hub/data-inventory/session.md line 49, update the `session_capacity` row's reference from `commands_vscodeclaude.py:431-448` to the capacity line's new location in `cycle.py` (`_launch_for_repos`).

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

src/mcp_coder/workflows/vscodeclaude/cleanup.py:217 — medium — `_retry_to_be_deleted` records `deleted` for any queued folder that still has a session, whatever that session's decision is. Round 1's `retried` dedupe covers only the stale pass's DELETE and SKIP branches. When a queued folder's issue was reopened and its decision is now HOLD or RESTART, the same session gets a second outcome: the cycle has already recorded HOLD as `skipped` (cycle.py:229), and for RESTART, restart still processes the session and records `restarted`. This breaks the issue's "one emitter per action, no duplicates" rule, and no test covers a retried folder with a HOLD or RESTART decision.

**Decisions**:

tasks

- In src/mcp_coder/workflows/vscodeclaude/cleanup.py (`_retry_to_be_deleted`, ~line 217) and the cycle/restart paths (cycle.py ~line 229 HOLD `skipped` record, and the restart pass's `restarted` record), make each queued folder that the retry handles get exactly one outcome in a run. Use the round-1 approach: pass the `retried` set through, then skip the HOLD `skipped` record and skip restart processing/`restarted` record for folders that `_retry_to_be_deleted` already deleted. Add tests with a retried folder whose decision is HOLD and one whose decision is RESTART. Each test asserts that exactly one outcome (`deleted`) is emitted for that folder.

**Changes**:

applied
applied

## Round 3 — 2026-12-06

**Findings**:

`src/mcp_coder/workflows/vscodeclaude/cycle.py:242` — medium — Whether the outcomes list is passed changes what the cycle does, not just what it reports. With `outcomes` set, folders that the `.to_be_deleted` retry deleted are left out of restart (lines 265-272). With `outcomes=None`, as on the CLI path, those folders still go to restart. Two callers that differ only in whether they collect outcomes can get different restart behaviour. Collecting `deleted_by_retry` whether or not `outcomes` is given would fix this, but it changes the CLI call shape, so it needs a decision.

**Decisions**:

dismiss

**Changes**:

dismiss
