# Step 2 — pre-rebase guards → `rebase_guards.py` (new)

## LLM prompt

> Read `pr_info/steps/summary.md` (conventions apply), then implement this step
> (`pr_info/steps/step_2.md`). Pure move: change nothing inside moved code. Produce exactly one
> commit.

## WHERE

- `src/mcp_coder/workflows/rebase.py` — source
- `src/mcp_coder/workflows/rebase_guards.py` — **new**
- `tests/workflows/rebase/test_guards.py` — module-object switch
- `tests/workflows/rebase/test_workflow.py` — patch retargets + two added patches
- `tests/workflows/rebase/conftest.py` — imports

## WHAT

Moved unchanged, in **one** `move_symbol` call:

```python
_STANDARD_BASES = {"main", "master"}
def _preflight(project_dir: Path) -> str | None: ...
def _resolve_base_branch(project_dir: Path, base_branch_arg: str | None) -> tuple[str | None, str | None]: ...
def _check_pr_info_absent_on_base(project_dir: Path, base_branch: str) -> str | None: ...
```

## HOW

### Tests first

1. `test_guards.py`
   - Replace `from mcp_coder.workflows import rebase as rebase_module` with
     `from mcp_coder.workflows import rebase_guards as guards_module`; rename **every** `rebase_module`
     use in the file to `guards_module`. (Every `monkeypatch.setattr` there targets a collaborator of
     a guard; `get_working_tree_status` / `is_rebase_in_progress` still exist on `rebase.py`, so a missed
     rename would pass silently.)
   - Import `_check_pr_info_absent_on_base`, `_preflight`, `_resolve_base_branch` from
     `mcp_coder.workflows.rebase_guards`.
   - Module docstring: `workflows/rebase.py` → `workflows/rebase_guards.py` (name only).
2. `test_workflow.py`
   - Add `from mcp_coder.workflows import rebase_guards as guards_module`.
   - `test_formatter_config_error_returns_2_without_llm`: keep the `_preflight` → `_REAL_PREFLIGHT`
     patch on `rebase_module`; point the `get_current_branch_name`, `get_remote_url` and
     `check_formatter_config` patches at `guards_module`; add
     `monkeypatch.setattr(guards_module, "get_working_tree_status", patched.status)` and
     `monkeypatch.setattr(guards_module, "is_rebase_in_progress", patched.mid_rebase)`.
   - `test_pr_info_listing_failure_returns_2`: point the `list_tree` patch at `guards_module`
     (the `_check_pr_info_absent_on_base` → `_REAL_PR_INFO_GUARD` patch stays on `rebase_module`).
3. `conftest.py`: import `_check_pr_info_absent_on_base` and `_preflight` from
   `mcp_coder.workflows.rebase_guards`; `RebaseRunResult`, `_rebase_success_shape`,
   `run_rebase_workflow` stay imported from `rebase`. (mypy strict rejects re-imported names:
   "does not explicitly export attribute".) Check whether `move_symbol` already did this.

### Source

4. `move_symbol(source_file="src/mcp_coder/workflows/rebase.py", symbol_names=["_STANDARD_BASES",
   "_preflight", "_resolve_base_branch", "_check_pr_info_absent_on_base"],
   dest_file="src/mcp_coder/workflows/rebase_guards.py", dry_run=True)`, review, then run.
5. Fix-up:
   - `rebase.py`: `from mcp_coder.workflows.rebase_guards import (_check_pr_info_absent_on_base, _preflight, _resolve_base_branch)`;
     call sites unqualified (the `patched` fixture replaces these names on `rebase.py`).
   - `rebase_guards.py`: module docstring (one line, e.g. "Pre-rebase guards for the
     ``mcp-coder rebase`` workflow."); absolute imports of exactly what the four symbols use
     (`Path`, `BaseBranchSource`, `get_current_branch_name`, `get_remote_url`,
     `get_working_tree_status`, `is_rebase_in_progress`, `list_tree`,
     `detect_base_branch_with_source`, `check_formatter_config`); **no** logger, no import from `rebase`.
   - Section comments in `rebase.py` (`# --- Check baseline / comparison: ... ---`,
     `# --- LLM steps ---`) stay in `rebase.py` unchanged; if `move_symbol` carried one along, put it back.
   - Delete imports in `rebase.py` that ruff reports unused (F401). `get_working_tree_status` and
     `is_rebase_in_progress` must remain (used by `_is_clean` / `_rebase_in_progress_or_none`).

## ALGORITHM

None — pure move.

## DATA

Unchanged: `_preflight` → `None` or error text; `_resolve_base_branch` → `(base, None)` or
`(None, error)`; `_check_pr_info_absent_on_base` → `None` or error text.

## Checks / commit

- `run_format_code`, `run_ruff_check`, `run_mypy_check`.
- pytest, unit filter, `extra_args=["tests/workflows/rebase"]`; then `markers=["git_integration"]`
  (most of `test_guards.py` is `git_integration`).
- If a guard test cannot pass with import / patch-target edits only: write one line to
  `pr_info/.blocked.txt` and stop.
- Commit: `refactor(rebase): move pre-rebase guards to rebase_guards (#1690)`.
