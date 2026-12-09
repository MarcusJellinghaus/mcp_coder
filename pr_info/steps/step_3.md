# Step 3 — Move the status file and ❌ note to `status_file.py`, update doc line refs, final checks

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) of issue #1684. Steps 1 (`workspace_git.py`) and 2 (`startup_script.py`) are already committed. It is a pure move: follow `.claude/knowledge_base/refactoring_principles.md`, and change nothing inside moved functions or test methods. Use the MCP tools only. Finish with one commit containing source, tests, docs and passing checks, including the final full checks.

## WHERE

- New: `src/mcp_coder/workflows/vscodeclaude/status_file.py`
- Renamed (`move_file`): `tests/workflows/vscodeclaude/test_status_note.py` → `test_status_file.py`
- Modified:
  - Source: `workspace.py`, `__init__.py`, `session_launch.py`, `templates.py` (comments)
  - Tests (`tests/workflows/vscodeclaude/`): `conftest.py`, `test_workspace.py`, `test_workspace_untrusted.py`, `test_rate_limit_reraise.py`, `test_session_restart_closed_sessions.py`, `test_session_launch.py` (import via the tool)
  - `vulture_whitelist.py`
  - Docs: `docs/coordinator-vscodeclaude.md`, `docs/hub/data-inventory/session.md`, `docs/hub/data-inventory/status-label.md`

## WHAT (moved unchanged)

```python
def get_status_file_path(session_folder: Path) -> Path
def _find_marked_comment(comments: list[CommentData], trusted: frozenset[str], *,
                         marker: str = "❌", window: int = 3) -> str | None
def _fetch_marked_comment(project_dir: Path, issue_number: int) -> str | None
def create_status_file(folder_path: Path, issue_number: int, issue_title: str, status: str,
                       repo_full_name: str, branch_name: str, issue_url: str,
                       is_intervention: bool, untrusted_body: bool = False) -> None
```

## HOW

1. Record the test count (`--collect-only`, see summary).
2. Run `move_symbol(source_file="src/mcp_coder/workflows/vscodeclaude/workspace.py", symbol_names=["get_status_file_path", "_find_marked_comment", "_fetch_marked_comment", "create_status_file"], dest_file="src/mcp_coder/workflows/vscodeclaude/status_file.py")` with `dry_run=true` first, then for real. Revert any qualified call sites to plain imports.
3. Fix up `status_file.py`:
   - Module docstring: `"""Status banner file for vscodeclaude sessions, with the ❌ note from GitHub."""`.
   - Its own `logger`.
   - Imports: `logging`, `datetime`, `Path`; `CommentData`, `IssueManager`, `get_trusted_commenters`, `is_trusted_author` from `mcp_coder.mcp_workspace_github`; `from ...workflow_utils.issue_helpers import is_marked`; `from .config import get_vscodeclaude_config`; from `.templates`: `INTERVENTION_LINE`, `STATUS_FILE_NAME`, `STATUS_FILE_TEMPLATE`, `STATUS_NOTE_TEMPLATE`, `UNTRUSTED_STATUS_FILE_TEMPLATE`.
4. Consumers: `__init__.py` imports `create_status_file` from `.status_file`; `session_launch.py` imports `create_status_file` and `get_status_file_path` from `.status_file`.
5. `workspace.py`:
   - Run `run_ruff_check` and delete the imports F401 reports (expected: `datetime`, the whole `mcp_workspace_github` block, `is_marked`, `INTERVENTION_LINE`, `STATUS_FILE_TEMPLATE`, `STATUS_NOTE_TEMPLATE`, `UNTRUSTED_STATUS_FILE_TEMPLATE`). `STATUS_FILE_NAME` stays: `update_gitignore` uses it.
   - Module docstring: remove the words for the moved concerns, names only.
6. `conftest.py` → `mock_vscodeclaude_config`: add `monkeypatch.setattr("mcp_coder.workflows.vscodeclaude.status_file.get_vscodeclaude_config", _mock_get_vscodeclaude_config)`.
7. Tests:
   - `move_file` `test_status_note.py` → `test_status_file.py`. Its import of `_find_marked_comment` and `create_status_file` comes from `...status_file`.
   - In `test_status_file.py`, replace `…workspace.IssueManager` (5×) and `…workspace.get_trusted_commenters` (2×, one in the autouse `_empty_allowlist`) with `…status_file.*`.
   - Cut `test_create_status_file` and `test_create_status_file_intervention` from `TestWorkspaceSetup` in `test_workspace.py`. Paste them unchanged at the end of `test_status_file.py` in:
     ```python
     class TestCreateStatusFile:
         """Test status banner file creation."""
     ```
     `_empty_allowlist` now also applies to them. It stubs `get_trusted_commenters` only, and their assertions don't depend on it.
   - Run `run_ruff_check` and remove unused imports in `test_workspace.py` (`create_status_file`).
