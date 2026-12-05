# review-plan review log 1

## Round 1 — 2026-12-05

**Findings**:

pr_info/steps/step_4.md:62 — medium — `_approved` returns `False` ("not approved") when the review data could not be fetched. In that case mcp-workspace's fallback sets `feedback["unavailable"]["threads"]` and leaves `changes_requested` empty, and after MW3 also `approvals`. Under the issue's rule (`None` = unknown) the result must be `None`. Return `None` when `"threads" in feedback["unavailable"]`, and add that row to the `approved` table test at step_4.md:96.
pr_info/steps/step_4.md:19 — medium — Step 4 makes `first_hit_only` a required keyword, but WHERE lists only the `checks.py` call and the `_assess` helper. `test_assess.py` also calls `assess_pr` directly in the step-1 `TestResolvePrTarget` / `TestCheckCi` rewrites and the step-3 tests for `lookup_error`, rate limits and log level. Those calls need custom `branch_cache` / `ci_manager` / `pr_cache` mocks that `_assess` (step_1.md:180) can't take. List those call sites, or give `_assess` mock-override parameters, so step 4 lands green in one commit.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 62), change the `_approved` spec to return `None` (unknown), not `False`, when `"threads" in feedback["unavailable"]`, because the review data could not be fetched. Add a matching row (unavailable threads -> `None`) to the `approved` table test described near step_4.md:96.
- In pr_info/steps/step_4.md (WHERE section, around line 19), list every direct `assess_pr` call site in `test_assess.py` that needs the new required `first_hit_only` keyword. These are the step-1 `TestResolvePrTarget` / `TestCheckCi` rewrites and the step-3 tests for `lookup_error`, rate limits and log level. Either list those calls explicitly with `first_hit_only=` added, or extend the `_assess` helper (step_1.md:180) with mock-override parameters for `branch_cache`, `ci_manager` and `pr_cache` and route those tests through it. Step 4 must land green in one commit.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-05

**Findings**:

pr_info/steps/step_3.md:97 — low — The spec doesn't say where in `_check_review_comments` the `"feedback"` entry is added to `lookup_error` (when `feedback["unavailable"]` is non-empty) relative to the trusted-thread early return. If it is added after that return, a first-hit result with a trusted thread and unavailable comments leaves `"feedback"` out of `lookup_error`. State that it is recorded right after `pr_cache.feedback(...)` returns, before the early return.
pr_info/steps/step_3.md:76 — low — Only `docs/repository-setup/github.md` is updated. `docs/hub/data-inventory/pr.md:15` and `:33` still point the hub (#1574/F3) to `_resolve_pr_target (checks.py:99)` and `_check_review_comments (checks.py:270)`, and both functions move to `assess.py`. Add those two references to the docs edit.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 97), say that `_check_review_comments` adds `"feedback"` to `lookup_error` (when `feedback["unavailable"]` is non-empty) right after `pr_cache.feedback(...)` returns. That must happen before the trusted-thread early return, so a first-hit result still records it.
- In pr_info/steps/step_3.md (docs edit, around line 76), also update `docs/hub/data-inventory/pr.md` lines 15 and 33. They should point `_resolve_pr_target` and `_check_review_comments` to their new location in `assess.py` instead of `checks.py:99` / `checks.py:270`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-05

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
