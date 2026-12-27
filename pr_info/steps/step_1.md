# Step 1 — Workflow pushes pass `attempts=WORKFLOW_PUSH_ATTEMPTS`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Update the tests first, then change the code, and make the step's checks pass.
> Produce exactly one commit for this step.

## Precondition

The installed mcp-workspace `git_push` must accept the keyword `attempts`
(signature `git_push(project_dir, force_with_lease=False, *, attempts=2)`;
check with `get_library_source("mcp_workspace.git_operations.remotes.git_push")`).
If it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflow_steps/constants.py`
- `src/mcp_coder/workflow_steps/commit.py`: `push_changes`
- `src/mcp_coder/workflow_steps/rebase/engine.py`: `_finish`
- `src/mcp_coder/workflows/create_pr/pr_ops.py`: `cleanup_commit_push`
- `src/mcp_coder/workflows/create_plan/steps.py`: `commit_and_push`

## WHAT

New constant in `workflow_steps/constants.py`:

```python
# Push attempts for workflow pushes. mcp-workspace retries a transient GitHub
# refusal (`[remote rejected] ... (failed)`, HTTP 5xx) and waits 5, 15 and 30 s
# between the attempts. A Jenkins workspace is wiped, so an unpushed commit is lost.
WORKFLOW_PUSH_ATTEMPTS = 4
```

Call-site changes (signatures of the callers are unchanged):

```python
# workflow_steps/commit.py::push_changes
git_push(project_dir, force_with_lease=force_with_lease, attempts=WORKFLOW_PUSH_ATTEMPTS)
# workflow_steps/rebase/engine.py::_finish
git_push(project_dir, force_with_lease=True, attempts=WORKFLOW_PUSH_ATTEMPTS)
# workflows/create_pr/pr_ops.py::cleanup_commit_push
git_push(project_dir, attempts=WORKFLOW_PUSH_ATTEMPTS)
# workflows/create_plan/steps.py::commit_and_push
git_push(run.project_dir, attempts=WORKFLOW_PUSH_ATTEMPTS)
```

## HOW

Imports of the constant:
- `commit.py`: extend the existing `from .constants import COMMIT_MESSAGE_FILE`.
- `rebase/engine.py`: `from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS`.
- `pr_ops.py`, `create_plan/steps.py`: `from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS`.
  Both workflow packages already import from `mcp_coder.workflow_steps`, so the
  layering does not change.

Leave these unchanged:
- `src/mcp_coder/cli/commands/commit.py`: keeps mcp-workspace's default, with no
  `attempts` argument.
- The `mcp_coder.mcp_workspace_git` shim.

## ALGORITHM

None: the only change is the extra keyword argument.

## DATA

No return values change. `git_push` still returns its result dict.

## TESTS

Update the exact-call assertions to include `attempts=WORKFLOW_PUSH_ATTEMPTS`
(import the constant from `mcp_coder.workflow_steps.constants`; don't write a literal `4`):
- `tests/workflow_steps/test_commit.py`: `test_push_changes_success`,
  `test_push_changes_with_force_with_lease`, `test_push_changes_force_with_lease_failure`
- `tests/workflows/create_pr/test_pr_ops.py::test_success_returns_none`
- `tests/workflows/create_pr/test_workflow.py::test_workflow_continues_when_rebase_push_fails`
  (`mock_push.assert_called_once_with(Path("/test"), attempts=WORKFLOW_PUSH_ATTEMPTS)`)
- `tests/workflows/create_plan/test_steps.py::test_commit_and_push_prefixes_the_message`
  (`mocks["git_push"].assert_called_once_with(tmp_path, attempts=WORKFLOW_PUSH_ATTEMPTS)`)

Add to the existing test in `tests/workflow_steps/rebase/test_engine.py` that already checks
`kwargs.get("force_with_lease") is True` for the rebase push:
`assert kwargs.get("attempts") == WORKFLOW_PUSH_ATTEMPTS`.

Leave `tests/cli/commands/test_commit_push.py` unchanged: it already asserts that the commit
CLI calls `git_push(Path(...))` without `attempts`.

Slow / integration tests: none. Don't run the `git_integration` tests, because
the change only adds a keyword that the unit tests assert.
