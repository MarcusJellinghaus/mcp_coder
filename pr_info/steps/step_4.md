# Step 4 — Split `test_verify_exit_codes.py`: `main()` exit-code tests → `test_verify_exit_code_orchestration.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` exactly. Pure test move: move whole top-level statements and change nothing inside them. Edit only imports and the two module docstrings. Finish with all checks green and produce exactly one commit.

## Preconditions

- The collection-count call from the summary reports **472**. If not, write one line with the actual count to `pr_info/.blocked.txt` and stop.
- `tests/cli/commands/test_verify_exit_code_orchestration.py` does not exist. If it does, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tests/cli/commands/test_verify_exit_codes.py` (679 → ~370)
- `tests/cli/commands/test_verify_exit_code_orchestration.py` (new, ~325)

## WHAT

Move `_LC_VERIFY`, `_PROVIDER_CHECKS`, `_LC_CONFIG`, `_VERIFY`, `_MOCK_LLM_RESPONSE`, `TestExitCodeMatrix` (9 tests) and `TestContractViolationExitCode` (2) = **11 tests**. These run `main()` → `execute_verify`. The classes that stay don't use the moved constants.

`test_verify_exit_codes.py` keeps `_make_claude_result`, `_make_langchain_result`, `_make_mlflow_result` and the `_compute_exit_code` classes: `TestToolsExposedExitCode`, `TestMcpConfigExitCode`, `TestJenkinsExitCode`, `TestPromptsExitCode`, `TestProjectExitCode`, `TestFileAccessExitCode` = **18 tests**.

## HOW

1. `mcp__mcp-tools-py__move_symbol(source_file="tests/cli/commands/test_verify_exit_codes.py", symbol_names=["_LC_VERIFY", "_PROVIDER_CHECKS", "_LC_CONFIG", "_VERIFY", "_MOCK_LLM_RESPONSE", "TestExitCodeMatrix", "TestContractViolationExitCode"], dest_file="tests/cli/commands/test_verify_exit_code_orchestration.py", dry_run=True)`. Review, then run. If the output needs more than import fix-ups, move the whole statements by hand instead. Keep the constants above their users.
2. The new file imports the helpers from the old test module by name:
   ```python
   from tests.cli.commands.test_verify_exit_codes import (
       _make_claude_result,
       _make_langchain_result,
       _make_mlflow_result,
   )
   ```
   Import only these helpers, never a `Test*` class, so that no test gets collected twice. Do not move the helpers into `conftest.py`.
3. `main` (`mcp_coder.cli.main`) and `ResolvedTarget` move with their users. `_compute_exit_code` stays in the old file. Let ruff (F401/F821) confirm the rest (`Any`, `patch`, `pytest`).
4. Module docstrings:
   - `test_verify_exit_code_orchestration.py`: `"""Exit-code tests that run the full CLI path from main() through execute_verify()."""`
   - `test_verify_exit_codes.py`: `"""Tests for _compute_exit_code: how each verify section affects the exit code."""`

## ALGORITHM (verification)

```
run format_code; mypy; ruff
pytest <UNIT> on both files -> 18 + 11 pass
collection count == 472
check_file_size(max_lines=650): neither file listed
full <UNIT> suite once
```

If a check fails and no edit allowed by this step fixes it, write one line to `pr_info/.blocked.txt` and stop.

## DATA

`_MOCK_LLM_RESPONSE: dict[str, Any]` moves unchanged. Test count per file: 18 (`test_verify_exit_codes.py`), 11 (`test_verify_exit_code_orchestration.py`).

## Commit

`run_format_code`, then commit both files:
`refactor(tests): move main() exit-code tests out of test_verify_exit_codes.py`
