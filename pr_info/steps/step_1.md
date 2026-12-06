# Step 1 — Switch to upstream base-branch detection, delete the local wrapper

See [summary.md](./summary.md) for context and design. Rules:
`.claude/knowledge_base/refactoring_principles.md` (pure refactor — imports, deletions and the
test edits listed here only; no logic changes).

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, and
> `.claude/knowledge_base/refactoring_principles.md`. Implement Step 1 exactly as described:
> first check the precondition, then write the guard tests (they must fail), then switch the
> shims and callers, delete the wrapper and its tests, and run all checks. Make no other
> changes. Produce exactly one commit.

## Precondition

`mcp_workspace.github_operations` in the project `.venv` must export `detect_base_branch` and
`detect_base_branch_with_source` (check with `get_library_source("mcp_workspace.github_operations.base_branch")`
or `search_library_files(scope="mcp_workspace.github_operations", pattern="detect_base_branch")`).
If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## 1. Tests first (TDD)

**WHERE / WHAT**

- `tests/test_mcp_workspace_github_exports.py` — add, following the file's existing pattern:

  ```python
  @pytest.mark.parametrize(
      "name", ["detect_base_branch", "detect_base_branch_with_source"]
  )
  def test_base_branch_detection_names_exported(name: str) -> None:
      assert hasattr(shim, name)
      assert name in shim.__all__
  ```

- `tests/test_mcp_workspace_git_smoke.py` — add:

  ```python
  def test_low_level_detection_not_exported() -> None:
      """The low-level variant skips the issue and PR steps; use the GitHub shim's."""
      import mcp_coder.mcp_workspace_git as shim

      assert not hasattr(shim, "detect_base_branch_with_source")
      assert "detect_base_branch_with_source" not in shim.__all__
  ```

- `tests/test_mcp_workspace_github_smoke.py::test_all_exports_defined` — `assert len(__all__) == 45` → `== 47`.

Run these three files; the new/changed tests must fail before step 2 below.

## 2. Shims

- `src/mcp_coder/mcp_workspace_github.py`
  - Add `detect_base_branch` and `detect_base_branch_with_source` to the existing
    `from mcp_workspace.github_operations import (...)` block.
  - Add both to `__all__` under a new `# Base branch detection` comment.
- `src/mcp_coder/mcp_workspace_git.py`
  - Base-branch import block becomes `from mcp_workspace.git_operations.base_branch import BaseBranchSource`.
  - Remove `"detect_base_branch_with_source"` from `__all__`; keep `"BaseBranchSource"`.

## 3. Delete the wrapper

- `src/mcp_coder/workflow_utils/base_branch.py` — keep only:

  ```python
  from pathlib import Path

  from mcp_coder.mcp_workspace_git import probe_origin_branch


  def check_base_branch_on_origin(project_dir: Path, base_branch: str) -> str | None: ...  # unchanged body
  ```

  Delete `detect_base_branch`, `detect_base_branch_with_source`, `_build_managers`, `logger`,
  `import logging`, and the imports of `BaseBranchSource`, `extract_issue_number_from_branch`,
  `get_current_branch_name`, `_upstream_detect_with_source`, `IssueData`, `IssueManager`,
  `PullRequestManager`. Replace the module docstring with:

  ```
  """Base branch origin check.

  Base branch detection lives upstream (``mcp_workspace.github_operations``,
  re-exported by ``mcp_coder.mcp_workspace_github``); this module only checks
  that a base branch exists on origin.
  """
  ```

- `src/mcp_coder/workflow_utils/__init__.py` — delete `from .base_branch import detect_base_branch`,
  the `"detect_base_branch",` entry in `__all__` and the `# Base branch detection` comment above it.

## 4. Callers (HOW: module-level imports only)

Keep the name bound at module level in each caller — existing tests patch it there.
Import order is fixed by `run_format_code` afterwards.

