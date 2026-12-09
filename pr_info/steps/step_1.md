# Step 1 — `_format_failure_keys` → `rebase_checks.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (conventions apply), then implement this step
> (`pr_info/steps/step_1.md`). Pure move: change nothing inside moved code. Produce exactly one
> commit.

## WHERE

- `src/mcp_coder/workflows/rebase.py` — source of the move
- `src/mcp_coder/workflows/rebase_checks.py` — destination (existing)
- `tests/workflows/rebase/test_llm_steps.py` — source of `TestFormatFailureKeys`
- `tests/workflows/rebase/test_checks.py` — destination of `TestFormatFailureKeys`

## WHAT

Moved unchanged:

```python
def _format_failure_keys(keys: set[FailureKey]) -> str: ...   # rebase.py -> rebase_checks.py
class TestFormatFailureKeys: ...                               # 3 tests, test_llm_steps.py -> test_checks.py
```

## HOW

1. **Tests first:** cut `TestFormatFailureKeys` from `test_llm_steps.py` and append it to
   `test_checks.py`. In `test_checks.py` import `_format_failure_keys` and `FailureKey` from
   `mcp_coder.workflows.rebase_checks` (extend the existing `from mcp_coder.workflows.rebase_checks import ...`).
   Remove `_format_failure_keys` and, if now unused, `FailureKey` from `test_llm_steps.py`'s imports.
2. **Source:** `move_symbol(source_file="src/mcp_coder/workflows/rebase.py",
   symbol_names=["_format_failure_keys"], dest_file="src/mcp_coder/workflows/rebase_checks.py",
   dry_run=True)`, review, then run without `dry_run`.
   - Place `_format_failure_keys` after the `FixTexts` alias in `rebase_checks.py` (it needs `FailureKey`).
     No import of `FailureKey` from anywhere — it is defined in that module.
   - `rebase.py` must use `from mcp_coder.workflows.rebase_checks import (CheckRunError, _format_failure_keys, _run_all_checks)`
     and call `_format_failure_keys(...)` unqualified.
   - `FailureKey` is no longer used in `rebase.py` → drop it from that import (ruff F401 confirms).
3. `rebase_checks.py`'s module docstring stays as is.

## ALGORITHM

None — pure move.

## DATA

Unchanged: `_format_failure_keys` returns the sorted, newline-joined keys (`""` for an empty set).

## Checks / commit

- `run_format_code`, `run_ruff_check`, `run_mypy_check`.
- pytest, unit filter from CLAUDE.md, `extra_args=["tests/workflows/rebase"]`; then
  `markers=["git_integration"]`, same path.
- If `move_symbol` fails or the result cannot be fixed with import edits only: write one line to
  `pr_info/.blocked.txt` and stop.
- Commit: `refactor(rebase): move _format_failure_keys to rebase_checks (#1690)`.
