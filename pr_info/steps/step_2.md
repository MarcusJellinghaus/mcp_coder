# Step 2 — Make the create_plan tests mirror the source, then verify everything

Read `pr_info/steps/summary.md` first. Step 1 is done: `create_plan/prompts.py` and
`create_plan/constants.py` exist, and `test_prompt_execution.py` already uses `_PROMPTS_MODULE`.
This is a **pure move** of test code: follow `.claude/knowledge_base/refactoring_principles.md`.

## LLM prompt

> Implement Step 2 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_2.md`.
> Rename `tests/workflows/create_plan/test_prompt_execution.py` to `test_prompts.py` and update its one
> importer. Move the `TestValidateOutputFiles` class unchanged into
> `tests/workflows/create_plan/test_prerequisites.py`. Check that no test was lost, then run the full
> verification listed in this step (file sizes, compact diff and all checks). Make one commit.

## Precondition

Before any edit, run pytest with the unit marker filter from `CLAUDE.md` and
`extra_args=["tests/workflows/create_plan/test_prompt_execution.py"]`. It must report **27 passed**. If
the file does not exist or the count is not 27, write one line to `pr_info/.blocked.txt` with the
observed count and stop.

## WHERE

- `tests/workflows/create_plan/test_prompt_execution.py` → `tests/workflows/create_plan/test_prompts.py` (rename)
- `tests/workflows/create_plan/test_prerequisites.py` — receives `TestValidateOutputFiles`
- `tests/workflows/create_plan/test_plan_prompt_slots.py` — import path of `_make_issue_data`

No source file changes in this step.

## WHAT

No new functions. What moves:
- `class TestValidateOutputFiles` (5 tests: `test_validate_output_files_both_exist`,
  `..._missing_summary`, `..._missing_step_1`, `..._both_missing`, `..._directory_missing`).

What stays in `test_prompts.py`: `_PROMPTS_MODULE`, `TestLoadPromptOrExit` (4), `TestFormatInitialPrompt`
(3), `_make_issue_data`, `TestRunPlanningPrompts` (15). That makes 22 tests.

## HOW

1. Rename with `mcp__mcp-workspace__move_file(source_path="tests/workflows/create_plan/test_prompt_execution.py",
   destination_path="tests/workflows/create_plan/test_prompts.py")`. It uses `git mv`, which keeps the
   history.
   - Why not `move_module`: it moves a module into another package and cannot rename one in place.
   - The only importer is `test_plan_prompt_slots.py`. Change its line to
     `from tests.workflows.create_plan.test_prompts import _make_issue_data`.
   - Afterwards, `search_files(pattern="test_prompt_execution", glob="tests/**/*.py")` must return 0
     matches. The historical `docs/tests/performance_data/*.txt` files are left alone.
2. Move `TestValidateOutputFiles` by hand, as one whole top-level statement:
   - Append the class verbatim to the end of `test_prerequisites.py`, preceded by two blank lines.
   - In `test_prerequisites.py`, add `validate_output_files` to the existing
     `from mcp_coder.workflows.create_plan import (...)` block. `Path` is already imported there.
   - Delete the class from `test_prompts.py`, and remove `validate_output_files` from its
     `from mcp_coder.workflows.create_plan import (...)` block.
   - Change nothing inside the class.

## ALGORITHM

None. This is a pure move. Order: count the tests → rename → fix the importer → move the class → fix
the imports → verify.

## DATA

No data-structure or return-value changes.

## Checks and final verification (all must pass before the commit)

1. `mcp__mcp-tools-py__run_format_code`
2. No test lost: run pytest with the unit marker filter and
   `extra_args=["tests/workflows/create_plan/test_prompts.py"]`; it must report **22 passed**. Then run
   it with `extra_args=["tests/workflows/create_plan/test_prerequisites.py::TestValidateOutputFiles"]`;
   it must report **5 passed**. 22 + 5 = 27.
3. `mcp__mcp-workspace__check_file_size(max_lines=650)`. It must not list any of these files:
   `src/mcp_coder/workflows/create_plan/core.py`, `prompts.py`, `constants.py`,
   `tests/workflows/create_plan/test_prompts.py`, `tests/workflows/create_plan/test_prerequisites.py`.
4. No silent mock:
   `search_files(pattern="_CORE}\\.(get_prompt|prompt_llm|store_session|resolve_prompt_slots)", glob="tests/workflows/create_plan/*.py")`
   must return 0 matches.
5. Compact diff: run `mcp__mcp-workspace__git(command="diff", args=["<base>...HEAD"])`, with `<base>` from
   `mcp__mcp-workspace__get_base_branch`, plus the working-tree diff. It may show only moved code,
   import lines, new-file docstrings and loggers, the `_CORE` → `_PROMPTS_MODULE` targets, the `core.py`
   docstring line and the `core.py` → `prompts.py` texts. Anything else is a code change: revert it.
6. `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`,
   `mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_vulture_check`,
   `mcp__mcp-tools-py__run_lint_imports_check`, `mcp__mcp-tools-py__run_tach_check`.
7. The full unit suite: `mcp__mcp-tools-py__run_pytest_check` with the unit marker filter from
   `CLAUDE.md` and no path.

## Commit

One commit, for example:
`refactor(create_plan): rename test_prompt_execution.py to test_prompts.py, move TestValidateOutputFiles`
