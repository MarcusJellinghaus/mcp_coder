# Step 2 — Crash-logging tests: re-mark the subprocess tests, delete the faulthandler subprocess test

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Mark the two crash-logging tests that start a real subprocess
> `crash_logging_integration` and delete the redundant faulthandler
> subprocess test in `tests/cli/test_main.py`. Step 1 already registered the
> marker. One commit.

## WHERE / WHAT

Test files only. TDD does not apply: no behaviour changes, only test tiering.

1. **`tests/utils/test_crash_logging.py`**
   - Add `@pytest.mark.crash_logging_integration` to
     `test_crash_log_captures_real_segfault(tmp_path: Path) -> None`.
   - Add `@pytest.mark.crash_logging_integration` to
     `test_empty_crash_log_deleted_at_exit(tmp_path, exit_line, expected_code)`,
     above its existing `@pytest.mark.parametrize` — one decorator covers both
     parametrized cases.
   - Test bodies stay unchanged.
2. **`tests/cli/test_main.py`**
   - Delete `TestFaulthandlerSafetyNet.test_faulthandler_enabled_on_import`.
     `test_faulthandler_enabled_before_package_imports` (AST check) stays and
     keeps the class.
   - Remove the now-unused import
     `from mcp_coder.utils.subprocess_runner import execute_subprocess`
     (its only use was the deleted test). `import sys` stays — the AST test
     uses `sys.modules`.

## HOW

Plain pytest mark decorators; no fixture or conftest change.

## ALGORITHM

None.

## DATA

None.

## Done when

- `test_crash_logging.py`: the two subprocess tests are deselected by the unit
  filter and selected by `-m crash_logging_integration`; they still pass when
  run with that marker.
- `test_main.py` no longer starts a subprocess.
- Project checks pass.
