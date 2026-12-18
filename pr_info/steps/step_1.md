# Step 1 — Conversation comments count on PRs without an issue (handled watermark)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the code. Keep the change to what this step
> lists. One commit for the step.

## WHERE

- `src/mcp_coder/workflows/pr_health/assess.py`
- `src/mcp_coder/hub/core/assess/pr_cell.py` (tooltip wording only)
- Tests: `tests/workflows/pr_health/test_assess_open_pr.py`,
  `tests/hub/core/assess/test_pr_cell.py`

## WHAT

```python
def assess_open_pr(
    pr: OpenPullRequest,
    *,
    pr_cache: PullRequestCache,
    trusted: frozenset[str],
    handled_at: str | None = None,
    log_level: int = logging.WARNING,
) -> PrHealth: ...

def _counts_on_pr_row(login: str | None, pr_author: str | None) -> bool:
    """False for the PR author (casefolded) and for logins ending in "[bot]"."""
```

`pr_cell.py`: new constant `_HANDLED = "trusted, newer than marked handled"`.

## HOW

- `assess_open_pr` seeds the watermark before any check:
  `_with_pr(PrHealth(None, branch=pr["head_branch"], review_watermark=handled_at), pr)`.
  It is therefore kept on every path (untrusted author, failed checks).
- `_check_review_comments` (no-issue path only; the issue path is unchanged):
  - conversation comments are collected: not `is_marked`,
    `_counts_on_pr_row(c["author"], pr["user"])` and trusted (`ok(c)`).
    Untrusted conversation comments stay ignored on PRs without an issue, as
    today: they never reach `untrusted_feedback` (no `untrusted feedback`
    flag, no dark-red row from them). Untrusted threads and changes-requested
    reviews go to `untrusted_feedback` as today;
  - the watermark is `health.review_watermark` (no label events read);
  - only comments are filtered by it; changes-requested reviews and threads
    stay standing;
  - `review_watermark` in the returned health stays `health.review_watermark`.
- `pr_cell._review_flags`: source wording of the `comments` flag =
  `_STANDING` without a watermark, `_HANDLED` when `health.issue_number is None`,
  else `_NEWER`. `changes requested` uses `_NEWER` only when a watermark is set
  **and** `issue_number is not None`; otherwise `_STANDING`.
- Update the docstrings of `PrHealth` (`review_watermark`: on a PR without an
  issue, the handled watermark passed to `assess_open_pr`), `assess_open_pr`
  and `_check_review_comments` (without an issue: trusted conversation
  comments only; untrusted ones are ignored).

## ALGORITHM (`_check_review_comments`, no-issue branch)

```
comments = [(c, c["created_at"]) for c in conv
            if not is_marked(c["body"]) and _counts_on_pr_row(c["author"], pr["user"])
            and ok(c)]                         # untrusted comments ignored, as today
watermark = health.review_watermark            # issue is None
new_reviews = [r for r, _ in reviews]          # never filtered without an issue
new_comments = newer(comments)                 # ts is None or watermark is None or ts > watermark
counts / untrusted / trusted_feedback as today from new_reviews + new_comments
# new_comments holds trusted comments only, so untrusted = untrusted threads + reviews
```

## DATA

- `PrHealth.review_watermark`: `str | None` — label watermark (issue rows) or
  handled watermark (PR rows). Timestamps are compared as strings, as today.
- `trusted_comments` on PR rows: trusted comments newer than the watermark,
  not by the PR author, not by `*[bot]`.
- `untrusted_feedback` on PR rows: untrusted threads and changes-requested
  reviews only, as today; never conversation comments.

## Tests (write first)

`test_assess_open_pr.py` — replace `TestFeedbackWithoutIssue`'s
"comments never count" cases with:
- a trusted comment counts without `handled_at` (`trusted_comments == 1`,
  `trusted_feedback is True`, `label_events` not called);
- a comment older than `handled_at` does not count, a newer one does;
- `changes_requested` older than `handled_at` still counts;
- comments by the PR author (`"owner"`, also different case) and by
  `"dependabot[bot]"` do not count;
- an untrusted comment newer than `handled_at` (and one without `handled_at`)
  is ignored: `untrusted_feedback == ()`, `trusted_comments == 0`,
  `trusted_feedback is False`;
- `health.review_watermark == handled_at`, also for an untrusted PR author.

`test_pr_cell.py`: PR-row health (`issue_number=None`, `review_watermark` set,
`trusted_comments=2`, `trusted_changes_requested=1`) gives comments source
`"2 trusted, newer than marked handled"` and changes-requested source
`"1 trusted"`; the issue-row case keeps `NEWER`.
