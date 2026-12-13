# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_3.md:76 — low — The single `except Exception` (also in the `summary.md:80` decision) departs from the issue's error list. The issue names `DispatchLockError`, `GitHubRateLimitError` and branch-lookup errors explicitly, and leaves everything else to `ActionRunner._run` / `action_error`. Narrow the catch to that list, or record in the summary that this departure from the issue is deliberate.
pr_info/steps/step_2.md:65 — low — The Launch-bot-off why-line `"{LAUNCH_BOT_OFF} — the scheduled job escalates to {label}"` says the scheduled job will escalate. The issue only allows "may" (the scheduled job may not run or may skip the repo). Change the wording to e.g. "the scheduled job may escalate to {label}".
pr_info/steps/step_6.md:81 — low — The "~30 s" acceptance test stops once `wake_at()` is at most 30 s away. Add a second poll at the wake time where the fake `mergeable_state` now returns `dirty`, and assert the fact shows the conflict. That covers the full acceptance path: forced poll → `unknown` → wake → conflict.

**Decisions**:

tasks

- In pr_info/steps/step_3.md:76, narrow the single `except Exception` to the errors the issue lists: `DispatchLockError`, `GitHubRateLimitError` and the branch-lookup errors. Leave every other exception to `ActionRunner._run` / `action_error`. Update the matching decision in pr_info/steps/summary.md:80 to match.
- In pr_info/steps/step_2.md:65, change the Launch-bot-off why-line from "the scheduled job escalates to {label}" to "the scheduled job may escalate to {label}", as the issue requires.
- In pr_info/steps/step_6.md:81, extend the ~30 s acceptance test. After asserting that `wake_at()` is at most 30 s away, run a second poll at the wake time with the fake `mergeable_state` returning `dirty`. Assert that the fact now shows the conflict, so the test covers the full path: forced poll → unknown → wake → conflict.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

pr_info/steps/step_3.md:62 — medium — The catch list targets the wrong branch-lookup error. `check_pr_health` (`workflows/pr_health/checks.py:100-101`) handles `BranchLookupError`, `ValueError` and `GithubException` itself and returns `{}`. Only branch-lookup errors outside those types reach the caller. So the `BranchLookupError` entry in `_HAND_OVER_ERRORS` can never trigger, and the errors the issue asked to catch go to `ActionRunner._run` instead. That path drops the fresh issue and the `pr_health` force. Fix: either catch what actually gets through (needs a broad catch after `raise_if_rate_limited`), or remove `BranchLookupError` and say in the step that such errors go to `ActionRunner._run` on purpose.
pr_info/steps/step_3.md:109 — medium — The test "rate limit / branch error from `check_pr_health` → not ok with fresh issue" mocks `check_pr_health` to raise `BranchLookupError`, which the real function never raises. The test passes, but it doesn't cover the issue's requirement. Base the test on the error type that really gets through, once the step 3 line 62 finding is resolved.
pr_info/steps/summary.md:82 — medium — The "Hand-to-bot errors" decision (also design change 4 at `summary.md:49`) has the same `BranchLookupError` mistake. It should match whatever step 3 decides.

**Decisions**:

tasks

- In pr_info/steps/step_3.md:62, remove `BranchLookupError` from `_HAND_OVER_ERRORS`. `check_pr_health` already handles `BranchLookupError`, `ValueError` and `GithubException` itself and returns `{}`, so that entry can never trigger. Keep `DispatchLockError` and `GitHubRateLimitError`. Add a sentence to the step: any other branch-lookup error reaches `ActionRunner._run` / `action_error`, and that is deliberate.
- In pr_info/steps/step_3.md:109, change the test so it mocks `check_pr_health` to raise `GitHubRateLimitError` instead of `BranchLookupError`, and keep the assertion that the result is not ok with a fresh issue. Add one test where `check_pr_health` returns `{}`, the path a swallowed branch-lookup failure takes, and assert the resulting behaviour.
- Update pr_info/steps/summary.md:82 (the "Hand-to-bot errors" decision) and design change 4 at summary.md:49 to match step 3. Drop `BranchLookupError` from the caught list. Note that `check_pr_health` handles branch-lookup errors itself and returns `{}`, and that any other error goes to `ActionRunner._run` on purpose.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
