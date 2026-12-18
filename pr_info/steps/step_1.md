# Step 1 — "Comment" reviews counted as trusted review feedback

## LLM prompt
Read `pr_info/steps/summary.md` (section "Shared layer") and this file. Implement step 1
only: count "Comment" reviews (`PRFeedback.commented_reviews`) in
`_check_review_comments`, tests first. One commit: tests + implementation + docs.

## Precondition
`mcp_workspace.github_operations.pr_types.PRFeedback` must have the key
`commented_reviews` in the installed environment. If it does not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE
- `src/mcp_coder/workflows/pr_health/assess.py`
- `tests/workflows/pr_health/test_review_comments_commented.py` (new; reuse
  `tests/workflows/pr_health/_review_comments_helpers.py`)
- Fixtures: every inline `PRFeedback` dict in tests must carry `"commented_reviews": []`
  (`_empty_pr_feedback`, `test_checks.py`, `test_checks_warm_cache.py`,
  `tests/hub/core/test_pr_rows.py` already do). **Update**
  `tests/workflows/pr_health/test_checks_pr_cache.py`: its inline `PRFeedback` (near
  line 50) lacks the key, so `_check_review_comments` would swallow the `KeyError` as a
  `"review_comments"` lookup error and its existing tests would fail. Add the key wherever
  else one is still missing.
- Docs: `.claude/skills/pr_comment_triage/SKILL.md`, `docs/coordinator-vscodeclaude.md`
  (section "PR-health checks for `status-10:pr-created`", item "New review feedback"),
  `docs/hub/data-model.md` (`PrHealth` field list).

## WHAT
- `PrHealth.trusted_comment_reviews: int | None = None` (after `trusted_comments`).
- `_check_review_comments(...)` — same signature; new local list `comment_reviews`.
- No new public function. `_counts_on_pr_row` is reused for reviews (docstring: "a
  conversation comment or a 'Comment' review").

## HOW
- Use `ChangesRequestedData` as the item type (`CommentedReviewData` is an alias; the
  existing `FeedbackItem` union covers it). The key is required on `PRFeedback`: read
  `feedback["commented_reviews"]`.
- `escalation_target`, `merge_ready`, `checks.py` need no change (they use
  `trusted_feedback`).

## ALGORITHM
```
comment_reviews = [(r, r["submitted_at"]) for r in feedback["commented_reviews"]
                   if not (r["author"] or "").endswith("[bot]")
                   and not is_marked(r["body"]) and ok(r)
                   and (issue is not None or _counts_on_pr_row(r["author"], pr["user"]))]
label events read when: reviews or comments or comment_reviews   (issue rows only)
trusted_comment_reviews = len(newer(comment_reviews))
trusted_feedback = threads + changes_requested + comments + comment_reviews > 0
# comment_reviews never extend `untrusted` (they are trusted-only by construction)
```

## DATA
`PrHealth(..., trusted_comment_reviews=N)`; set on every path where the other three
trusted counts are set (not on the `first_hit_only` early exit at a trusted thread).

## Tests (write first)
- Issue row: trusted "Comment" review newer than the 91 → 10 watermark counts
  (`trusted_comment_reviews == 1`, `trusted_feedback is True`); older one does not.
- Issue row with only a "Comment" review → `label_events` is read.
- PR row (`assess_open_pr`, `handled_at=`): newer than handled watermark counts; older
  does not; PR author's own review does not count.
- `[bot]` review (e.g. `copilot-pull-request-reviewer[bot]`): not counted, not in
  `untrusted_feedback`, on issue and PR rows.
- Untrusted non-bot review: not counted, not in `untrusted_feedback`, no WARNING.
- ❌-marked body not counted.
- Review followed by an approval from the same reviewer still counts.
- `escalation_target(health) == "pr_review_comments"` for a status-10 issue whose only
  feedback is a trusted "Comment" review.

## Docstrings to update
`PrHealth` (new count; handled watermark now filters conversation comments and
"Comment" reviews), `assess_open_pr`, `_check_review_comments`, `_counts_on_pr_row`.
