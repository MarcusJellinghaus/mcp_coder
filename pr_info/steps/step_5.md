# Step 5 — prompt tests → `test_prompt.py`; delete `test_llm_steps.py`; final verification

## LLM prompt

> Read `pr_info/steps/summary.md` (conventions apply), then implement this step
> (`pr_info/steps/step_5.md`). Pure move of tests, then run the final verification. Produce exactly
> one commit.

## WHERE

- `tests/workflows/rebase/test_llm_steps.py` — source; **deleted** at the end
- `tests/workflows/rebase/test_prompt.py` — destination (tests `rebase_prompt.py`)

## WHAT

Moved verbatim from `test_llm_steps.py` to the end of `test_prompt.py`:
`TestBuildRegressionFixPrompt` (4 tests), `TestCheckToolTexts` (3), `TestMarkerFilterText` (4).
No source change.

## HOW

1. Append the three classes to `test_prompt.py`. Extend its imports: `MagicMock` (with the existing
   `patch` import) and `_marker_filter_text` in the existing
   `from mcp_coder.workflows.rebase_prompt import (...)`. Patch strings
   (`mcp_coder.workflows.rebase_prompt.*`) are already correct — leave them.
2. `test_llm_steps.py` should now hold only imports / docstring → delete it with
   `delete_this_file`. If it still contains any test or helper: write one line to
   `pr_info/.blocked.txt` and stop.

## Final verification (before the commit)

1. **Stale patch targets:** `search_files` in `tests/` for `rebase_module, "` and
   `"mcp_coder.workflows.rebase.`. Every name must be defined or imported in the final `rebase.py`
   (`list_symbols` / read its imports). Confirm `get_working_tree_status`, `is_rebase_in_progress`
   and `get_branch_name_for_logging` still resolve there, and that no test patches a guard / session
   collaborator on `rebase_module` while running the real moved function.
2. **No test lost:** base branch via `get_base_branch`; `git diff <base> -- tests/workflows/rebase`
   (base against the working tree, so step 5's uncommitted changes are included) with
   `compact=False`, `search="^[+-]\s*(def test_|@pytest\.mark\.)"`.
   The set of removed `def test_*` names must equal the set of added ones: 31 each — all 27 from
   `test_llm_steps.py` + `TestShowStage`/`TestHasConflictMarkers`'s 4 from `test_git_helpers.py` —
   and every removed `@pytest.mark.git_integration` reappears.
3. **Compact diff:** `git diff <base>` (compact; base against the working tree, so step 5's
   uncommitted changes are reviewed too) shows only moves, imports, patch-target /
   logger-name retargets, the two added patches in `test_workflow.py`, new-module docstrings /
   logger and the docstring name edits.
4. **File size:** `check_file_size(max_lines=650)` — none of the files listed in `summary.md` is
   reported.
5. **Checks:** `run_format_code`, `run_ruff_check`, `run_mypy_check`, full unit suite (unit filter,
   no path), `markers=["git_integration"]` on `tests/workflows/rebase`, `run_pylint_check`,
   `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`.

If any verification item fails and cannot be fixed with an allowed edit: write one line to
`pr_info/.blocked.txt` and stop.

## ALGORITHM

None — pure move.

## DATA

None.

## Commit

`refactor(rebase): move rebase_prompt tests to test_prompt, drop test_llm_steps (#1690)`.
