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

## Round 2 — 2026-12-15

**Findings**:

pr_info/steps/step_6.md:13 — medium — Step 6 deletes `run_post_creation`, but its WHERE list leaves out three files that patch `mcp_coder.workflows.create_pr.core.run_post_creation`: `tests/workflows/create_pr/test_workflow.py:17` (`mock_post_creation` fixture), `tests/workflows/create_pr/test_failure_handling.py:113` and `tests/workflows/test_create_pr_integration.py:371`. Line 104 says `post_creation.run_post_creation`, which is the wrong target. The step also names no replacement seam: patch the phase B script in `core` and read `args[0].issue_number` where `test_resume.py:150` reads `kwargs["issue_number"]`. It also gives no instruction to re-run the integration file with the `git_integration` marker.
pr_info/steps/step_6.md:49 — low — The phase B script is named `post_creation` in `create_pr.core`, next to the step module `create_pr.post_creation`. The patch strings `...create_pr.core.post_creation` and `...create_pr.post_creation.<name>` are then near-identical, which invites patches that resolve but replace nothing. A distinct script name (e.g. `post_creation_checks`) avoids this.

**Decisions**:

tasks

- In pr_info/steps/step_6.md, add three files to the WHERE list: tests/workflows/create_pr/test_workflow.py (the `mock_post_creation` fixture, ~line 17), tests/workflows/create_pr/test_failure_handling.py (~line 113) and tests/workflows/test_create_pr_integration.py (~line 371). All three patch `mcp_coder.workflows.create_pr.core.run_post_creation`. At ~line 104, fix the wrong patch target `post_creation.run_post_creation`. Name the replacement seam: patch the phase B script in `create_pr.core`, and have assertions read `args[0].issue_number` where `test_resume.py:150` reads `kwargs["issue_number"]`. Add an instruction to re-run tests/workflows/test_create_pr_integration.py with the `git_integration` marker.
- In pr_info/steps/step_6.md (~line 49 and every reference), rename the phase B script in `create_pr.core` from `post_creation` to `post_creation_checks`. Its patch target must not look almost the same as the step module `create_pr.post_creation`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
