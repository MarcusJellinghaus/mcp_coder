# Step 1 — Move the working folder and git setup to `workspace_git.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) of issue #1684. It is a pure move: follow `.claude/knowledge_base/refactoring_principles.md`, and change nothing inside moved functions or test methods. Use the MCP tools only. Finish with one commit containing source, tests and passing checks.

## WHERE

- New: `src/mcp_coder/workflows/vscodeclaude/workspace_git.py`
- Modified:
  - `src/mcp_coder/workflows/vscodeclaude/workspace.py`, `__init__.py`, `session_launch.py`, `repo_session.py`
  - `tests/workflows/vscodeclaude/test_workspace.py`, `test_workspace_git.py`

## WHAT (moved unchanged)

```python
def _remove_readonly(func: Callable[[str], None], path: str,
                     excinfo: tuple[type[BaseException], BaseException, Any]) -> None
def get_working_folder_path(workspace_base: str, repo_name: str, issue_number: int) -> Path
def create_working_folder(folder_path: Path) -> bool
def setup_git_repo(folder_path: Path, repo_url: str, branch_name: str | None) -> None
```

## HOW

1. Record the test count:
   `run_pytest_check(extra_args=["--collect-only", "-q", "-o", "addopts=", "tests/workflows/vscodeclaude"])`.
2. `move_symbol(source_file="src/mcp_coder/workflows/vscodeclaude/workspace.py", symbol_names=["_remove_readonly", "get_working_folder_path", "create_working_folder", "setup_git_repo"], dest_file="src/mcp_coder/workflows/vscodeclaude/workspace_git.py", dry_run=true)`, then run it for real.
3. Fix up `workspace_git.py`:
   - Module docstring: `"""Working folder and git clone/checkout/pull for vscodeclaude sessions."""`.
   - Its own `logger = logging.getLogger(__name__)`; no `logger` import from `.workspace`.
   - Relative imports for package-internal names (`..`/`.`), as `workspace.py` does.
   - Imports it needs: `logging`, `os`, `shutil`, `stat`, `Callable`, `Path`, `Any`; the five git shims from `mcp_coder.mcp_workspace_git`; `CalledProcessError` from `...utils.subprocess_runner`; `sanitize_folder_name` from `.config`; `load_to_be_deleted` from `.helpers`.
4. Check what the tool did to the consumers:
   - `__init__.py`: the `# Workspace setup` block imports `create_working_folder`, `get_working_folder_path` and `setup_git_repo` from `.workspace_git`; `__all__` is unchanged.
   - `session_launch.py`, `repo_session.py`: `_remove_readonly` and the moved names come from `.workspace_git`.
   - Turn any qualified call sites (`workspace_git.x(`) back into plain names with a `from … import` line.
5. `workspace.py`:
   - Run `run_ruff_check`, then delete every import F401 reports (expected: `os`, `stat`, `Callable`, `Any`, the `mcp_workspace_git` block, `CalledProcessError`, `sanitize_folder_name`, `load_to_be_deleted`).
   - Module docstring: remove the words for the moved concerns ("git operations, folder creation"), names only.
6. Tests:
   - `test_workspace_git.py`:
     - Import `setup_git_repo` from `...workspace_git`.
     - Set `_MODULE = "mcp_coder.workflows.vscodeclaude.workspace_git"`.
     - In the two comments "shim functions patched into workspace.py" / "in workspace.py", replace the module name with `workspace_git.py`.
   - Move class `TestGetWorkingFolderPathSuffixAware` (whole statement) from `test_workspace.py` to the end of `test_workspace_git.py`.
   - Cut these methods from `TestWorkspaceSetup` in `test_workspace.py`:
     - `test_get_working_folder_path`
     - `test_get_working_folder_path_sanitizes_repo_name`
     - `test_create_working_folder_new`
     - `test_create_working_folder_exists`
     - `test_create_working_folder_nested`

     Paste them unchanged into a new class in `test_workspace_git.py`:
     ```python
     class TestWorkingFolder:
         """Test working folder path and creation."""
     ```
   - `test_workspace_git.py` imports `create_working_folder` and `get_working_folder_path` from `...workspace_git`; remove them from the import block in `test_workspace.py`. Run `run_ruff_check` for leftovers.
7. Silent-trap grep (see summary). No test may reference `vscodeclaude.workspace.<name>` for one of the four moved names, or for a git shim, `sanitize_folder_name` or `load_to_be_deleted`.
8. Checks:
   - `run_format_code`, `run_mypy_check`, `run_ruff_check`.
   - `run_pytest_check` with the unit-filter markers (summary) on `tests/workflows/vscodeclaude/test_workspace.py`, `test_workspace_git.py`, `test_session_launch.py` and `test_repo_session.py`.
   - Run the test count again: it must equal step 1.1.
9. Commit with `git_commit(paths=[…])`, message `refactor(vscodeclaude): move working folder and git setup to workspace_git`.

## ALGORITHM

None: relocation only.

## DATA

No signatures or return values change.

## Failure

- The dry run adds an import of a new module into `workspace.py`, or the move causes an import cycle: write one line to `pr_info/.blocked.txt` and stop.
- The test count differs and the missing test can't be found: write one line to `pr_info/.blocked.txt` and stop.
