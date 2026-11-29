# Step 7: `implement` — label helper and start lines

## LLM prompt

Read `pr_info/steps/summary.md` (sections "Start lines are the stage index" and
"One source per label"), then implement `pr_info/steps/step_7.md`. Tests first
(`tests/section_pattern.py` helper and
`tests/workflows/implement/test_output_lines.py`), then the code. Run the
checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/implement/constants.py` — `implement_label`
- `src/mcp_coder/workflows/implement/task_processing.py`
- `src/mcp_coder/workflows/implement/task_tracker_prep.py`
- `src/mcp_coder/workflows/implement/finalisation.py`
- `src/mcp_coder/workflows/implement/core.py`
- New: `tests/section_pattern.py`, `tests/workflows/implement/test_output_lines.py`

## WHAT

```python
# constants.py
IMPLEMENT_LABEL = "Implement"

def implement_label(step: tuple[int, int] | None = None) -> str:
    """Stage label of an implement commit or start line.

    Returns ``"Implement step <n>/<total>"`` for a step, else ``"Implement"``.
    """

# tests/section_pattern.py
SECTION_PATTERN = re.compile(
    r"(^| - OUTPUT - )(Implement( step \d+/\d+)?|(Plan|Code) review( \d+)? round \d+"
    r"|Plan creation( step \d+/\d+)?|PR creation( step \d+/\d+)?): "
)
```

## HOW

- `task_processing.process_single_task`:
  - `commit_label = implement_label(step[:2] if step else None)` (replaces the
    inline f-string).
  - Step start line, **only when `attempt == 1`**, after `next_task` is chosen
    and before the prompt is built:
    `logger.log(OUTPUT, "%s: %s", commit_label, step[2] if step else next_task)`.
  - `Found next task: …` (INFO) is logged only when it does not repeat the
    start line: `if step or attempt > 1`.
- `task_tracker_prep.prepare_task_tracker`: after the `POPULATED` return and
  the `MISSING` raise (so on both the repair and the populate paths):
  `logger.log(OUTPUT, "%s: task tracker preparation", implement_label())`.
  The commit message becomes `f"{implement_label()}: add steps to task tracker"`.
- `finalisation.run_finalisation`: after the open-tasks check, replace
  `Found incomplete tasks - calling LLM to finalise...` with
  `logger.log(OUTPUT, "%s: finalisation", implement_label())`.
- `core.run_implement_workflow`:
  - replace `Running final checks after all tasks...` with
    `logger.log(OUTPUT, "%s: final checks", implement_label())`;
  - remove `Checking CI pipeline status...`; inside `if current_branch:` log
    `logger.log(OUTPUT, "%s: CI check", implement_label())` before
    `check_and_fix_ci`.
- Import `OUTPUT` from `mcp_coder.utils.log_utils` where needed.

## ALGORITHM

```
step = tracker step (n, total, title) or None
label = implement_label(step[:2] if step else None)
if attempt == 1: log OUTPUT f"{label}: {title or next_task}"
if step or attempt > 1: log INFO f"Found next task: {next_task}"
... commit_changes(label=label)
```

## DATA

`implement_label((3, 15))` → `"Implement step 3/15"`; `implement_label()` → `"Implement"`.

## Tests (`tests/workflows/implement/test_output_lines.py`)

Reuse the mocking style of `tests/workflows/implement/test_task_processing_*.py`.

- `implement_label` both forms.
- `process_single_task` with step `(2, 15, "Title")`, attempt 1 → OUTPUT
  `Implement step 2/15: Title`; it matches `SECTION_PATTERN`.
- With step `None` → OUTPUT `Implement: <task name>`; no INFO `Found next task`
  on attempt 1.
- `process_task_with_retry` with two `no_changes` attempts then success → the
  start line is logged once.
- `prepare_task_tracker`: start line on the populate path; none when the
  tracker is already populated; commit message still
  `Implement: add steps to task tracker`.
- `run_finalisation` with open tasks → `Implement: finalisation`; with none →
  no such line.
- Commit line (`Changes committed successfully: <hash> - Implement step 2/15: …`
  logged by `commit_changes`) does not match `SECTION_PATTERN` (test the
  pattern on that literal string).
