# Step 6 — `process_single_task` uses the step for label, session and check loop

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Steps 1 (`commit_changes(label=...)`) and 5 (`get_incomplete_tasks_and_step`)
> are already in place; if either is missing, write one line to
> `pr_info/.blocked.txt` and stop. Write the tests first, then the
> implementation. Run pylint, mypy and the fast unit tests (see CLAUDE.md);
> all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/implement/task_processing.py`
- Tests: `tests/workflows/implement/test_task_processing.py`,
  `test_task_processing_blocked.py`, `test_task_processing_branch_name.py`,
  `test_task_processing_checks.py`, `test_task_processing_retry.py`,
  `test_task_processing_bash_grants.py`, `test_task_progress_gate.py`
  (all under `tests/workflows/implement/`)

## WHAT

In `process_single_task`:

```python
incomplete_tasks, step = get_incomplete_tasks_and_step(
    str(project_dir / PR_INFO_DIR), exclude_meta_tasks=True
)
...
step_num = step[0] if step else 1
commit_label = f"Implement step {step[0]}/{step[1]}" if step else "Implement"
...
commit_changes(project_dir, provider, mcp_config=..., settings_file=..., label=commit_label)
```

## HOW

- Replace the `get_incomplete_tasks` call inside the existing
  `try/except TaskTrackerError / except Exception` block, so an unreadable
  tracker still returns `TaskOutcome(False, "error", ...)` with the same detail.
- Delete the `Step (\d+)` regex on `next_task` and the now-unused `import re`.
- `step_num` feeds `store_session(step_name=f"step_{step_num}")` and
  `check_and_fix(project_dir, step_num, ...)` as today. Never 0.
- `_count_incomplete_tasks` (the progress-gate after-count) keeps using
  `get_incomplete_tasks`.
- Import `get_incomplete_tasks_and_step` next to `get_incomplete_tasks`.

## ALGORITHM

```
tasks, step = get_incomplete_tasks_and_step(pr_info, exclude_meta_tasks=True)  # in try
if not tasks: return no_tasks
step_num = step[0] if step else 1
label = f"Implement step {n}/{total}" if step else "Implement"
... LLM, store_session(step_{step_num}), check_and_fix(step_num), commit_changes(label=label)
```

## DATA

`step: tuple[int, int] | None`; `commit_label: str`.

## Tests

- `test_task_processing.py`: replace the `get_incomplete_tasks` mocks with a
  real tracker written to `tmp_path / "pr_info" / "TASK_TRACKER.md"`
  (`### Step N: <title>` headers, plain sub-tasks without "Step N", a
  `## Pull Request` section) and run against `tmp_path`. The autouse
  `_tracker_count_always_decreases` fixture keeps patching the after-count.
  Assert:
  - tracker with step 1 done and step 2 open, three steps → `commit_changes`
    called with `label="Implement step 2/3"`, `store_session`
    `step_name == "step_2"`, `check_and_fix` step argument `2`;
  - tracker with an open sub-task directly under `## Tasks` and no
    `### Step N:` header (no step found) → label `"Implement"`,
    `step_name == "step_1"`, check step `1`;
  - the exact `commit_changes` kwargs now include `label`.
- `test_task_processing_blocked.py`, `..._branch_name.py`, `..._checks.py`,
  `..._retry.py`, `..._bash_grants.py`: patch
  `mcp_coder.workflows.implement.task_processing.get_incomplete_tasks_and_step`
  with `return_value=([task], (1, 1))` (or the step the test asserts, e.g.
  `(3, 3)` where `test_task_processing_checks.py` expects step 3) instead of
  `get_incomplete_tasks`.
- `test_task_progress_gate.py`: the `before` mock patches
  `get_incomplete_tasks_and_step` and returns `(tasks, (2, 3))`;
  `test_one_read_selects_task_and_snapshots_count` asserts it was called once
  with `(str(Path("/test/project") / "pr_info"), exclude_meta_tasks=True)`.
  The missing-tracker, missing-section and other-error tests inject their
  errors through `get_incomplete_tasks_and_step` and keep their expected
  outcomes. `TestReminderSelection._prompt_for` patches the new function.
