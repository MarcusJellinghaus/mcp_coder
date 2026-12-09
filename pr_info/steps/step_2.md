# Step 2 — Move the step functions out of `create_pr/core.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> This is a pure move: function bodies and decorators stay byte-identical. The only changes allowed are imports, patch-target strings, module boilerplate and the edits this step names.
> Follow `.claude/knowledge_base/refactoring_principles.md`. Move the source and update the patch targets in this one step, because there is no green state in between.
> Run all checks, then make exactly one commit.

## Precondition

Step 1 is committed: `tests/workflows/create_pr/test_cleanup.py` and `test_summary.py` exist, and `test_file_operations.py` and `test_generation.py` do not. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

New source modules in `src/mcp_coder/workflows/create_pr/`:

- `cleanup.py`
- `summary.py`
- `prerequisites.py`

Modified files:

- `src/mcp_coder/workflows/create_pr/core.py`
- `tests/workflows/create_pr/test_cleanup.py`, `test_summary.py`, `test_prerequisites.py` and `test_phase_lines.py`
- `tests/workflows/test_create_pr_integration.py`
- `docs/hub/data-inventory/issue.md`, `docs/hub/data-inventory/repo.md`

## WHAT (signatures unchanged, moved as-is)

```python
# cleanup.py
def delete_pr_info_directory(project_dir: Path) -> bool
def clean_profiler_output(project_dir: Path) -> bool
def cleanup_repository(project_dir: Path) -> bool

# summary.py
@log_phase("pr_summary")
def generate_pr_summary(project_dir: Path, provider: str,
                        mcp_config: str | None = None,
                        settings_file: str | None = None) -> tuple[str, str]

# prerequisites.py
@log_phase("prerequisites")
def check_prerequisites(project_dir: Path) -> bool
```

## HOW

### 1. Baseline

Collect-only counts for:

- `tests/workflows/create_pr/test_cleanup.py`, `test_summary.py`, `test_prerequisites.py`, `test_phase_lines.py`, `test_repository.py`
- `tests/workflows/test_create_pr_integration.py`

### 2. Move the source

Use `mcp__mcp-tools-py__move_symbol`, one call per module. Dry run each call first.

- `source_file="src/mcp_coder/workflows/create_pr/core.py"`, `symbol_names=["delete_pr_info_directory", "clean_profiler_output", "cleanup_repository"]`, `dest_file="src/mcp_coder/workflows/create_pr/cleanup.py"`. All three move in one call, because `cleanup_repository` calls the other two.
- `symbol_names=["generate_pr_summary"]`, `dest_file="src/mcp_coder/workflows/create_pr/summary.py"`.
- `symbol_names=["check_prerequisites"]`, `dest_file="src/mcp_coder/workflows/create_pr/prerequisites.py"`.

Keep the function order of the source.

### 3. Fix up the source by hand

Only the edits below are allowed.

**New modules.** Each one gets:

- a short module docstring, e.g. `"""Repository cleanup for the create-pr workflow (pr_info/ and profiler output).\n\nMust not import ``create_pr.core``.\n"""`, with the same pattern for `summary.py` ("LLM-generated PR title and body") and `prerequisites.py` ("Pre-PR checks");
- `import logging`;
- `logger = logging.getLogger(__name__)`;
- absolute imports only.

**Expected imports:**

- `cleanup.py`: `logging`, `shutil`, `pathlib.Path`.
- `summary.py`:
  - `logging`, `Path`
  - `PROMPTS_FILE_PATH` (`mcp_coder.constants`)
  - `prepare_llm_environment` (`mcp_coder.llm.env`)
  - `prompt_llm` (`mcp_coder.llm.interface`)
  - `get_current_branch_name` (`mcp_coder.mcp_workspace_git`)
  - `detect_base_branch` (`mcp_coder.mcp_workspace_github`)
  - `get_prompt` (`mcp_coder.prompt_manager`)
  - `get_branch_name_for_logging` (`mcp_coder.utils.git_utils`)
  - `get_pr_diff` (`mcp_coder.workflow_steps.pr_description`)
  - `log_phase` (`mcp_coder.workflow_utils.phase_log`)
  - `parse_pr_summary` from `mcp_coder.workflows.create_pr.helpers`, never from `core`
- `prerequisites.py`:
  - `logging`, `Path`
  - `get_current_branch_name`, `detect_base_branch`
  - `check_git_clean`, `is_branch_not_base` (`mcp_coder.workflow_steps.prerequisites`)
  - `log_phase`
  - `TaskTrackerFileNotFoundError`, `get_incomplete_tasks` (`mcp_coder.workflow_utils.task_tracker`)

