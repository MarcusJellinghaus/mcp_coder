# Summary — #1684 Split `workflows/vscodeclaude/workspace.py` (731 lines)

Part of epic #1629. **Pure move**: no logic changes. Rules:
`.claude/knowledge_base/refactoring_principles.md` and
`docs/processes-prompts/refactoring-guide.md`. Issue #1684 lists the extra
allowed edits. Goal: every touched file well below 650 lines.

## Architectural / design changes

`workspace.py` handles four concerns today. The split gives each one its own
sibling module in the same package (`src/mcp_coder/workflows/vscodeclaude/`):

| Module | Concern | Symbols |
|---|---|---|
| `workspace_git.py` (new) | working folder + git clone/checkout/pull | `_remove_readonly`, `get_working_folder_path`, `create_working_folder`, `setup_git_repo` |
| `startup_script.py` (new) | session spec + thin launcher | `get_mcp_coder_install_path`, `create_startup_script` |
| `status_file.py` (new) | status banner + ❌ note from GitHub | `get_status_file_path`, `_find_marked_comment`, `_fetch_marked_comment`, `create_status_file` |
| `workspace.py` (kept) | MCP config/setup validation, gitignore, `.code-workspace`, `tasks.json` | `_MCP_CONFIG_FILES`, `get_workspace_file_path`, `validate_mcp_json`, `validate_setup_commands`, `run_setup_commands`, `update_gitignore`, `create_workspace_file`, `create_vscode_task` |

Dependency direction: `startup_script` imports `_MCP_CONFIG_FILES` from
`.workspace` (the issue wants this). `workspace.py` imports none of the new
modules, so there is no cycle. Code that stays never calls code that moves.
Consumers import from the new modules directly: the re-export block in
`vscodeclaude/__init__.py`, `session_launch.py` and `repo_session.py`. There
are no compatibility re-exports. `.importlinter` and `tach.toml` don't change:
the package has no internal layers, and its tach module stays the same.

Each new module has its own `logger = logging.getLogger(__name__)`, a module
docstring and relative imports, matching the package style.

## Method (KISS)

- Source: `mcp__mcp-tools-py__move_symbol` with `dry_run=true` first. Fix-up:
  - If the tool rewrote call sites in tests to qualified names (`startup_script.create_startup_script(`), turn them back with `edit_file(replace_all=True)` and a plain `from … import …` line.
  - If the tool imported `logger` from `.workspace`, give the module its own logger instead.
- Unused imports: run `mcp__mcp-tools-py__run_ruff_check` and delete what F401 reports, in `workspace.py` and in the test files that lose tests. This is required: a leftover `IssueManager` or `get_vscodeclaude_config` import in `workspace.py` lets a missed patch target resolve silently.
- Test-file renames: `mcp__mcp-workspace__move_file` (git mv). `move_module` can't rename in place. No module imports these test files.
- Whole top-level test classes/functions: `move_symbol` or a hand move of whole statements. Methods leaving `TestWorkspaceSetup` go into a new class in the destination (class line plus a one-line docstring); the methods themselves are unchanged.
- **Silent-trap grep** at the end of every step, one call:
  `search_files(pattern="vscodeclaude\\.workspace\\b|_MODULE =|WORKSPACE =|STATUS_FILE =|import repo_session, workspace", glob="tests/**/*.py")`.
  `...workspace.platform.system` patches the global `platform` module, so leaving it is allowed where the issue says so.
- **Test count**: before each step, and again after it, run
  `run_pytest_check(extra_args=["--collect-only", "-q", "-o", "addopts=", "tests/workflows/vscodeclaude"])`.
  The two totals must be equal: tests only move within this folder.
- Checks per step: `run_format_code`, mypy, ruff, then pytest on the touched test files with the unit filter:
  `markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"]`.
  Step 3 also runs the full unit suite, pylint, vulture, lint-imports, tach and `check_file_size(max_lines=650)`.
- TDD doesn't apply: no behaviour is added. In each step, the tests move in the same commit as the code they cover and must pass unchanged.

## Steps (one commit each)

1. `step_1.md` — `workspace_git.py` plus its tests.
2. `step_2.md` — `startup_script.py`, the test-file renames, the POSIX split and the `platform.system` retarget.
3. `step_3.md` — `status_file.py`, the `test_status_note.py` rename, all doc line refs and the final checks.

## Files created / modified

**Created**
- `src/mcp_coder/workflows/vscodeclaude/workspace_git.py`
- `src/mcp_coder/workflows/vscodeclaude/startup_script.py`
- `src/mcp_coder/workflows/vscodeclaude/status_file.py`
- `tests/workflows/vscodeclaude/test_startup_script_posix.py`

**Renamed (git mv)**
- `tests/workflows/vscodeclaude/test_workspace_startup_script.py` → `test_startup_script.py`
- `tests/workflows/vscodeclaude/test_workspace_startup_script_github.py` → `test_startup_script_github.py`
- `tests/workflows/vscodeclaude/test_status_note.py` → `test_status_file.py`

**Modified: source**
- `src/mcp_coder/workflows/vscodeclaude/workspace.py`
- `src/mcp_coder/workflows/vscodeclaude/__init__.py`
- `src/mcp_coder/workflows/vscodeclaude/session_launch.py`
- `src/mcp_coder/workflows/vscodeclaude/repo_session.py`
- `src/mcp_coder/workflows/vscodeclaude/templates.py` (comments only)
- `src/mcp_coder/workflows/vscodeclaude/types.py` (docstring name only)

**Modified: tests** (all in `tests/workflows/vscodeclaude/`)
- `conftest.py`
- `test_workspace.py`
- `test_workspace_git.py`
- `test_startup_script_mcp_coder_path.py`
- `test_workspace_untrusted.py`
- `test_rate_limit_reraise.py`
- `test_repo_session.py`
- `test_session_restart_closed_sessions.py`
- `test_session_launch.py` (import only, via the tool)

**Modified: docs / whitelist**
- `vulture_whitelist.py` (two comments)
- `docs/coordinator-vscodeclaude.md`
- `docs/environments/environments.md`
- `docs/hub/data-inventory/session.md`
- `docs/hub/data-inventory/status-label.md`

## Constraints to keep in mind

- `get_mcp_coder_install_path` walks up from `Path(__file__)` by a fixed parent count. `startup_script.py` sits next to `workspace.py`, so its behaviour doesn't change. Never move it to another folder depth.
- The conftest `get_vscodeclaude_config` patch line for a new module goes into the commit that creates that module. A target on a module that doesn't exist yet breaks every test that uses `mock_vscodeclaude_config`.
- `test_workspace_untrusted.py` keeps `WORKSPACE` for its `_windows` fixture. `status_file` doesn't import `platform`.
- Sibling #1692 touches neighbouring lines. Whichever merges second rebases.
