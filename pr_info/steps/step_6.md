# Step 6: Tracker scan — step titles and step states

## LLM prompt

Read `pr_info/steps/summary.md` (section "One tracker scan"), then implement
`pr_info/steps/step_6.md`. Tests first
(`tests/workflow_utils/test_task_tracker_scan.py`), then
`workflow_utils/task_tracker.py`. Callers only adapt to the new return shape
here; no log line changes yet. Run the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflow_utils/task_tracker.py`
- `src/mcp_coder/workflows/implement/task_processing.py` (adapt to the 3-tuple)
- New test: `tests/workflow_utils/test_task_tracker_scan.py`
- Existing mocks of `get_incomplete_tasks_and_step` returning `(n, total)`
  (`tests/workflows/implement/test_task_processing_*.py`,
  `test_task_progress_gate.py`, `tests/workflow_utils/test_task_tracker_step.py`)

## WHAT

```python
STEP_HEADER_PATTERN = re.compile(r"^### Step (\d+): (\S.*)")  # group 2 = title

def _scan_steps(content: str) -> list[tuple[int, str, bool]]:
    """(number, cleaned title, done) per ``### Step N:`` header in ## Tasks."""

def _current_step(content: str) -> tuple[int, int, str] | None:
    """(N, total, title) of the first step with an unchecked box, else None."""

def get_incomplete_tasks_and_step(
    folder_path: str = "pr_info", exclude_meta_tasks: bool = False
) -> tuple[list[str], tuple[int, int, str] | None]: ...

def get_step_states(folder_path: str = "pr_info") -> list[tuple[int, str, bool]]:
    """Read the tracker once and return ``_scan_steps`` of it."""
```

## HOW

- `STEP_HEADER_PATTERN` keeps its `.match` semantics for
  `task_tracker_classify.py` (any line it matched before still matches; the
  `\S` after `: ` is now the start of group 2).
- Title: group 2 cleaned with `_clean_task_name` (drops `**`/`*` pairs, links,
  extra whitespace).
- A step is done when no unchecked box follows its header before the next
  header — meta tasks count as boxes (same rule as today's `_current_step`).
  A header with no boxes is done.
- `get_step_states` propagates `TaskTrackerFileNotFoundError` /
  `TaskTrackerSectionNotFoundError`; callers treat it as best-effort.
- `task_processing.process_single_task`: keep behaviour; read
  `step[0]`, `step[1]` as before (the title is used in step 7). mypy must pass
  with the 3-tuple.

## ALGORITHM

```
steps = []
for line in section.split("\n"):
    m = STEP_HEADER_PATTERN.match(line.strip())
    if m: steps.append([int(m[1]), _clean_task_name(m[2]), True]); continue
    is_task, complete = _is_task_line(line)
    if is_task and not complete and steps: steps[-1][2] = False
_current_step: first (n, title) not done -> (n, len(steps), title), else None
```

## DATA

- `_scan_steps` → `[(1, "Setup", True), (2, "parseRule and the gate", False)]`
- `get_incomplete_tasks_and_step` → `(["task a"], (2, 15, "parseRule and the gate"))` or `(tasks, None)`

## Tests (`tests/workflow_utils/test_task_tracker_scan.py`)

- Title cleaned: `### Step 2: **Bold** and *italic* [link](x.md)` → `Bold and italic link`.
- Backticks are kept: `` `parseRule` `` stays.
- Done flags: steps with all `[x]`, with an open meta task, with no boxes.
- `get_incomplete_tasks_and_step` returns the title of the current step; `None`
  when every step is done.
- `get_step_states` on a missing file raises `TaskTrackerFileNotFoundError`.
- Classify still accepts/rejects the same headers (existing
  `task_tracker_classify` tests pass unchanged).

Update all mocks returning `(n, total)` to `(n, total, "title")`.
