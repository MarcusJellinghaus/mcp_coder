# Step 2 — Move the session spec and launcher to `startup_script.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) of issue #1684. Step 1 (`workspace_git.py`) is already committed. It is a pure move: follow `.claude/knowledge_base/refactoring_principles.md`, and change nothing inside moved functions or test methods. Use the MCP tools only. Finish with one commit containing source, tests and passing checks.

## WHERE

- New:
  - `src/mcp_coder/workflows/vscodeclaude/startup_script.py`
  - `tests/workflows/vscodeclaude/test_startup_script_posix.py`
- Renamed (`move_file`):
  - `tests/workflows/vscodeclaude/test_workspace_startup_script.py` → `test_startup_script.py`
  - `tests/workflows/vscodeclaude/test_workspace_startup_script_github.py` → `test_startup_script_github.py`
- Modified:
  - Source: `workspace.py`, `__init__.py`, `session_launch.py`, `repo_session.py`, `types.py` (docstring name)
  - Tests (`tests/workflows/vscodeclaude/`): `conftest.py`, `test_workspace.py`, `test_startup_script_mcp_coder_path.py`, `test_workspace_untrusted.py`, `test_repo_session.py`, `test_session_restart_closed_sessions.py`
  - `vulture_whitelist.py`, `docs/environments/environments.md`

## WHAT (moved unchanged)

```python
def get_mcp_coder_install_path() -> Path | None
def create_startup_script(folder_path: Path, issue_number: int | None, issue_title: str,
                          status: str, repo_name: str, issue_url: str, is_intervention: bool,
                          timeout: int = DEFAULT_PROMPT_TIMEOUT,
                          mcp_coder_install_path: Path | None = None,
                          session_folder_path: Path | None = None,
                          skip_github_install: bool = False,
                          untrusted_body: bool = False) -> Path
```

## HOW

1. Record the test count (`--collect-only`, see summary).
2. Run `move_symbol(source_file="src/mcp_coder/workflows/vscodeclaude/workspace.py", symbol_names=["get_mcp_coder_install_path", "create_startup_script"], dest_file="src/mcp_coder/workflows/vscodeclaude/startup_script.py")` with `dry_run=true` first. If the dry run rewrites many test call sites to `startup_script.create_startup_script(`, run it anyway and revert them with `edit_file(replace_all=True)` plus a plain import line.
3. Fix up `startup_script.py`:
   - Module docstring: `"""Session spec and thin launcher script for vscodeclaude sessions."""`.
   - Its own `logger`.
   - Relative imports: `from .config import get_vscodeclaude_config`, `from .templates import LAUNCHER_POSIX, LAUNCHER_WINDOWS`, `from .types import DEFAULT_PROMPT_TIMEOUT, SessionSpec, write_session_spec`, `from .workspace import _MCP_CONFIG_FILES`; stdlib `logging`, `platform`, `sys`, `Path`.
   - In `get_mcp_coder_install_path`, the comment `# This file is at: …/vscodeclaude/workspace.py` → `…/vscodeclaude/startup_script.py` (name only).
   - The file stays in `vscodeclaude/`: the parent-count walk depends on it.
