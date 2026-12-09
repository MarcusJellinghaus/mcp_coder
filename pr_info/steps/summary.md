# Summary — #1686: split `src/mcp_coder/workflow_steps/ci.py` (729 lines)

Part of epic #1629 (split all files over 650 lines). **Pure move**, no behaviour change.

Rules (read before every step):
- `.claude/knowledge_base/refactoring_principles.md`
- `docs/processes-prompts/refactoring-guide.md`
- Epic #1629, section "Cross-cutting: `move_symbol` output needs a fix-up"

## Architectural / design change

`workflow_steps/ci.py` holds two concerns:

1. **CI polling**: ask GitHub for the CI result of a branch / commit, and wait for a new run after a push. `workflow_steps/merge.py` and `workflows/create_pr/post_creation.py` use this on its own.
2. **CI analysis / fix loop**: LLM analysis, LLM fix, commit/push, re-poll (`check_and_fix_ci`).

The polling half moves into a new flat sibling module, `workflow_steps/ci_polling.py`. It sits next to the existing `ci_errors.py` and `ci_fix_helpers.py`:

```
workflow_steps/
  ci.py             CIFixConfig, _run_ci_analysis, _run_ci_fix,
                    _run_ci_analysis_and_fix, check_and_fix_ci   (~490 lines)
  ci_polling.py     NEW: _short_sha, _poll_for_ci_completion (@log_phase("ci_wait")),
                    _wait_for_new_ci_run                          (~280 lines)
  ci_errors.py      unchanged (_classify_ci_exception, now imported by ci_polling)
  ci_fix_helpers.py unchanged
```

Dependency direction: `ci` → `ci_polling` → `ci_errors`, `constants`. `ci_polling` never imports `ci`. That is why `_short_sha` moves too: `ci.py` still uses it and imports it back from `ci_polling`.

Consequences:
- **`time` moves with the polling code.** `ci.py` no longer imports `time`, so every test patch of `mcp_coder.workflow_steps.ci.time.sleep` must target `mcp_coder.workflow_steps.ci_polling.time.sleep`.
- **Log records of the polling code have a new logger name:** `mcp_coder.workflow_steps.ci_polling`. `caplog` scopes that named `…ci` must follow. Where a test needs records from both modules, it uses the parent logger `mcp_coder.workflow_steps`.
- **No architecture config changes.** `.importlinter` and `tach.toml` treat `mcp_coder.workflow_steps` as one layer / one module, and no contract names `workflow_steps.ci`. No docs change either: `docs/repository-setup/github.md` stays true.

## Approach (KISS)

- Move the source with one `mcp__mcp-tools-py__move_symbol` call, then do the epic's fix-up.
- Remove unused imports with `mcp__mcp-tools-py__run_ruff_fix(select=["F401"])`. Ruff passes on `main`, so every finding comes from the move.
- Update patch targets with one `edit_file(..., replace_all=True)` per file. Confirm with one search that none are left.
- Split the tests with `move_symbol` on whole test classes. Move whole classes by hand only if the dry run comes out messy.

## Files

### Created
- `src/mcp_coder/workflow_steps/ci_polling.py`
- `tests/workflow_steps/test_ci_polling.py`
- `tests/workflow_steps/test_ci_polling_budgets.py`

### Modified (step 1)
- `src/mcp_coder/workflow_steps/ci.py`: polling code removed; imports `_short_sha`, `_poll_for_ci_completion`, `_wait_for_new_ci_run` from `.ci_polling`
- `src/mcp_coder/workflow_steps/merge.py`: import path only
- `src/mcp_coder/workflows/create_pr/post_creation.py`: import path only
- `tests/workflow_steps/test_ci.py`: `time.sleep` targets, 5 × `logger=`, and the import of `_poll_for_ci_completion`
- `tests/workflow_steps/test_ci_errors.py`: imports, 6 × `time.sleep`, the module name in the first docstring line
- `tests/workflow_steps/test_ci_check_and_fix.py`: 6 × `time.sleep`
- `tests/workflow_steps/test_ci_log_levels.py`: `_LOGGER`, 1 × `time.sleep`, maybe a `move_symbol` call-site rewrite
- `tests/workflow_steps/test_phase_lines_commit_ci.py`: 2 × `time.sleep`, maybe a `move_symbol` call-site rewrite
- `tests/workflows/implement/test_output_lines.py`: `_short_sha` import, 1 × `time.sleep`
- `tests/workflows/review/test_core_flush_ci.py`: `setattr(ci_polling, "time", …)` plus the `ci_polling` import
- `tests/ci_fix_drive.py`: 1 × `time.sleep`

### Modified (step 2)
- `tests/workflow_steps/test_ci.py`: the four polling test classes move out; unused imports go

### Not modified
`.importlinter`, `tach.toml`, `vulture_whitelist.py`, `.large-files-allowlist`, docs.

## Steps
1. `step_1.md`: move the polling source to `ci_polling.py` and retarget every patch target and logger name (one commit).
2. `step_2.md`: split the polling test classes out of `test_ci.py` (one commit).

## Acceptance criteria (from the issue)
- `check_file_size(max_lines=650)` passes for `ci.py`, `ci_polling.py`, `test_ci.py`, `test_ci_polling.py`, `test_ci_polling_budgets.py`.
- The compact diff shows only moves, imports and allowed edits.
- No test is lost: the moved classes have the same test count, and markers are kept.
- No `workflow_steps.ci.time` patch target is left, and `ci.py` has no `import time`.
- mypy, ruff, pytest (unit), pylint, vulture, lint-imports and tach pass.
