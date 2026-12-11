# review-plan review log 1

## Round 1 — 2026-12-11

**Findings**:

`pr_info/steps/step_2.md:17` — low — Step 2 leaves `docs/hub/data-model.md:476` unchanged. That row says `PrHealth.lookup_error` comes from "G3; incl. `CIStatusData.lookup_failed`", which becomes stale once Step 1 removes the `lookup_failed` branch from `_check_ci`. Step 2 should change it to say a branch-CI exception records `"ci"`.

**Decisions**:

tasks

- In pr_info/steps/step_2.md, add a change to docs/hub/data-model.md:476: replace the `PrHealth.lookup_error` source note "G3; incl. `CIStatusData.lookup_failed`" with wording that says an exception during the branch-CI lookup records "ci". Step 1 removes the `lookup_failed` branch from `_check_ci`, so the current text will be wrong after it.

**Changes**:

applied
applied

## Round 2 — 2026-12-11

**Findings**:

`pr_info/steps/step_1.md:30` — medium — The issue's acceptance criterion says "A PR-lookup failure records the `ci` lookup error". Its decisions note that with the real cache `branch_ci_status` usually fails as well, giving `lookup_error == ("pr", "ci")`. The rewritten `test_pr_lookup_raises_keeps_branch_and_checks_branch_ci` leaves `branch_ci_status` on its successful default and asserts `lookup_error == ("pr",)`, so no test covers that criterion. Fix: set `pr_cache.branch_ci_status.side_effect = RuntimeError(...)` in that test. Then assert `lookup_error == ("pr", "ci")`, `ci_status is None`, and both "Failed to look up PR" and "Failed to check CI status" WARNING records.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add a test for the acceptance criterion "A PR-lookup failure records the `ci` lookup error". Keep `test_pr_lookup_raises_keeps_branch_and_checks_branch_ci` as it is and add a sibling test. In it, the PR lookup raises and `pr_cache.branch_ci_status.side_effect = RuntimeError(...)` is set too. Assert `lookup_error == ("pr", "ci")` and `ci_status is None`, and assert that both the "Failed to look up PR" and the "Failed to check CI status" WARNING records are logged.

**Changes**:

applied
applied

## Round 3 — 2026-12-11

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
