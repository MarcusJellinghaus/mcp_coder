# Summary — #1617: `check branch-status --fix N` = N fix attempts in total

## Problem

`mcp-coder check branch-status --fix [N]` wraps `check_and_fix_ci` (which already
makes up to `CI_MAX_FIX_ATTEMPTS` = 4 fix attempts) in an outer loop of N rounds,
with its own duplicated new-run polling and CI wait. Result: `--fix` alone already
allows 4 attempts (docs say 1), rounds 2+ almost never run, and help text / docs
don't match the behaviour.

## Goal

`--fix N` means **at most N fix attempts in total**; `--fix` alone means
`CI_MAX_FIX_ATTEMPTS` (4); `--fix 0` / no flag means no fix; negative values are
rejected by the parser.

## Architectural / design changes

| Before | After |
|--------|-------|
| `check_and_fix_ci` loop bound hard-wired to `CI_MAX_FIX_ATTEMPTS` | Keyword-only `max_fix_attempts: int = CI_MAX_FIX_ATTEMPTS` bounds the loop and both log lines. Callers that don't pass it (`implement`, `fix_ci`, `review`) are byte-identical. |
| `_run_auto_fixes` = outer loop of N `check_and_fix_ci` calls + run-id polling (6 × 5 s) + `_wait_for_ci_completion` + own `CIResultsManager` | `_run_auto_fixes` = guards + **one** `check_and_fix_ci(..., max_fix_attempts=fix_attempts)` call; its result is returned as-is (trusted, as today). |
| `_run_auto_fixes(..., fix_attempts=1, ci_timeout=180, llm_truncate=False)` with an unreachable `fix_attempts == 0` branch | `_run_auto_fixes(..., fix_attempts=CI_MAX_FIX_ATTEMPTS)`; `ci_timeout`, `llm_truncate` and the 0-branch removed. |
| Parser: `--fix` `type=int`, `const=1`, help "Fix issues up to N times" | `type=_validate_fix` (non-negative), `const=CI_MAX_FIX_ATTEMPTS`, help built from the constant. `const` bypasses the type function, so bare `--fix` gives 4. |
| `--ci-timeout` also drove the wait between fix rounds | `--ci-timeout` only drives the CI wait before the report. |

Layering: `cli/parsers.py` newly imports `workflow_steps.constants` (pure constants
module; allowed by import-linter and tach). `_wait_for_ci_completion`, `time` and
`CIResultsManager` stay in `check_branch_status.py` — `execute_check_branch_status`
still uses them for `--ci-timeout` and `--wait-for-pr`.

Intended behaviour changes (state in the PR): explicit `--fix 1` drops from
effectively up to 4 attempts to 1; `--fix 3` means at most 3 attempts; with
`--ci-timeout > 0` there is no CLI-side CI wait after fixing. Exit codes unchanged.
The "Known limitation" note in the docs is untouched.

## Files modified

| File | Change |
|------|--------|
| `src/mcp_coder/workflow_steps/ci.py` | `check_and_fix_ci`: `max_fix_attempts` param, loop bound, 2 log lines, comment, docstring |
| `src/mcp_coder/cli/commands/check_branch_status.py` | `_run_auto_fixes` reduced to one call; call site + docstrings in `execute_check_branch_status` |
| `src/mcp_coder/cli/parsers.py` | `_validate_fix`; `--fix` type/const/help; import `CI_MAX_FIX_ATTEMPTS` |
| `docs/cli-reference.md` | `--fix [N]` bullet |
| `tests/workflow_steps/test_ci_fix_loop.py` | New `TestMaxFixAttempts` (one test) |
| `tests/cli/commands/test_check_branch_status_auto_fixes.py` | Delete `TestFixRetryLogic`; tighten two `TestRunAutoFixes` tests |
| `tests/cli/commands/test_check_branch_status.py` | `_run_auto_fixes` kwargs assertion |
| `tests/cli/test_parsers.py` | 3 × `fix == 1` → `CI_MAX_FIX_ATTEMPTS` |
| `tests/cli/commands/test_check_branch_status_cli_integration.py` | 3 × `fix == 1` → `CI_MAX_FIX_ATTEMPTS`; rename one test; add negative-value test |

No files or folders are created besides these plan files.

## Steps

1. [step_1.md](./step_1.md) — `check_and_fix_ci(max_fix_attempts=...)` + loop test.
2. [step_2.md](./step_2.md) — CLI: single call in `_run_auto_fixes`, parser `--fix`, docs, test updates.
