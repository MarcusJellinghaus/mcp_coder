# review-plan review log 1

## Round 1 — 2026-12-18

**Findings**:

pr_info/steps/step_1.md:17 — medium — The fixture list says the named files "already do" carry `commented_reviews`, but leaves out `tests/workflows/pr_health/test_checks_pr_cache.py`, which the issue lists. Its inline `PRFeedback` at line ~50 still lacks the key. Reading `feedback["commented_reviews"]` would then raise a KeyError that `_check_review_comments` swallows as a `"review_comments"` lookup error, so its existing tests would fail without an obvious cause. Name this file explicitly as one to update.
pr_info/steps/step_9.md:53 — low — "`add_done_callback(lambda f: self.refreshed.emit(f.result()))` inside `suppress(RuntimeError)`" can be read as wrapping the `add_done_callback` call. The `suppress` must be inside the callback, around the `emit`. Otherwise, emitting on a deleted dialog from the engine thread raises an unhandled error. Specify a bound-method callback whose body wraps the emit in `suppress(RuntimeError)`.
pr_info/steps/step_9.md:50 — low — `_on_refreshed` stores the outcome on the reused `_DIALOG`, and the plan never clears it. After a PAUSED refresh, every later reopen of the same dialog from the footer or the menu still shows "refresh failed: rate-limit pause", even with no refresh pending. Clear the stored outcome when the handler opens the dialog without a refresh, and add a test for it.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (~line 17), add tests/workflows/pr_health/test_checks_pr_cache.py to the files whose fixtures must gain the `commented_reviews` key: its inline `PRFeedback` near line 50 lacks it, so `_check_review_comments` would swallow the KeyError as a review_comments lookup error and the existing tests would fail. Name it as a file to update, not one that already carries the key.
- In pr_info/steps/step_9.md (~line 53), replace the lambda wording with a bound-method done-callback. That method's body wraps `self.refreshed.emit(f.result())` in `suppress(RuntimeError)`, so emitting on a deleted dialog from the engine thread raises nothing. The `suppress` must not wrap the `add_done_callback` call.
- In pr_info/steps/step_9.md (~line 50), make the handler clear the stored refresh outcome on the reused `_DIALOG` when it opens the dialog without a refresh (from the footer or the menu). Add a test: after a PAUSED refresh, reopen the dialog without a refresh and check it no longer shows 'refresh failed: rate-limit pause'.

**Changes**:

applied
applied
applied
applied
