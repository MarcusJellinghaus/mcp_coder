# review-implementation review log 1

## Round 1 — 2026-12-06

**Findings**:

`docs/hub/data-inventory/pr.md:15` — low — The new line refs are already out of date: `assess.py:226` should be `assess.py:235` for `_resolve_pr_target`, and `assess.py:358` should be `assess.py:367` for `_check_review_comments`. Other rows still point at `checks.py:39`, `checks.py:220`, `checks.py:335-343` and `checks.py:360-374` for code that moved to `assess.py` (`_review_comments_watermark`, `_check_alerts`, the watermark fetch and the untrusted-feedback detection).
`tests/workflows/pr_health/test_assess.py:508` — low — `test_assess_writes_nothing` checks that `_no_cache_write` was not called, but that fixture only patches `checks.update_issue_labels_in_cache`, which `assess_pr` cannot reach. The assertion always passes; only the `hasattr` checks guard the "writes nothing" contract.

**Decisions**:

tasks

- In docs/hub/data-inventory/pr.md, update every code reference that the split made stale: change `assess.py:226` to `assess.py:235` (`_resolve_pr_target`) and `assess.py:358` to `assess.py:367` (`_check_review_comments`). Repoint the rows that still cite `checks.py:39`, `checks.py:220`, `checks.py:335-343` and `checks.py:360-374` to the current `assess.py` locations of `_review_comments_watermark`, `_check_alerts`, the watermark fetch and the untrusted-feedback detection. Get each line number from the current source.
- In tests/workflows/pr_health/test_assess.py, fix `test_assess_writes_nothing` (around line 508) so its no-write assertion can actually fail. Patch the write paths that `assess_pr` could reach, at the names the assess module looks up (the label/cache update helpers it imports or could import), and assert none of them is called. Alternatively, drop the `_no_cache_write` assertion and replace it with a check that would catch a real write. Keep the existing `hasattr` checks.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
