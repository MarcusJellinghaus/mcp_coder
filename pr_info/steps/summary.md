# Summary — #1613: Use mcp-workspace's manager-building base-branch detection; delete the local wrapper

## Goal

Pure refactor. mcp-workspace now ships the manager-building base-branch detection
(`mcp_workspace.github_operations.detect_base_branch` / `detect_base_branch_with_source`,
MarcusJellinghaus/mcp-workspace PR #461) with the same signatures and behaviour as
mcp_coder's local wrapper in `src/mcp_coder/workflow_utils/base_branch.py`. The local
wrapper is deleted; callers import detection through the GitHub shim.

Follow `.claude/knowledge_base/refactoring_principles.md` (move, don't change; clean
deletion; no backward-compat re-exports).

## Architectural / design changes

| Before | After |
|--------|-------|
| `workflow_utils/base_branch.py` builds `PullRequestManager` / `IssueManager` (`_build_managers`) and calls the low-level upstream detection from the **git** shim | Upstream `mcp_workspace.github_operations` builds the managers itself; mcp_coder only re-exports it from the **GitHub** shim `mcp_coder.mcp_workspace_github` |
| `workflow_utils/base_branch.py` = detection wrapper + `check_base_branch_on_origin` | `workflow_utils/base_branch.py` = only `check_base_branch_on_origin` |
| Git shim `mcp_workspace_git` exports the low-level `detect_base_branch_with_source` | Removed from the git shim (wrong-shim trap: same leading parameters, but it silently skips the issue and PR steps). `BaseBranchSource` stays in the git shim |
| `workflow_utils` package re-exports `detect_base_branch` | Removed (nothing imports it through the package) |

Design rules kept:

- **Callers keep module-level imports** (`from mcp_coder.mcp_workspace_github import detect_base_branch`).
  About 60 tests patch the name in the caller's module (e.g.
  `mcp_coder.workflows.create_pr.core.detect_base_branch`,
  `monkeypatch.setattr(rebase_module, "detect_base_branch_with_source", ...)`); those stay valid unchanged.
- **No behaviour change**; only upstream's debug log text / logger name differ.
- **No import-contract changes**: `mcp_workspace_github` is already an allowed `mcp_workspace`
  importer and a declared dependency of `cli`, `workflows`, `workflow_steps`, `workflow_utils`
  (`.importlinter`, `tach.toml` untouched).
- **Guard tests** pin the shim surfaces: both names exported by the GitHub shim; the low-level
  name absent from the git shim (`hasattr` and `__all__`).

## Files modified

No files are created or deleted.

### Source (`src/mcp_coder/`)

- `mcp_workspace_github.py` — add `detect_base_branch`, `detect_base_branch_with_source` (import + `__all__`)
- `mcp_workspace_git.py` — remove `detect_base_branch_with_source` (import + `__all__`)
- `workflow_utils/base_branch.py` — keep only `check_base_branch_on_origin`
- `workflow_utils/__init__.py` — drop `detect_base_branch` import and `__all__` entry
- `cli/commands/gh_tool.py` — import detection from the GitHub shim
- `cli/commands/git_tool.py` — import detection from the GitHub shim
- `workflows/create_pr/pre_creation.py` — import detection from the GitHub shim
- `workflows/review/steps.py` — import detection from the GitHub shim
- `workflow_steps/pr_description.py` — import detection from the GitHub shim
- `workflows/rebase.py` — split import (detection from GitHub shim, `check_base_branch_on_origin` from `workflow_utils.base_branch`)
- `workflow_steps/rebase.py` — split import
- `workflows/create_pr/core.py` — split import

Unchanged: `workflows/create_plan/prerequisites.py` (uses only `check_base_branch_on_origin`).

### Tests (`tests/`)

- `test_mcp_workspace_github_exports.py` — guard: both names exported
- `test_mcp_workspace_github_smoke.py` — `len(__all__) == 45` → `47`
- `test_mcp_workspace_git_smoke.py` — guard: `detect_base_branch_with_source` absent
- `workflow_utils/test_base_branch.py` — keep `TestCheckBaseBranchOnOrigin`; delete wrapper tests and their scaffolding; docstring
- `workflows/test_create_pr_integration.py` — import `detect_base_branch` from the GitHub shim
- `cli/commands/test_gh_tool.py` — module docstring (name only)

## Steps

One step (single commit): the shim export, caller switch and wrapper deletion depend on
each other and form one small diff.

- [step_1.md](./step_1.md) — Switch to upstream detection, delete the wrapper, add guard tests

## After merge

Refresh any local `.venv` that predates mcp-workspace PR #461
(`mcp-coder setup --project-dir . --refresh`, or `tools\reinstall_local.bat`).
