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

## Round 2 — 2026-12-18

**Findings**:

pr_info/steps/step_8.md:34 — high — Steps 7 and 8 together create an import cycle. Step 8's `footer/repo_alerts.py` imports `ACTION_ID` from `actions.security_alerts`, and step 7's `actions/security_alerts.py` imports `hhmm` from `footer.base` (`pr_info/steps/step_7.md:51`). `engine.py` imports `.actions.base` (line 23) before `.footer.base` (line 31), and `app.py` imports `.actions.labels`. So the hub loads the actions package first: `actions/__init__` → `security_alerts` → `footer.base` → `footer/__init__` → `footer/repo_alerts` → `actions.security_alerts`, which is still half-loaded and has no `ACTION_ID` yet → ImportError. Fix: define the action id where both modules can import it without a cycle (e.g. `sources/repo_alerts.py`), or keep `actions/security_alerts.py` from importing the `footer` package.
pr_info/steps/step_3.md:72 — low — The signature pseudo-code `dict(sorted(sc))` sorts the dict's keys only, so `dict()` raises ValueError on a key like `"high"`. Use `dict(sorted(sc.items()))`, or `json.dumps(..., sort_keys=True)`.

**Decisions**:

tasks

- Fix the import cycle between pr_info/steps/step_7.md and pr_info/steps/step_8.md. Define the security-alerts `ACTION_ID` in a module that both `actions/security_alerts.py` and `footer/repo_alerts.py` can import without loading the other package, e.g. `sources/repo_alerts.py`. Update step 7 to import `ACTION_ID` from there and step 8 (~line 34) to stop importing it from `actions.security_alerts`. As an alternative, make `actions/security_alerts.py` stop importing from the `footer` package. Either way, state the final import direction explicitly in both steps.
- In pr_info/steps/step_3.md (~line 72), change the signature pseudo-code from `dict(sorted(sc))` to `dict(sorted(sc.items()))`. `dict()` of the sorted keys alone raises ValueError on a key like "high".

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-18

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
