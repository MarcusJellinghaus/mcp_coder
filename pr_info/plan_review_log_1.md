# review-plan review log 1

## Round 1 — 2026-12-18

**Findings**:

`pr_info/steps/summary.md:73` — medium — Step 1 lets untrusted conversation comments count on PR rows without an issue (newer than the handled watermark → `untrusted_feedback`). Today those comments are ignored, so any non-bot outsider's comment would now turn the row dark red with an `untrusted feedback` flag until someone marks it handled. The issue only asks for trusted comments to count, and says "dark red for untrusted as today". Either confirm this with the user and add it to the step 8 docs, or limit the change to trusted comments.
`pr_info/steps/step_6.md:43` — low — `watermark_changed(health, handled_at)` has no defined result when `health` is None. That happens when a PR row's first assessment failed and `entry.row.health` stays None. If it returns True, a failing PR with a stored watermark is re-assessed on every `pr_health` run instead of waiting the 2-minute `RECHECK`. Define it as False for `health is None`, and add a test.

**Decisions**:

tasks

- In pr_info/steps/summary.md (around line 73) and the step that implements comment counting for PR rows without an issue, limit the change to trusted conversation comments: untrusted comments on PRs without an issue stay ignored as today (no `untrusted_feedback` flag, no dark-red row from them). State this explicitly in the plan, and add a planned test asserting that an untrusted comment newer than the handled watermark on a no-issue PR row does not change its colour or flags.
- In pr_info/steps/step_6.md (around line 43), define `watermark_changed(health, handled_at)` to return False when `health` is None, so a PR row whose first assessment failed waits for the normal RECHECK interval instead of being re-assessed on every `pr_health` run. Add a planned unit test for the `health is None` case with a stored watermark.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-18

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
