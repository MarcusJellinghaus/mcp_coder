# Step 5 — Tracker step helper and single-read function

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Write the tests first, then the implementation. Run pylint, mypy,
> lint-imports and the fast unit tests (see CLAUDE.md); all must pass. Produce
> exactly one commit.

## WHERE

- `src/mcp_coder/workflow_utils/task_tracker.py`
- `src/mcp_coder/workflow_utils/task_tracker_classify.py`
- New: `tests/workflow_utils/test_task_tracker_step.py`

## WHAT

`task_tracker.py`:

```python
STEP_HEADER_PATTERN = re.compile(r"^### Step (\d+): \S")

def _current_step(content: str) -> tuple[int, int] | None:
    """Return (N, total) for the first step in ## Tasks with an unchecked box."""

def get_incomplete_tasks_and_step(
    folder_path: str = "pr_info", exclude_meta_tasks: bool = False
) -> tuple[list[str], tuple[int, int] | None]:
    """Return the incomplete tasks and the current step from one tracker read."""
```

`task_tracker_classify.py`: delete the local `STEP_HEADER_PATTERN` and import it:
`from .task_tracker import STEP_HEADER_PATTERN, _clean_task_name, _is_task_line, _normalize_task_name`.
Its `.match()` uses are unaffected by the capture group.

## HOW

- `_current_step` works on `_find_implementation_section(content)` (the
  `## Tasks` section up to `## Pull Request`) and uses `_is_task_line`.
- Meta tasks count as unchecked boxes (that is the implement prompt's rule:
  "find the first Step with unchecked sub-tasks").
- `get_incomplete_tasks_and_step` reads once via `_read_task_tracker` and
  passes the content to `_get_incomplete_tasks` and `_current_step`; errors
  (`TaskTrackerFileNotFoundError`, `TaskTrackerSectionNotFoundError`, OSError)
  propagate unchanged.
- `get_step_progress` is not used or changed.

## ALGORITHM

```
step = current = None; total = 0
for line in section.split("\n"):
    if m := STEP_HEADER_PATTERN.match(line.strip()): total += 1; step = int(m[1]); continue
    is_task, done = _is_task_line(line)
    if is_task and not done and step is not None and current is None: current = step
return (current, total) if current is not None else None
```

## DATA

`(n, total)` tuple of ints, or `None` when no step section has an unchecked box.

## Tests (`tests/workflow_utils/test_task_tracker_step.py`)

Real tracker content (`## Tasks`, `### Step N: <title>`, plain sub-tasks,
`## Pull Request`):
- Step 1 all `[x]`, step 2 has `[ ]` → `(2, 3)` for a three-step tracker.
- Step 1's only open box is a meta task (`Prepare git commit message for Step 1`)
  → `(1, total)`.
- All step boxes checked (only PR tasks open) → `None`.
- `## Tasks` without `### Step N:` headers → `None`.
- `get_incomplete_tasks_and_step(dir, exclude_meta_tasks=True)` on a file in
  `tmp_path` returns the same list as `get_incomplete_tasks(dir, exclude_meta_tasks=True)`
  plus the step tuple; missing file raises `TaskTrackerFileNotFoundError`;
  missing section raises `TaskTrackerSectionNotFoundError`.
- Existing `tests/workflow_utils/test_task_tracker_classify.py` stays green.
