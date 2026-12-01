# Step 7 — `test_profiler.bat`: escape parentheses inside the `if` block

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` exactly.
> One-line fix in `tools/test_profiler.bat`. No tests. Run the checks, produce one commit.

## WHERE
- `tools/test_profiler.bat`
- Reference: mcp-workspace `tools/test_profiler.bat`.

## WHAT
Inside `if %PYTEST_EXIT_CODE% neq 0 ( ... )`, change
```bat
    echo WARNING: Some tests failed (exit code: %PYTEST_EXIT_CODE%)
```
to
```bat
    echo WARNING: Some tests failed ^(exit code: %PYTEST_EXIT_CODE%^)
```
Unescaped, the `)` closes the `if` block early.

## ALGORITHM
None.

## Verification
Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`fix(tools): escape parentheses in test_profiler.bat echo`
