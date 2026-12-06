# Step 2 — CLI: `--fix N` = N fix attempts, single `check_and_fix_ci` call

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 (`check_and_fix_ci(max_fix_attempts=...)`) must already be in place;
> if `check_and_fix_ci` in `src/mcp_coder/workflow_steps/ci.py` has no
> `max_fix_attempts` parameter, write one line to `pr_info/.blocked.txt` and stop.
> Update the tests first, then the implementation. Change only the files listed
> in this step. Run format, pylint, mypy, pytest (fast unit set, `-n auto`),
> ruff, vulture and lint-imports; all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/cli/commands/check_branch_status.py` — `_run_auto_fixes`,
  `execute_check_branch_status`
- `src/mcp_coder/cli/parsers.py` — new `_validate_fix`; `--fix` argument
- `docs/cli-reference.md` — `--fix [N]` bullet (around line 517)
- Tests:
  - `tests/cli/commands/test_check_branch_status_auto_fixes.py`
  - `tests/cli/commands/test_check_branch_status.py`
  - `tests/cli/test_parsers.py`
  - `tests/cli/commands/test_check_branch_status_cli_integration.py`

## WHAT

```python
# check_branch_status.py
def _run_auto_fixes(
    project_dir: Path,
    report: BranchStatusReport,
    provider: str,
    mcp_config: str | None,
    settings_file: str | None = None,
    fix_attempts: int = CI_MAX_FIX_ATTEMPTS,
) -> bool: ...

# parsers.py
def _validate_fix(value: str) -> int: ...
```

## HOW

### `check_branch_status.py`

- Import: `from ...workflow_steps.constants import CI_MAX_FIX_ATTEMPTS`.
- `_run_auto_fixes`:
  - Remove parameters `ci_timeout`, `llm_truncate`; default `fix_attempts` to
    `CI_MAX_FIX_ATTEMPTS`.
  - Delete: the `fix_attempts == 0` branch, the `fix_attempts == 1` special case,
    the `CIResultsManager` setup, the whole `for attempt in range(fix_attempts)`
    loop (run-id polling, `time.sleep`, `_wait_for_ci_completion`).
  - Keep: the CI-not-failed early return, `check_formatter_config`, current-branch
    resolution, the `PushRejectedError` handler and the generic `except`.
  - Docstring: `fix_attempts: Maximum number of CI fix attempts in total
    (passed to check_and_fix_ci as max_fix_attempts).` Returns: `True if no
    fix was needed or check_and_fix_ci succeeded, False otherwise.`
- `execute_check_branch_status`:
  - Call `_run_auto_fixes(project_dir, report, provider, mcp_config,
    settings_file=settings_file, fix_attempts=args.fix)`; drop the
    `ci_timeout=` / `llm_truncate=` kwargs and the `# NEW` comments.
  - Docstring: `- fix: Maximum number of CI fix attempts (0 = no fix)`.
  - Rename the `# Attempt fixes with retry` comment to `# Attempt fixes`.
- Keep `time`, `CIResultsManager` and `_wait_for_ci_completion`; they are still
  used by `execute_check_branch_status`.

### `parsers.py`

- Import: `from ..workflow_steps.constants import CI_MAX_FIX_ATTEMPTS`.
- `_validate_fix`: copy of `_validate_ci_timeout` with messages
  `"--fix must be non-negative"` / `"--fix must be an integer"`.
- `--fix` argument:
  ```python
  branch_status_parser.add_argument(
      "--fix",
      nargs="?",
      type=_validate_fix,
      const=CI_MAX_FIX_ATTEMPTS,
      default=0,
      metavar="N",
      help=(
          "Fix CI failures: up to N fix attempts "
          f"(no N: {CI_MAX_FIX_ATTEMPTS}; 0 = no fix)"
      ),
  )
  ```
  `const` bypasses the type function, so bare `--fix` gives `CI_MAX_FIX_ATTEMPTS`.

### `docs/cli-reference.md`

Replace the `--fix [N]` bullet with:

> - `--fix [N]` tries to fix CI failures with up to N fix attempts (`--fix` alone = 4; default 0 = read-only). After each attempt it waits for the new CI run and stops as soon as CI passes. `--llm-method`, `--mcp-config` and `--settings` apply to the fixes.

Keep the `--fix 3` example and the "Known limitation" note unchanged.

## ALGORITHM (`_run_auto_fixes`)

```
if report.ci_status != FAILED: return True
if formatter_err := check_formatter_config(...): log; return False
try:
    branch = get_current_branch_name(project_dir); if not branch: log; return False
    return check_and_fix_ci(project_dir, branch, provider, mcp_config, settings_file,
                            max_fix_attempts=fix_attempts)
except PushRejectedError: log with BRANCH_MOVED_NEXT_STEP; return False
except Exception: log; return False
```

## DATA

`_run_auto_fixes` → `bool` (unchanged contract). `args.fix` → `int >= 0`
(`CI_MAX_FIX_ATTEMPTS` for bare `--fix`).

## Tests (update first)

`tests/cli/commands/test_check_branch_status_auto_fixes.py`:
- Delete class `TestFixRetryLogic` entirely.
- `test_run_auto_fixes_ci_only_success`: assert
  `mock_check_ci.assert_called_once_with(project_dir, "feature/test-branch",
  "claude", None, None, max_fix_attempts=CI_MAX_FIX_ATTEMPTS)`.
- `test_run_auto_fixes_push_rejected_stops_without_retry`: keep
  `@pytest.mark.parametrize("fix_attempts", [1, 3])`; drop the `CIResultsManager`
  patch and its `mock_ci_manager` parameter; assert
  `mock_check_ci.call_args.kwargs["max_fix_attempts"] == fix_attempts`.
- Import `CI_MAX_FIX_ATTEMPTS` from `mcp_coder.workflow_steps.constants`.
- Leave the other tests (including `test_auto_fix_format_code_false_skips_formatter`)
  unchanged.

`tests/cli/commands/test_check_branch_status.py`
(`test_execute_check_branch_status_with_fixes_success`): the expected
`_run_auto_fixes` call becomes
`(project_dir, failed_ci_report, "claude", None, settings_file=None, fix_attempts=1)`.

`tests/cli/test_parsers.py`: the three bare-`--fix` assertions
(`test_check_branch_status_with_fix_flag`, `test_check_branch_status_with_all_flags`,
`test_check_branch_status_routing_with_flags`) change from `== 1` to
`== CI_MAX_FIX_ATTEMPTS`.

`tests/cli/commands/test_check_branch_status_cli_integration.py`:
- `test_fix_without_argument_defaults_to_one` → rename to
  `test_fix_without_argument_defaults_to_max_fix_attempts`; assert
  `args.fix == CI_MAX_FIX_ATTEMPTS`; update its docstring.
- `test_check_branch_status_command_with_fix_flag` and
  `test_check_branch_status_command_is_implemented`: `== 1` →
  `== CI_MAX_FIX_ATTEMPTS`.
- Add to `TestCheckBranchStatusParserEnhancements`:
  `test_fix_rejects_negative_values` — `pytest.raises(SystemExit)` on
  `["check", "branch-status", "--fix", "-1"]` (pattern of
  `test_ci_timeout_rejects_negative_values`).
- Existing tests already cover `--fix 0` → 0 and an integer `N` → N
  (`--fix 3`, `--fix 2`).

## Commit

`feat(cli): --fix N means N fix attempts in total`

The PR description lists the intended behaviour changes from `summary.md`.
