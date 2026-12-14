# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

I've read the plan, the issue, its blockers and the current `issue_timeline` code; one finding below.

pr_info/steps/step_1.md:50 — high — Step 1 adds `PrEvent` to `TimelineRow` but leaves `render.py` alone until step 2. In `render.row_cells` (`render.py:147`), any row that isn't a `Period` or `StateChange` falls through to `row.build`, so after step 1 mypy reports `"PrEvent" has no attribute "build"` and step 1 cannot finish with checks green. Fix: move the `isinstance(row, PrEvent)` branch of `row_cells` (with `_pr_who`) into step 1 and add `render.py` / `test_render.py` to step 1's WHERE, or merge steps 1 and 2.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, move the `isinstance(row, PrEvent)` branch of `render.row_cells` (render.py:147), together with the `_pr_who` helper and its tests, from step 2 into step 1. Add `render.py` and `test_render.py` to step 1's WHERE section so mypy passes once `PrEvent` joins `TimelineRow`. Then remove that work from pr_info/steps/step_2.md so it isn't planned twice. If moving it leaves step 2 nearly empty, merge steps 1 and 2 instead.

**Changes**:

applied
applied

## Round 2 — 2026-12-14

**Findings**:

`pr_info/steps/step_1.md:29` — medium — Adding `IssuePR`, `IssuePRs` and `query_issue_prs` to the shim's `__all__` breaks `tests/test_mcp_workspace_github_smoke.py:17`, which asserts `len(__all__) == 54` (57 after this change), so step 1's checks will fail as written. Fix: add that test file to step 1's WHERE and change the count to 57. For the shim change to follow TDD, also add a parametrized `test_issue_prs_names_exported` in `tests/test_mcp_workspace_github_exports.py` (same pattern as the existing `*_names_exported` tests), and list both test files in `summary.md` Files.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add tests/test_mcp_workspace_github_smoke.py to step 1's WHERE section and plan to change the `len(__all__) == 54` assertion at line 17 to 57. That covers the new shim exports `IssuePR`, `IssuePRs` and `query_issue_prs`. In the same step, add a parametrized `test_issue_prs_names_exported` in tests/test_mcp_workspace_github_exports.py, following the existing `*_names_exported` tests. List both test files in the Files section of pr_info/steps/summary.md.

**Changes**:

applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
