# Step 3 — New `PrHealth` fields: CI run URL, alerts skipped, trusted review counts

Change 5 (data part) and the counts of change 4. See
`pr_info/steps/summary.md`, section "2. `PrHealth` carries more of what it
fetches".

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
> Implement only this step, test first: add five additive fields with `None`
> defaults to `PrHealth` in `src/mcp_coder/workflows/pr_health/assess.py` and
> fill them in `_check_ci`, `_check_alerts` and `_check_review_comments`. The
> coordinator path (`first_hit_only=True`) and every existing verdict must
> stay unchanged. Run the project's checks for the changed modules and
> commit once.

## WHERE

- `src/mcp_coder/workflows/pr_health/assess.py`
- Tests: `tests/workflows/pr_health/test_assess.py`,
  `test_assess_full_mode.py`, `test_assess_review_comments.py`,
  `test_assess_open_pr.py` (whichever already covers the check being
  extended; reuse their fakes / `_review_comments_helpers.py`)

## WHAT

New `PrHealth` fields, appended before `lookup_error` (all keyword use; the
only positional construction is `PrHealth(issue_number)`):

```python
ci_run_url: str | None = None
alerts_skipped: int | None = None
trusted_threads: int | None = None
trusted_changes_requested: int | None = None
trusted_comments: int | None = None
```

Extend the class docstring by one paragraph: `ci_run_url` is the latest
run's `url` (with a PR or for the branch); `alerts_skipped` is
`AlertsResult.skipped` (HTTP 403/404: code scanning off or not accessible);
the three counts are the trusted items behind `trusted_feedback` (same
watermark filter, so `trusted_feedback` is true iff their sum is > 0), set
whenever `trusted_feedback` is set except on the `first_hit_only` early exit.

## HOW

- `_check_ci`: `ci_run_url=run.get("url") or None` in the same `replace`.
- `_check_alerts`: `alerts_skipped=result.get("skipped")` in the same `replace`.
- `_check_review_comments`: count while building the existing lists; the
  `first_hit_only` early return (`trusted_feedback=True` only) stays as is,
  counts `None`. Update its docstring "Returns" accordingly.

## ALGORITHM (`_check_review_comments`, full path)

```
trusted_threads = count(t in threads if ok(t))
reviews = [(r, r["submitted_at"]) for r in changes_requested]          # as today
comments = [(c, c["created_at"]) for c in conversation if issue and not is_marked(c["body"])]
watermark = ... (unchanged, computed when reviews or comments exist and issue is not None)
new_reviews  = [r for r, ts in reviews  if ts is None or watermark is None or ts > watermark]
new_comments = [c for c, ts in comments if ts is None or watermark is None or ts > watermark]
trusted_changes_requested = count(ok in new_reviews); trusted_comments = count(ok in new_comments)
trusted_feedback = trusted_threads + trusted_changes_requested + trusted_comments > 0
untrusted = [t for t in threads if not ok(t)] + [i for i in new_reviews + new_comments if not ok(i)]
```

Keep the order of `untrusted` items as today (threads, then the new items in
`dated` order: reviews before comments).

## DATA

`PrHealth` gains the five fields above; `escalation_target`, `merge_ready`
inputs and every existing field keep their values.

## Tests (write first)

- CI: with a PR and without one (branch CI), `ci_run_url` equals the fake
  run's `url`; a status without `run` / with an empty url gives `None`.
- Alerts: `skipped=403` → `alerts_skipped == 403`; a normal result → `None`.
- Review counts (full mode, issue with a watermark): 2 trusted threads +
  1 untrusted thread, 1 trusted changes-requested review newer and 1 older
  than the watermark, 1 trusted new comment and 1 ❌-marked comment →
  `(trusted_threads, trusted_changes_requested, trusted_comments) == (2, 1, 1)`
  and `trusted_feedback is True`.
- No trusted feedback → counts `(0, 0, 0)`, `trusted_feedback is False`.
- `assess_open_pr` (no issue): `trusted_comments == 0`; standing trusted
  changes-requested reviews all count.
- `first_hit_only=True` with a trusted thread → counts stay `None`.