No new module imports `mcp_coder.workflows.create_pr.core`. Any `logger` or `parse_pr_summary` that `move_symbol` imported from `core` must be replaced as listed above.

**`core.py`:**

- Bind the moved names with three plain lines:
  - `from mcp_coder.workflows.create_pr.cleanup import cleanup_repository`
  - `from mcp_coder.workflows.create_pr.prerequisites import check_prerequisites`
  - `from mcp_coder.workflows.create_pr.summary import generate_pr_summary`

  If `move_symbol` rewrote call sites to `module.func(...)` or added `import … as module`, revert to the plain names. The call sites in `core.py` keep their original text.
- The same applies to the test files that import a moved name: `test_phase_lines.py`, `test_cleanup.py`, `test_summary.py`, `test_prerequisites.py` and the function-local imports in `tests/workflows/test_create_pr_integration.py`. Any call site in a test body that `move_symbol` rewrote (e.g. `prerequisites.check_prerequisites(...)`) goes back to the plain name, imported with the plain `from … import name` lines listed in Step 4.
- Keep both re-exports: `from mcp_coder.workflows.create_pr.helpers import parse_pr_summary as parse_pr_summary` and `ensure_closing_reference as ensure_closing_reference`.
- Keep the comment `# Re-export parse_pr_summary for backward compatibility` / `# (imported from helpers above)` in `core.py`. If `move_symbol` carried it into `prerequisites.py`, put it back in `core.py` in its original place, right after `logger = logging.getLogger(__name__)` and before `create_pull_request`, and remove it from `prerequisites.py`.
- Trim the module docstring to:
  ```
  """Create pull request workflow script.

  This module orchestrates the complete PR creation workflow.
  """
  ```
- Delete the line `# Note: PROMPTS_FILE_PATH imported from constants` and the blank line after it.
- Remove the now-unused imports with `mcp__mcp-tools-py__run_ruff_fix(select=["F401"], target_directories=["src/mcp_coder/workflows/create_pr"])`. Expected to go:
  - `shutil`
  - `PROMPTS_FILE_PATH`
  - `prepare_llm_environment`, `prompt_llm`, `get_prompt`, `get_branch_name_for_logging`, `get_pr_diff`
  - `check_git_clean`, `is_branch_not_base`
  - `TaskTrackerFileNotFoundError`, `get_incomplete_tasks`

  Afterwards, confirm that `get_current_branch_name`, `detect_base_branch`, `log_phase` and both `… as …` re-exports are still imported.

### 4. Update test imports and patch targets

String targets are not rewritten by `move_symbol`. Abbreviations: `P = "mcp_coder.workflows.create_pr"`.

- `test_cleanup.py`:
  - Import `cleanup_repository` and `delete_pr_info_directory` from `{P}.cleanup`.
  - `{P}.core.logger` → `{P}.cleanup.logger`
  - `{P}.core.shutil.rmtree` → `{P}.cleanup.shutil.rmtree`
  - `{P}.core.clean_profiler_output` → `{P}.cleanup.clean_profiler_output`
  - `{P}.core.delete_pr_info_directory` → `{P}.cleanup.delete_pr_info_directory`
- `test_summary.py`:
  - Import `generate_pr_summary` from `{P}.summary`.
  - `{P}.core.{detect_base_branch, get_current_branch_name, get_pr_diff, get_prompt, prompt_llm}` → `{P}.summary.*`
- `test_prerequisites.py`:
  - Import `check_prerequisites` from `{P}.prerequisites`.
  - `{P}.core.{check_git_clean, get_incomplete_tasks, get_current_branch_name, detect_base_branch}` → `{P}.prerequisites.*`
- `test_phase_lines.py`:
  - Add `_PREREQ = "mcp_coder.workflows.create_pr.prerequisites"` and `_SUMMARY = "mcp_coder.workflows.create_pr.summary"` next to `_CORE`.
  - Import `check_prerequisites` from `.prerequisites` and `generate_pr_summary` from `.summary`; remove both from the `core` import.
  - In `test_check_prerequisites_logs_one_pair`, the patches move from `_CORE` to `_PREREQ`.
  - In `test_generate_pr_summary_llm_failure_logs_error`, the patches move from `_CORE` to `_SUMMARY`.
  - All other tests, including the `_CORE` patch of `cleanup_repository`, stay unchanged.