| File | Change |
|------|--------|
| `src/mcp_coder/cli/commands/gh_tool.py` | drop `from ...workflow_utils.base_branch import detect_base_branch`; add `detect_base_branch` to `from ...mcp_workspace_github import IssueBranchManager, IssueManager` |
| `src/mcp_coder/cli/commands/git_tool.py` | replace `from ...workflow_utils.base_branch import detect_base_branch` with `from ...mcp_workspace_github import detect_base_branch` |
| `src/mcp_coder/workflows/create_pr/pre_creation.py` | drop the `workflow_utils.base_branch` import; add `detect_base_branch` to the existing `mcp_coder.mcp_workspace_github` import |
| `src/mcp_coder/workflows/review/steps.py` | replace `from mcp_coder.workflow_utils.base_branch import detect_base_branch` with `from mcp_coder.mcp_workspace_github import detect_base_branch` |
| `src/mcp_coder/workflow_steps/pr_description.py` | drop the `workflow_utils.base_branch` import; add `detect_base_branch` to the existing `mcp_coder.mcp_workspace_github` import |
| `src/mcp_coder/workflows/create_pr/core.py` | `workflow_utils.base_branch` import keeps only `check_base_branch_on_origin`; add `detect_base_branch` to the existing `mcp_coder.mcp_workspace_github` import |
| `src/mcp_coder/workflow_steps/rebase.py` | `workflow_utils.base_branch` import keeps only `check_base_branch_on_origin`; add `detect_base_branch` to the existing `mcp_coder.mcp_workspace_github` import |
| `src/mcp_coder/workflows/rebase.py` | `workflow_utils.base_branch` import keeps only `check_base_branch_on_origin`; add `from mcp_coder.mcp_workspace_github import detect_base_branch_with_source`; `BaseBranchSource` stays in the `mcp_workspace_git` import |

`src/mcp_coder/workflows/create_plan/prerequisites.py` stays unchanged.

## 5. Remaining test edits

- `tests/workflow_utils/test_base_branch.py`
  - Keep `TestCheckBaseBranchOnOrigin` unchanged.
  - Delete `BaseBranchMocks`, the `mocks` fixture, `TestDetectBaseBranchWithSource`
    (incl. `test_merge_base_source_value`) and `TestDetectBaseBranch` — 10 tests.
  - Delete now-unused names: imports of `Generator`, `NamedTuple`, `MagicMock`, `pytest`,
    `BaseBranchSource`, `detect_base_branch`, `detect_base_branch_with_source`,
    `make_issue_data`; constants `MODULE`, `PROJECT_DIR`.
  - Remaining imports: `Path`, `patch`, `check_base_branch_on_origin`.
  - Module docstring → `"""Tests for check_base_branch_on_origin."""`.
- `tests/workflows/test_create_pr_integration.py` — local import
  `from mcp_coder.workflow_utils.base_branch import detect_base_branch` →
  `from mcp_coder.mcp_workspace_github import detect_base_branch`.
- `tests/cli/commands/test_gh_tool.py` — module docstring line
  `Detection logic tests are in tests/workflow_utils/test_base_branch.py.` →
  `Detection logic tests are upstream in mcp-workspace (tests/github_operations/test_base_branch.py).`

No other test changes: all `patch("<caller module>.detect_base_branch...")` targets stay valid.

## ALGORITHM

None — imports and deletions only.

## DATA

Unchanged: `detect_base_branch(project_dir, current_branch=None, issue_data=None) -> str | None`,
`detect_base_branch_with_source(...) -> tuple[str, BaseBranchSource] | None`,
`check_base_branch_on_origin(project_dir, base_branch) -> str | None`.

## 6. Verify

1. `search_files(pattern="detect_base_branch", glob="src/**/*.py")` — every import comes from
   `mcp_workspace_github`; nothing from `mcp_workspace_git` or `workflow_utils`.
2. `run_format_code`.
3. `run_pylint_check`, `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check`,
   `run_tach_check`, `run_vulture_check` — all pass.
4. `run_pytest_check` with `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration"]` — all pass.
   Test count: −10 (wrapper tests) +3 (2 parametrized GitHub-shim cases + 1 git-shim guard).
5. `git diff` (compact): only imports, deletions and the test edits above.
6. Commit (one commit), e.g. `refactor(base-branch): use mcp-workspace manager-building detection`.
