# Step 4 — create_pr: move the technical helpers to `pr_ops.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Pure move: no behaviour change; adjust the existing tests' patch targets and imports, and
> move the existing tests of the five moved functions from `test_repository.py` /
> `test_workflow_helpers.py` into `tests/workflows/create_pr/test_pr_ops.py` (tests map to
> the module they call). One commit.

## WHERE

- New: `src/mcp_coder/workflows/create_pr/pr_ops.py`, `tests/workflows/create_pr/test_pr_ops.py`
  (the moved functions' existing tests)
- Modified: `src/mcp_coder/workflows/create_pr/core.py`, `helpers.py`, `summary.py`
- Tests: `tests/workflows/create_pr/` (`conftest.py`, `test_workflow.py`,
  `test_workflow_labels.py`, `test_failure_handling.py`, `test_repository.py`,
  `test_output_lines.py`, `test_workflow_helpers.py`, `test_phase_lines.py`, `test_resume.py`,
  `test_parsing.py`) and `tests/workflows/test_create_pr_integration.py`

## WHAT

Move unchanged (names, decorators, bodies) from `core.py` to `pr_ops.py`:

```python
@log_phase("pr_create")             def create_pull_request(project_dir, title, body) -> tuple[PullRequestData | None, str | None]
@log_phase("branch_linkage")        def validate_branch_issue_linkage(project_dir) -> int | None
@log_phase("pr_assignee")           def _add_pr_assignee_best_effort(project_dir, pr_number) -> None
@log_phase("cleanup")               def _cleanup_commit_push(project_dir) -> tuple[str, str] | None
@log_phase("closing_refs_fallback") def _resolve_issue_from_pr(project_dir, pr_number) -> int | None
```

## HOW

- Use the `move_symbol` refactoring tool for the five functions; it updates imports. String
  patch targets (`"mcp_coder.workflows.create_pr.core.X"`) are not rewritten by it — fix them
  by hand.
- `core.py` imports the five names from `.pr_ops` (it still calls them until step 5).
- Remove `core.py`'s re-exports `parse_pr_summary as parse_pr_summary` and
  `ensure_closing_reference as ensure_closing_reference`; `core.py` imports
  `ensure_closing_reference` from `mcp_coder.workflow_steps.pr_description`.
- `helpers.py`: drop the two re-exports (keep `PR_CREATION_LABEL` and, until step 5,
  `handle_create_pr_failure`).
- `summary.py`: import `parse_pr_summary` from `mcp_coder.workflow_steps.pr_description`.
- `pr_ops.py` must not import `create_pr.core` (no cycles; `workflows/__init__.py` imports
  `create_pr` eagerly).

## ALGORITHM

```
move the five functions → pr_ops.py
core.py: from .pr_ops import <five names>
for each test patch of a name used *inside* a moved function (e.g. PullRequestManager,
    get_current_branch_name, git_push, cleanup_repository, is_working_directory_clean,
    commit_all_changes, detect_base_branch, check_base_branch_on_origin, IssueBranchManager,
    is_branch_linked_to_issue, get_repo_flag, get_authenticated_username):
    patch at "mcp_coder.workflows.create_pr.pr_ops.<name>"
patches of the five moved names (create_pull_request, _cleanup_commit_push,
    _add_pr_assignee_best_effort, _resolve_issue_from_pr, validate_branch_issue_linkage)
    stay at "mcp_coder.workflows.create_pr.core.<name>": core.py imports them from .pr_ops
    and calls them through its own namespace (step 5 moves these patches to steps)
tests that import or call the moved functions directly → import from create_pr.pr_ops
```

## DATA

No data change.

## Tests

- Existing tests only; all must pass unchanged in behaviour.
- `tests/workflows/test_create_pr_integration.py` mixes marked and unmarked tests: also run
  it with the `git_integration` marker.
