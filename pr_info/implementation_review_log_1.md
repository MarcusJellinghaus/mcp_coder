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
