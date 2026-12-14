# review-implementation review log 1

## Round 1 — 2026-12-14

**Findings**:

I found two low-severity findings and nothing that blocks merging; the 199 tests for the changed modules pass, including the `hub_ui_integration` dialog tests.

src/mcp_coder/services/issue_timeline/timeline.py:502 — low — A comment created after `now` goes into the running period, because `row.current` is treated as open-ended. Issue Decision 6 lists "comments after `now`" as top-level rows. The plan review raised this and it was never resolved, and `test_build_timeline_comment_after_now_in_current_period` now asserts the deviation, so the issue author needs to confirm which behaviour is intended.
tests/services/issue_timeline/test_timeline.py:560 — low — The build-match tests only cover a different host and a different build number. No case has the same build number under a different job path, so the job-path half of the `(job_path, number)` key that the issue requires is not covered by any test.

**Decisions**:

tasks

- In src/mcp_coder/services/issue_timeline/timeline.py around line 502, make a comment created after `now` a top-level row instead of placing it in the running (`row.current`) period, as issue Decision 6 requires. Update `test_build_timeline_comment_after_now_in_current_period` in tests/services/issue_timeline/test_timeline.py to assert the top-level placement, and rename it to match.
- Add a build-match test in tests/services/issue_timeline/test_timeline.py (near line 560): a failure comment whose build URL has the same build number as a timeline build but a different job path must not be linked to that build. This covers the job-path half of the `(job_path, number)` key.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

src/mcp_coder/services/issue_timeline/timeline.py:442 — low — `_build_ref` repeats the parsing that `job_path_from_build_url` already does (`urlsplit`, the `/job/` search, splitting into segments) and then calls that function too, so the URL is parsed twice in two places. Split the segments once, take the build number from them, and drop the duplicated logic.

**Decisions**:

tasks

- In src/mcp_coder/services/issue_timeline/timeline.py around line 442, remove the duplicated URL parsing from `_build_ref` (the `urlsplit` call, the `/job/` search and the segment split). Parse the build URL once, take both the job path and the build number from that single result, and reuse `job_path_from_build_url` or its parsing instead of reimplementing it. Behaviour must stay the same, and the existing build-match tests must still pass.

**Changes**:

applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
