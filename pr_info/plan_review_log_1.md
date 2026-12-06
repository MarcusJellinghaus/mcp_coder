# review-plan review log 1

## Round 1 — 2026-12-06

**Findings**:

`pr_info/steps/step_4.md:41` — low — The footer has no rule for a resource whose `reset_at <= now`. The policy counts such a resource as full budget (factor 1). The footer still shows the old pre-reset values, e.g. `GitHub 100/5 000 · resets 14:32` after 14:32, with no attention colour, and the tooltip line does the same. This lasts until the next GitHub response; if no `github` source runs, it stays that way. Add an expired case to the text and to `_resource_line`, and a test for it.

`pr_info/steps/step_2.md:60` — low — The `stretch_factor` pseudocode reads `low.reset_at`, but `lowest_ratio` returns a `(name, RateLimitStatus)` tuple (DATA, line 68). It should unpack the tuple first, e.g. `_, s = low`. The same applies where `step_4.md:42-43` reads `low.reset_at` / `rem` / `limit`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 41), add an explicit rule for a resource whose reset_at <= now. The footer text and `_resource_line` tooltip line must stop showing the stale pre-reset remaining/limit values and the past reset time. For example, show the resource as reset/full budget, with no attention colour, so it matches the policy's factor-1 treatment. Add a test case to the step's test list covering the expired-reset display.
- In pr_info/steps/step_2.md (around line 60), fix the `stretch_factor` pseudocode to unpack the `(name, RateLimitStatus)` tuple returned by `lowest_ratio` before reading fields (e.g. `_, s = low`, then `s.reset_at`). Apply the same fix in pr_info/steps/step_4.md lines 42-43, where `low.reset_at` / `rem` / `limit` are read.

**Changes**:

applied
applied
applied