- `tests/workflows/test_create_pr_integration.py`, function-local imports:
  - `check_prerequisites` (two sites) comes from `{P}.prerequisites`.
  - `cleanup_repository, delete_pr_info_directory` come from `{P}.cleanup`.
  - `generate_pr_summary` comes from `{P}.summary`.
  - The `check_prerequisites, cleanup_repository` block splits into two import lines, one per module.
  - `delete_pr_info_directory` (permission test) comes from `{P}.cleanup`.
  - Patch strings: `{P}.core.prompt_llm` → `{P}.summary.prompt_llm`, and `{P}.core.shutil.rmtree` → `{P}.cleanup.shutil.rmtree`.
  - `parse_pr_summary` and `run_create_pr_workflow` stay imported from `core`. All `TestWorkflowMainFunction` patches stay on `core`.
- Do not touch `conftest.py` or the orchestration tests.

### 5. Leftover-target check

Use `mcp__mcp-workspace__search_files` with
`pattern="create_pr\.core\.(shutil|logger|delete_pr_info_directory|clean_profiler_output|get_prompt|get_pr_diff|prompt_llm|prepare_llm_environment|get_branch_name_for_logging|check_git_clean|get_incomplete_tasks|is_branch_not_base|TaskTrackerFileNotFoundError|PROMPTS_FILE_PATH)"`
over `tests/**/*.py`. Expect no match.

Then search the f-string patches with
`pattern="_CORE\}\.(shutil|logger|delete_pr_info_directory|clean_profiler_output|get_prompt|get_pr_diff|prompt_llm|prepare_llm_environment|get_branch_name_for_logging|check_git_clean|get_incomplete_tasks|is_branch_not_base|TaskTrackerFileNotFoundError|PROMPTS_FILE_PATH)"`
over `tests/workflows/create_pr/test_phase_lines.py`. Expect no match.

Then check by reading that no `core.get_current_branch_name` or `core.detect_base_branch` patch remains in:

- `test_summary.py`, `test_prerequisites.py`;
- the two moved-function tests of `test_phase_lines.py`.

These patches would still resolve but replace nothing.

### 6. Docs line numbers

In the new `core.py`, find:

- the line of `username = get_authenticated_username()` inside `_add_pr_assignee_best_effort`;
- the line of `if not get_repo_flag(project_dir, "auto_review_implementation"):`.

Use `read_file` with line numbers. Replace `create_pr/core.py:438` in `docs/hub/data-inventory/issue.md` with the first line number, and `create_pr/core.py:434` in `docs/hub/data-inventory/repo.md` with the second.

### 7. Format

`mcp__mcp-tools-py__run_format_code`.

## ALGORITHM

```
for module, names in [(cleanup, trio), (summary, [generate_pr_summary]), (prerequisites, [check_prerequisites])]:
    move_symbol(core.py, names, module)          # dry run first
fix new-module boilerplate/imports; core.py binds names via plain from-imports
ruff F401 fix on create_pr/; confirm re-exports + "Re-export" comment remain in core.py
retarget test imports/patch strings per list; grep for leftovers
update two docs line refs; format
```

## DATA

- Return types are unchanged (`bool`, `tuple[str, str]`).
- Approximate sizes: `core.py` ~460 lines, `cleanup.py` ~115, `summary.py` ~110, `prerequisites.py` ~75. Expected logger names: `mcp_coder.workflows.create_pr.cleanup`, `.summary` and `.prerequisites`.

## Checks

- Collect-only on the six baseline files: each count equals its baseline. If not, write one line to `pr_info/.blocked.txt` and stop.
- Targeted pytest with the unit filter (from `.claude/CLAUDE.md`) on:
  - `tests/workflows/create_pr/test_cleanup.py`, `test_summary.py`, `test_prerequisites.py`, `test_phase_lines.py`, `test_repository.py`, `test_parsing.py`, `test_workflow.py`, `test_workflow_helpers.py`
  - `tests/workflows/test_create_pr_integration.py`
- `run_pytest_check(markers=["git_integration"], extra_args=["tests/workflows/test_create_pr_integration.py"])`.
- Full unit suite once.
- `run_mypy_check`, `run_ruff_check`, `run_pylint_check`, `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`.
- `check_file_size(max_lines=650)`: none of these is listed:
  - `core.py`, `cleanup.py`, `summary.py`, `prerequisites.py`
  - `test_cleanup.py`, `test_repository.py`, `test_summary.py`, `test_prerequisites.py`
  - `tests/workflows/test_create_pr_integration.py`
- Compact diff (`mcp__mcp-workspace__git` diff against the base branch):
  - only moved blocks, imports, patch strings, new-module boilerplate, the `core.py` docstring/comment edits and the two docs line numbers;
  - no change inside any moved function or decorator line;
  - `@log_phase("prerequisites")` and `@log_phase("pr_summary")` present in their new modules.

## Commit

Run `mcp__mcp-workspace__git_commit` with `paths` set to all files listed under WHERE. Message:
`refactor(create_pr): split cleanup, summary and prerequisites out of core.py (#1687)`
