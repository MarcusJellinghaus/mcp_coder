# review-implementation review log 1

## Round 1 — 2026-12-25

**Findings**:

`src/mcp_coder/workflows/vscodeclaude/cycle.py:183` — low — No test covers the intended change "orphans are also removed after a rate limit in the cache build or the assessment". That path builds the assessments offline, then runs cleanup. Add a cycle test where `build_cached_issues_by_repo` raises `GitHubRateLimitError`, an offline `REMOVE_MISSING` assessment is supplied, and the test asserts that the record is removed and one `removed_missing` outcome is recorded before the re-raise.

**Decisions**:

tasks

- Add a test for src/mcp_coder/workflows/vscodeclaude/cycle.py (around line 183) covering the rate-limit path: make `build_cached_issues_by_repo` raise `GitHubRateLimitError`, supply an offline `REMOVE_MISSING` assessment for an orphaned session, and assert that the session record is removed and exactly one `removed_missing` outcome is recorded before the `GitHubRateLimitError` is re-raised.

**Changes**:

applied
applied

## Round 2 — 2026-12-25

**Findings**:

`docs/coordinator-vscodeclaude.md:233` — low — The docs say dirty folders never reach the restart branch check. But `_prepare_restart_branch` (`session_restart.py:155`) still returns `Dirty` if the folder became dirty after the assessment, which gives the skip reason `branch check: Dirty`. The list of restart skip reasons at `docs/coordinator-vscodeclaude.md:243-252` leaves `Dirty` out. Either list `Dirty` as a rare skip reason (the folder changed after the assessment), or remove the now-redundant dirty check from the code.

**Decisions**:

tasks

- In docs/coordinator-vscodeclaude.md (around lines 233 and 243-252), state that a folder can still fail the restart branch check as `Dirty` when it became dirty after the assessment, and add `branch check: Dirty` to the list of restart skip reasons as a rare case. Keep the dirty check in `_prepare_restart_branch` (session_restart.py:155), because it guards that race.

**Changes**:

applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
