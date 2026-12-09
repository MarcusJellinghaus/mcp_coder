# Step 5 — implement workflow phases

## LLM prompt

> Read `pr_info/steps/summary.md` (per-workflow phases, status rules) and
> implement `pr_info/steps/step_5.md`. Tests first, then the wraps. Use the MCP
> tools only. Run mypy, ruff, the targeted pytest for `tests/workflows/implement/`
> (unit filter from CLAUDE.md), `check_file_size` and the formatter. This step
> is one commit.

## WHERE

- `src/mcp_coder/workflows/implement/core.py`
- `src/mcp_coder/workflows/implement/task_processing.py`
- `src/mcp_coder/workflows/implement/finalisation.py`
- New: `tests/workflows/implement/test_phase_lines.py`

## WHAT / HOW

### `core.py` — `prerequisites` and `task_tracker_prep` (`with`)

```python
with log_phase("prerequisites") as phase:
    ok = (
        check_git_clean(project_dir)
        and check_main_branch(project_dir)
        and check_prerequisites(project_dir)
    )
    if not ok:
        phase.fail()
if not ok:
    return 1
```

(Short-circuit keeps today's order and early exit.) Inside `body()`:

```python
with log_phase("task_tracker_prep") as phase:
    try:
        prepare_task_tracker(project_dir, provider, mcp_config, settings_file)
    except TrackerPrepError as exc:
        phase.fail()
        return fail(exc.reason, stage=exc.stage, message=str(exc))
```

The rebase (`_attempt_rebase_and_push`), formatter-config, CI, commit/push,
formatter, check-gate and label phases are already logged by their helpers —
add nothing at those call sites.

### `finalisation.py` — `finalisation` (decorator)

```python
@log_phase("finalisation")
def run_finalisation(...) -> bool: ...
```

Status from exceptions only (`LLMAuthError` → `error`; a False result is
"continuing anyway" in core.py, so `ok` is right).

### `task_processing.py` — `task` (`with`, `step=step_num`)

Split `process_single_task`: everything after the start-line / "Found next
task" logging (from "Step 3: Get implementation prompt template" to the final
`return TaskOutcome(True, "completed")`) moves unchanged into

```python
def _run_task(  # pylint: disable=too-many-arguments
    project_dir: Path, provider: str, *, mcp_config: str | None,
    settings_file: str | None, attempt: int, previous_reason: str | None,
    env_vars: dict[str, str], next_task: str, tasks_before: int,
    step_num: int, commit_label: str,
) -> TaskOutcome:
```

and `process_single_task` ends with:

```python
with log_phase("task", step=step_num) as phase:
    outcome = _run_task(...)
    retried = outcome.reason in ("no_changes", "no_progress") and attempt < MAX_NO_CHANGE_RETRIES
    if not outcome.success and not retried:
        phase.fail()
return outcome
```

A pass that finds no task (`no_tasks`) or cannot read the tracker returns
before the `with` → no `task` line. Keep every name `_run_task` uses
(`prompt_llm`, `check_and_fix`, `commit_changes`, …) as a module global of
`task_processing.py` so existing test patches still apply. Use the real type
of `env_vars` as returned by `prepare_llm_environment`.

## ALGORITHM

```
tracker read → (no task | error) → return without phase
start line; open phase "task" step=step_num
outcome = _run_task(...)
fail phase unless success or (retryable reason and attempts remain)
return outcome
```

## DATA

`TaskOutcome` and all exit codes unchanged.

## Tests (`tests/workflows/implement/test_phase_lines.py`) — write first

Use `phase_lines`; reuse the mocks of `test_task_processing.py` and
`test_core_workflow.py`.

1. `process_single_task` with a completed task (LLM, checks, git patched as in
   `test_task_processing.py`, step 2 in the tracker) → one `task` pair with
   `step=2`, `ok`.
2. Same, `no_changes` on attempt 1 → `task` `ok`; on attempt
   `MAX_NO_CHANGE_RETRIES` → `error`.
3. `blocked` / `error` outcome → `task` `error`.
4. No incomplete task → no `task` line.
5. `run_implement_workflow` with `check_git_clean` patched to False → one
   `prerequisites` pair, `error`, return 1.
6. `run_implement_workflow` with `prepare_task_tracker` raising
   `TrackerPrepError` → `task_tracker_prep` `error`.
7. `run_finalisation` raising `LLMAuthError` (its LLM call patched) →
   `finalisation` `error`, exception propagates.
8. One level only: in test 1, with the real `commit_changes` / `push_changes`
   (their git externals patched instead), exactly one `commit` and one `push`
   pair, both nested inside `task` (by line order).

## Checks

mypy, ruff, pytest `tests/workflows/implement/` (unit filter),
`check_file_size`, formatter.
