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
