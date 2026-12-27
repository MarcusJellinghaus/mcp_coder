# Summary — #1548: workflow push retries; a failed finalisation fails implement

## Goal

1. Workflow pushes ask mcp-workspace's `git_push` for more retries on transient
   GitHub refusals (`[remote rejected] … (failed)`, HTTP 5xx), so a Jenkins build
   does not lose finished LLM work to one bad push.
2. A failed implement finalisation ends the run as a failure (label, comment,
   exit code 1) instead of logging "continuing anyway" and ending as success.

## Architectural / design changes

- **New tuning constant** `WORKFLOW_PUSH_ATTEMPTS = 4` in the workflow-agnostic
  middle tier (`workflow_steps/constants.py`), next to the other CI/commit tuning
  constants. mcp-workspace waits 5, 15 and 30 s between the attempts.
- **Workflow push call sites pass `attempts=WORKFLOW_PUSH_ATTEMPTS`** to
  `git_push`. There are four:
  - `workflow_steps/commit.py::push_changes`: shared by implement, review,
    CI fix, finalisation, the rescue commit and the rebase step, so the
    interactive `mcp-coder rebase` and `check branch-status --fix` get it too
  - `workflow_steps/rebase/engine.py::_finish`: the force-push with lease
  - `workflows/create_pr/pr_ops.py::cleanup_commit_push`
  - `workflows/create_plan/steps.py::commit_and_push`
- **Unchanged on purpose:**
  - `cli/commands/commit.py` (`mcp-coder commit`) keeps mcp-workspace's default.
  - The `mcp_coder.mcp_workspace_git` shim re-exports `git_push` by name, so the
    keyword passes through.
- **Finalisation failure is terminal.** `workflows/implement/steps.py::finalise`
  raises `WorkflowAbort("general", "Finalisation", <message>)` when
  `run_finalisation` returns `False`. The workflow runtime then:
  - sets `implementing_failed`
  - posts the failure comment
  - returns exit code 1
  - skips the CI check and the success label

  `LLMAuthError` still maps to `auth`. The abort is raised directly, without the
  rescue commit (`abort_after_checks`): after a failed push the tree is clean,
  so the rescue would report a misleading "nothing uncommitted".
- `run_finalisation` keeps its `bool` contract; its benign paths (nothing open,
  nothing to commit) still return `True`. A single message names the possible
  causes and refers to the log, where `run_finalisation` logs the actual cause.
- The phase line `phase=finalisation` still ends `status=ok` on failure, because
  the abort is raised outside the phase. Tests must not expect `status=error`.

## Files modified

Source:
- `src/mcp_coder/workflow_steps/constants.py`: add `WORKFLOW_PUSH_ATTEMPTS`
- `src/mcp_coder/workflow_steps/commit.py`: `push_changes` passes `attempts`
- `src/mcp_coder/workflow_steps/rebase/engine.py`: `_finish` passes `attempts`
- `src/mcp_coder/workflows/create_pr/pr_ops.py`: `cleanup_commit_push` passes `attempts`
- `src/mcp_coder/workflows/create_plan/steps.py`: `commit_and_push` passes `attempts`
- `src/mcp_coder/workflows/implement/steps.py`: `finalise` raises on failure; docstring

Tests:
- `tests/workflow_steps/test_commit.py`
- `tests/workflow_steps/rebase/test_engine.py`
- `tests/workflows/create_pr/test_pr_ops.py`
- `tests/workflows/create_pr/test_workflow.py`
- `tests/workflows/create_plan/test_steps.py`
- `tests/workflows/implement/test_steps_checks.py`
- `tests/workflows/implement/test_core.py`
- `tests/workflows/implement/test_core_final_check.py`

No files are created; no docs change (none describe the old "continuing anyway").

## Steps

1. `step_1.md`: `WORKFLOW_PUSH_ATTEMPTS` and the four push call sites.
2. `step_2.md`: a failed finalisation aborts the implement run.
