# Step 2 — Split the polling tests out of `test_ci.py`

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) exactly. Step 1 is already committed. It is a pure move of whole test classes: follow `.claude/knowledge_base/refactoring_principles.md`. Make only the edits listed here. Produce exactly one commit.

## TDD adaptation (pure move)
No new tests. The tests themselves move. Proof that none were lost: the collected test count of the moved classes is the same before and after.

## WHERE
- Source: `tests/workflow_steps/test_ci.py`
- New: `tests/workflow_steps/test_ci_polling.py`, `tests/workflow_steps/test_ci_polling_budgets.py`

## WHAT (classes moved whole, including their `_run` / `_no_run` / `_lookup_failed_run` staticmethods)
| Destination | Classes |
|---|---|
| `test_ci_polling.py` (~300 lines) | `TestPollForCiCompletionHeartbeat`, `TestPollForCiCompletionShaCorrelation` |
| `test_ci_polling_budgets.py` (~275 lines) | `TestPollForCiCompletionNoRunWithExpectedSha`, `TestPollForCiCompletionLookupFailed` |

`test_ci.py` keeps (~185 lines): `_make_config`, `_make_failed_summary`, `TestDefaultPromptHeaders`, `TestDefaultSessionDir`, `TestRunCiAnalysisPropagatesLlmFailures`, `TestRunCiFixAbsorbsLlmFailures`.

`test_ci.py` has no module-level markers, `pytestmark` or file-local fixtures, so there is nothing to copy.

## HOW
1. Baseline: run the unit filter with `extra_args=["tests/workflow_steps/test_ci.py", "-v"]`. Note the number of tests in each of the 4 classes above.
2. `move_symbol(source_file="tests/workflow_steps/test_ci.py", symbol_names=["TestPollForCiCompletionHeartbeat", "TestPollForCiCompletionShaCorrelation"], dest_file="tests/workflow_steps/test_ci_polling.py")`. Dry run first.
3. `move_symbol(source_file="tests/workflow_steps/test_ci.py", symbol_names=["TestPollForCiCompletionNoRunWithExpectedSha", "TestPollForCiCompletionLookupFailed"], dest_file="tests/workflow_steps/test_ci_polling_budgets.py")`. Dry run first.
4. If a dry run changes anything inside the classes beyond imports, move the whole classes by hand instead. Do not change anything inside them.
5. Fix up each new file:
   - Add a module docstring, e.g. `"""Tests for heartbeat logging and SHA correlation in workflow_steps/ci_polling.py."""` and `"""Tests for the expected-SHA and lookup-failed poll budgets in workflow_steps/ci_polling.py."""`.
   - Imports it needs, written as plain `from … import` lines:
     - `logging`, `Any`, `MagicMock`/`patch` and `pytest` as used
     - `from mcp_coder.workflow_steps.ci_polling import _poll_for_ci_completion`
     - the `CI_*` constants from `mcp_coder.workflow_steps.constants` as used
   - Neither file may import from `tests.workflow_steps.test_ci`.
6. `mcp__mcp-tools-py__run_ruff_fix(select=["F401"])` removes the imports `test_ci.py` no longer uses (e.g. `CI_*` constants, `_poll_for_ci_completion`, `logging`, `Any`).

## ALGORITHM (edit procedure)
```
baseline counts of the 4 classes
move_symbol 2 classes -> test_ci_polling.py
move_symbol 2 classes -> test_ci_polling_budgets.py
fix up docstrings/imports in both new files
ruff_fix F401
compare counts; run checks
```

## DATA
None.

## Checks (all must pass before the commit)
1. Run the unit filter with `extra_args=["tests/workflow_steps/test_ci.py", "tests/workflow_steps/test_ci_polling.py", "tests/workflow_steps/test_ci_polling_budgets.py", "-v"]`. The per-class counts must match the baseline, and the total must be the same as in HOW step 1.
2. `mcp__mcp-workspace__check_file_size(max_lines=650)` reports none of these as over the limit:
   - `src/mcp_coder/workflow_steps/ci.py`
   - `src/mcp_coder/workflow_steps/ci_polling.py`
   - `tests/workflow_steps/test_ci.py`
   - `tests/workflow_steps/test_ci_polling.py`
   - `tests/workflow_steps/test_ci_polling_budgets.py`

   If any of them is over, write one line to `pr_info/.blocked.txt` and stop.
3. Compact diff against the base branch: `mcp__mcp-workspace__git(command="diff", args=["<base>...HEAD"])`. It shows only moves, imports and the allowed edits from step 1.
4. `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`, `mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_vulture_check`, `mcp__mcp-tools-py__run_lint_imports_check`, `mcp__mcp-tools-py__run_tach_check`.
5. Run the full unit suite once (unit filter from CLAUDE.md, no paths).
6. `mcp__mcp-tools-py__run_format_code`, then commit.

## Commit message
`test(ci): split polling tests into test_ci_polling(_budgets).py`
