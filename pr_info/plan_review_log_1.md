# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

pr_info/steps/step_4.md:52 — high — The rule "tests that import/patch the moved functions directly → pr_ops" is wrong for patches. Step 4 has `core.py` import the five names from `.pr_ops` and keep calling them through its own namespace (line 34). A patch of `create_pr.pr_ops.create_pull_request`, `_cleanup_commit_push`, `_add_pr_assignee_best_effort`, `_resolve_issue_from_pr` or `validate_branch_issue_linkage` would then resolve but replace nothing, and the real function would run. In step 4, patches of the five moved names must stay at `create_pr.core.<name>`; step 5 moves them to `steps`. Only direct imports and calls of the moved functions, plus patches of the names used inside them, go to `pr_ops`.
pr_info/steps/step_4.md:6 — low — "no new tests" leaves the existing tests of the five moved functions (in `test_repository.py` / `test_workflow_helpers.py`) outside the module they now test. The refactoring principles ("Map each test to the module it calls … Misplaced tests move to their module's test file") call for moving them to `tests/workflows/create_pr/test_pr_ops.py` in the same step.

**Decisions**:

tasks

- In pr_info/steps/step_4.md around line 52, replace the rule 'tests that import/patch the moved functions directly → pr_ops'. The new rule: in step 4, patches of the five moved names (`create_pull_request`, `_cleanup_commit_push`, `_add_pr_assignee_best_effort`, `_resolve_issue_from_pr`, `validate_branch_issue_linkage`) stay at `create_pr.core.<name>`, because core.py imports them from `.pr_ops` and calls them through its own namespace. Step 5 moves these patches to `steps`. Only direct imports or calls of the moved functions, and patches of names used inside those functions, retarget to `create_pr.pr_ops`.
- In pr_info/steps/step_4.md around line 6, replace 'no new tests' with an instruction to move the existing tests of the five moved functions from `test_repository.py` / `test_workflow_helpers.py` into `tests/workflows/create_pr/test_pr_ops.py` in the same step, as the refactoring principles require (map each test to the module it calls).

**Changes**:

applied
applied
applied