8. Patch targets:
   - `test_rate_limit_reraise.py`:
     - Rename `WORKSPACE = "mcp_coder.workflows.vscodeclaude.workspace"` to `STATUS_FILE = "mcp_coder.workflows.vscodeclaude.status_file"`.
     - The single use becomes `f"{STATUS_FILE}.IssueManager"`.
     - Import `_fetch_marked_comment` from `...status_file`.
   - `test_workspace_untrusted.py`:
     - Change only `monkeypatch.setattr(f"{WORKSPACE}._fetch_marked_comment", …)` to the literal `"mcp_coder.workflows.vscodeclaude.status_file._fetch_marked_comment"`.
     - Keep `WORKSPACE` for the `_windows` fixture.
   - `test_session_restart_closed_sessions.py`:
     - `…workspace.create_status_file` (2×) → `…status_file.create_status_file`.
     - In the comments "Patch create_status_file in both orchestrator and workspace modules" and "Also patch in workspace module since that's where it's imported from", the module name becomes `status_file` (names only).
9. Names only:
   - `templates.py`: `workspace._find_marked_comment` → `status_file._find_marked_comment`; `` `workspace.get_status_file_path` `` → `` `status_file.get_status_file_path` ``.
   - `vulture_whitelist.py`: the comment `tests/workflows/vscodeclaude/test_status_note.py` → `test_status_file.py`.
   - `docs/coordinator-vscodeclaude.md`: `` `workflows/vscodeclaude/workspace.py` `` (❌ notes) → `` `workflows/vscodeclaude/status_file.py` ``.
10. Doc line refs. Find each line with `search_files` on the final files:
    - `docs/hub/data-inventory/session.md`:
      - `get_working_folder_path` (`workspace.py:188`) → `workspace_git.py:<line of def>`
      - `get_workspace_file_path` (`workspace.py:168`) → `workspace.py:<line of def>`
      - `create_status_file` (`workspace.py:676`) → `status_file.py:<line of def>`
    - `docs/hub/data-inventory/status-label.md`: replace `` `mc:workflows/vscodeclaude/workspace.py:471,550,704` `` with the lines of the `get_vscodeclaude_config(status)` call in each of the three files: `` `mc:workflows/vscodeclaude/workspace.py:<L>`; `startup_script.py:<L>`; `status_file.py:<L>` ``. Keep the existing `` `helpers.py:89` `` after them.
11. Silent-trap grep (summary). No test string `vscodeclaude.workspace.<name>` may remain for a moved name (`create_status_file`, `_fetch_marked_comment`, `IssueManager`, `get_trusted_commenters`, …), and no `_MODULE`/`WORKSPACE`/`STATUS_FILE` constant may point at `workspace` for one. Only `platform.system`, `shutil.which`, `execute_subprocess` and `TASKS_JSON_TEMPLATE` on `workspace` may remain, plus the conftest `mock_vscodeclaude_config` target `mcp_coder.workflows.vscodeclaude.workspace.get_vscodeclaude_config`. Keep that conftest line: `create_workspace_file` still calls `get_vscodeclaude_config`, and without the patch its tests silently read the real `labels.json`.
12. Checks:
    - `run_format_code`, `run_mypy_check`, `run_ruff_check`.
    - Unit-filtered `run_pytest_check` on:
      - `test_status_file.py`
      - `test_workspace.py`
      - `test_workspace_untrusted.py`
      - `test_rate_limit_reraise.py`
      - `test_session_restart_closed_sessions.py`
      - `test_session_launch.py`
    - Run the test count again: it must equal step 3.1.
13. Final checks:
    - The full unit suite (`run_pytest_check` with the unit-filter markers, no paths).
    - `run_pylint_check`, `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`.
    - `check_file_size(max_lines=650)`: none of these may be listed:
      - Source: `workspace.py`, `workspace_git.py`, `startup_script.py`, `status_file.py`
      - Tests: `test_workspace.py`, `test_workspace_git.py`, `test_startup_script.py`, `test_startup_script_posix.py`, `test_startup_script_github.py`, `test_status_file.py`
    - Confirm `test_executable_bit_set` still carries its `skipif`.
    - Compact diff: `git(command="diff", args=["main...HEAD"])` plus the working tree. Only moves, imports and the allowed edits may show.
14. Commit with `git_commit(paths=[…], message="refactor(vscodeclaude): move status file generation to status_file")`. Include the old and new path of the renamed test file.

## ALGORITHM

None: relocation only.

## DATA

No signatures or return values change.

## Failure

- One of the files above is still over 650 lines after the move: write one line to `pr_info/.blocked.txt` and stop.
- The test count differs and the missing test can't be found: write one line to `pr_info/.blocked.txt` and stop.
- The compact diff shows a change that isn't a move, an import or an allowed edit, and the change can't be undone: write one line to `pr_info/.blocked.txt` and stop.