4. Consumers: `__init__.py` imports `create_startup_script` from `.startup_script`; `session_launch.py` and `repo_session.py` import it from `.startup_script`.
5. `workspace.py`: run `run_ruff_check` and delete the imports F401 reports (expected: `sys`, `LAUNCHER_POSIX`, `LAUNCHER_WINDOWS`, the `.types` import). `get_vscodeclaude_config` and `platform` stay because they're still used.
6. `conftest.py` → `mock_vscodeclaude_config`: add a second `monkeypatch.setattr("mcp_coder.workflows.vscodeclaude.startup_script.get_vscodeclaude_config", _mock_get_vscodeclaude_config)`.
7. Test files:
   - `move_file` `test_workspace_startup_script.py` → `test_startup_script.py`, and `test_workspace_startup_script_github.py` → `test_startup_script_github.py`.
   - Move `_seed_mcp_config`, `TestCreateStartupScriptPOSIX` and `TestMcpConfigFlagsFullMatrix` (whole statements, in this order) from `test_startup_script.py` into the new `test_startup_script_posix.py`:
     - Module docstring: `"""Test POSIX launcher and MCP config flags of create_startup_script."""`.
     - Imports it needs: `stat`, `sys`, `Path`, `pytest`, `build_claude_argv`, `read_session_spec`, `create_startup_script`.
     - Keep the `skipif` on `test_executable_bit_set`.
   - Cut `test_create_startup_script_windows` and `test_create_startup_script_intervention` from `TestWorkspaceSetup` in `test_workspace.py`. Paste them as-is at the end of `test_startup_script.py` (step 8's `platform.system` retarget then applies to them too) in:
     ```python
     class TestCreateStartupScriptBasics:
         """Basic Windows and intervention launcher generation."""
     ```
   - Run `run_ruff_check` and remove unused imports in `test_workspace.py` (`create_startup_script`, `read_session_spec`) and `test_startup_script.py`.
8. Patch targets (by hand; the tool doesn't rewrite strings):
   - In `test_startup_script.py`, `test_startup_script_posix.py`, `test_startup_script_github.py` and `test_startup_script_mcp_coder_path.py`: replace `mcp_coder.workflows.vscodeclaude.workspace.platform.system` with `…startup_script.platform.system` (`replace_all`). In `test_startup_script.py` this includes the two methods moved in from `test_workspace.py` (`test_create_startup_script_windows`, `test_create_startup_script_intervention`): the issue's retarget rule covers every startup-script test file.
   - In `test_startup_script.py`: `…workspace.get_vscodeclaude_config` (5×) → `…startup_script.get_vscodeclaude_config`; `…workspace.get_mcp_coder_install_path` → `…startup_script.get_mcp_coder_install_path`.
   - `test_repo_session.py`:
     - `from mcp_coder.workflows.vscodeclaude import repo_session, workspace` → `import repo_session, startup_script`.
     - `monkeypatch.setattr(workspace, "get_mcp_coder_install_path", …)` → `startup_script`.
     - Leave its `…workspace.platform.system` string alone.
   - `test_session_restart_closed_sessions.py`: `…workspace.create_startup_script` (2×) → `…startup_script.create_startup_script`.
   - Leave `…workspace.platform.system` alone in `test_workspace.py`, `test_validate_target_repo*.py` and the `_windows` fixture of `test_workspace_untrusted.py`. The import of `create_startup_script` in `test_workspace_untrusted.py` comes from `.startup_script` (the tool updates it).
9. Names only:
   - `types.py` `SessionSpec` docstring: `workspace.create_startup_script` → `startup_script.create_startup_script`.
   - `vulture_whitelist.py`: the comment `# workflows/vscodeclaude/workspace.py - create_startup_script parameter retained` → `startup_script.py`.
   - `docs/environments/environments.md`: "`get_mcp_coder_install_path()` in `workspace.py`" → `startup_script.py`.
10. Silent-trap grep (summary): no `vscodeclaude.workspace.create_startup_script`, `.get_mcp_coder_install_path`, `.get_vscodeclaude_config` in startup-script tests, `.LAUNCHER_*` or `.write_session_spec` may remain.
11. Checks:
    - `run_format_code`, `run_mypy_check`, `run_ruff_check`.
    - Unit-filtered `run_pytest_check` on:
      - `test_workspace.py`
      - `test_startup_script.py`
      - `test_startup_script_posix.py`
      - `test_startup_script_github.py`
      - `test_startup_script_mcp_coder_path.py`
      - `test_workspace_untrusted.py`
      - `test_repo_session.py`
      - `test_session_restart_closed_sessions.py`
      - `test_session_launch.py`
    - Run the test count again: it must equal step 2.1.
12. Commit with `git_commit(paths=[…], message="refactor(vscodeclaude): move startup script generation to startup_script")`. Include both the old and new paths of the renamed files.

## ALGORITHM

None: relocation only.

## DATA

No signatures or return values change. `_MCP_CONFIG_FILES: dict[str, str]` stays in `workspace.py`, and `startup_script.py` imports it.

## Failure

- The move causes an import cycle that imports alone can't resolve: write one line to `pr_info/.blocked.txt` and stop.
- The test count differs and the missing test can't be found: write one line to `pr_info/.blocked.txt` and stop.
