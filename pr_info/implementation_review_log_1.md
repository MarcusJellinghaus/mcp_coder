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
