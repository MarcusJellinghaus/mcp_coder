# Step 1: Split `task_processing._run_task` to C901 ≤ 15

See `pr_info/steps/summary.md` for the overall design. This step is independent of the
runtime conversion: a pure **extract function, behaviour unchanged** refactoring.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Split `_run_task` in `src/mcp_coder/workflows/implement/task_processing.py` into private
> helpers in the same module so that every function is at ruff C901 ≤ 15, and remove the
> `noqa: C901` comment from `_run_task`. Behaviour, log lines, return values and the module-level
> names that tests patch (`prompt_llm`, `get_prompt`, `store_session`, `get_full_status`,
> `check_and_fix`, `run_formatters`, `commit_changes`, `push_changes`, `_count_incomplete_tasks`,
> `read_and_clear_blocked`, `llm_permissions`, `resolve_prompt_slots`, ...) stay unchanged.
> First check that the existing tests in `tests/workflows/implement/test_task_processing*.py`
> and `test_task_progress_gate.py` cover each branch of `_run_task`; add tests for uncovered
> branches against the unchanged code first, then refactor. Existing tests must pass unchanged.

## WHERE

- `src/mcp_coder/workflows/implement/task_processing.py`
- Tests: `tests/workflows/implement/test_task_processing*.py`, `test_task_progress_gate.py`
  (only new tests for uncovered branches; no edits to existing tests)

## WHAT

`_run_task` keeps its signature (keyword-only args, `pylint: disable=too-many-arguments`) and
becomes a short sequence of calls. Extract only as many helpers as needed, e.g.:

```python
def _load_prompt(project_dir: Path, provider: str) -> tuple[str, <bash grants type>] | None:
    """Least-privilege bash grants and the filled prompt template; None (logged) on error."""

def _call_llm(project_dir: Path, provider: str, *, prompt: str, env_vars: dict[str, str],
              mcp_config: str | None, settings_file: str | None, bash_grants: ...,
              step_num: int, next_task: str) -> tuple[str | None, str, str | None]:
    """One LLM turn incl. store_session; returns (llm_error, llm_detail, blocked marker).
    read_and_clear_blocked stays in the `finally`."""

def _llm_outcome(llm_error: str | None, llm_detail: str, blocked: str | None) -> TaskOutcome | None:
    """auth / timeout / mcp_unavailable / blocked / error outcome, else None."""

def _check_outcome(project_dir: Path, provider: str, *, step_num: int, env_vars: dict[str, str],
                   mcp_config: str | None, settings_file: str | None) -> TaskOutcome | None:
    """implement_task check_and_fix + marker safety net; failure outcome (checks_failed=True) or None."""

def _commit_and_gate(project_dir: Path, provider: str, *, mcp_config: str | None,
                     settings_file: str | None, commit_label: str, next_task: str,
                     tasks_before: int) -> TaskOutcome:
    """Format, commit, push, then the progress gate."""
```

Exact helper boundaries are up to the implementer, provided each function is ≤ 15 and the
order of operations is unchanged.

## HOW

- Same module, private names; no new imports; no public signature changes.
- The prompt text (template + task line + retry reminder) is built exactly as today.
- The `blocked` read must still happen in a `finally` around the LLM call, and the branch on
  `llm_error` / `blocked` must still come **before** the files-changed check.

## ALGORITHM (`_run_task` after the split)

```
loaded = _load_prompt(...);            if loaded is None: return TaskOutcome(False, "error")
llm_error, detail, blocked = _call_llm(...)
outcome = _llm_outcome(llm_error, detail, blocked);   if outcome: return outcome
if no file changes (or status read fails): return no_changes / error outcome as today
outcome = _check_outcome(...);         if outcome: return outcome
return _commit_and_gate(...)
```

## DATA

Unchanged: `TaskOutcome(success, reason, detail="", checks_failed=False)`.

## Done when

- `_run_task` and its new helpers are at C901 ≤ 15; the `noqa: C901` on `_run_task` is gone.
- All existing implement tests pass unchanged.
- If a branch cannot be extracted without changing behaviour, write one line to
  `pr_info/.blocked.txt` naming the branch and stop.
