# Step 2 — Shared phases in `workflow_steps/commit.py` and `workflow_steps/ci.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (phase catalogue, wrapping rule) and implement
> `pr_info/steps/step_2.md`. Tests first, then the wraps. Use `log_phase` from
> step 1 (`mcp_coder.workflow_utils.phase_log`). Use the MCP tools only. Run
> mypy, ruff, the targeted pytest for `tests/workflow_steps/` (unit filter from
> CLAUDE.md), `check_file_size` and the formatter. This step is one commit.

## WHERE

- `src/mcp_coder/workflow_steps/commit.py`
- `src/mcp_coder/workflow_steps/ci.py` (726 lines; must stay ≤ 750)
- New: `tests/workflow_steps/test_phase_lines_commit_ci.py`

## WHAT / HOW

`commit.py` — decorators (status from exceptions only):

```python
@log_phase("formatter_config")
def check_formatter_config(project_dir: Path, warn_legacy_key: bool = False) -> str | None: ...
@log_phase("formatter")
def run_formatters(project_dir: Path) -> bool: ...
@log_phase("commit")
def commit_changes(project_dir: Path, provider: str = "claude", *, ...) -> bool: ...
@log_phase("push")
def push_changes(project_dir: Path, force_with_lease: bool = False, *, raise_on_rejected: bool = False) -> bool: ...
```

`format_best_effort` is **not** wrapped (it calls `run_formatters`, which is).

`ci.py`:

```python
@log_phase("ci_wait")
def _poll_for_ci_completion(...) -> tuple[CIStatusData | None, bool]: ...
```

In `check_and_fix_ci`, wrap the whole body of the fix loop:

```python
for fix_attempt in range(max_fix_attempts):
    with log_phase("ci_fix", step=fix_attempt + 1):
        ...  # existing body unchanged, re-indented (returns/continue stay)
```

No `phase.fail()` anywhere in this step (shared-helper phases are `ok` unless
they raise). `_poll_for_ci_completion` is imported by name in `merge.py`; the
decorator applies there automatically.

## ALGORITHM

None beyond the decorators and the one `with` block.

## DATA

Unchanged return values and exceptions of every wrapped function.

## Tests (`tests/workflow_steps/test_phase_lines_commit_ci.py`) — write first

Use the `phase_lines` fixture. Run the **real** functions; mock only their
externals, reusing the patterns of `test_commit.py`, `test_commit_push_rejected.py`,
`test_ci_check_and_fix.py` and `test_ci_fix_loop.py`.

1. `commit_changes` with `commit_all_changes`, `get_working_tree_status`
   (dirty) and `generate_commit_message_with_llm` patched in
   `mcp_coder.workflow_steps.commit` → exactly one `commit` start and end, `ok`.
2. `commit_changes` returning False (commit result `success=False`) → `ok`.
3. `push_changes(..., raise_on_rejected=True)` with a rejected `git_push`
   result → `PushRejectedError` raised, `push` end `status=error`.
4. `run_formatters` with formatting disabled (patch `get_format_code`) → one
   `formatter` pair; `format_best_effort` → still exactly one `formatter` pair.
5. `check_formatter_config` → one `formatter_config` pair.
6. `_poll_for_ci_completion` with a mock manager returning a completed
   successful run → one `ci_wait` pair, `ok`.
7. `check_and_fix_ci(max_fix_attempts=2)` with `CIResultsManager`,
   `prepare_llm_environment` and `_run_ci_analysis_and_fix` (→ `(True, None)`)
   patched and a failing first poll from the mock manager → `ci_fix` pairs with
   `step=1` and `step=2`, exactly one `ci_wait` pair (the initial poll).
8. `check_and_fix_ci` where CI passes on the first poll → one `ci_wait`, no
   `ci_fix`.

## Checks

mypy, ruff, pytest `tests/workflow_steps/` (unit filter), `check_file_size`
(`ci.py` ≤ 750), formatter.
