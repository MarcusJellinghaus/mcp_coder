# Step 2: Add `definition.py`; move the tables, comment parts and `append_detail`

See `pr_info/steps/summary.md` for the overall design. `core.py` still runs the old path
in this step; it only switches its imports.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Create `src/mcp_coder/workflows/implement/definition.py` with the implement
> `WorkflowDefinition` (`IMPLEMENT`) and its data, modelled on
> `src/mcp_coder/workflows/create_plan/definition.py`. Move `FAILURE_LABELS`, `CATEGORY_DISPLAY`
> and `_comment_parts` (as public `comment_parts`) from `failure_reporting.py` into it, and move
> `append_detail` into `blocked.py`. `failure_reporting._fail` and `core.py` keep working by
> importing from the new places. Write the tests first (`tests/workflows/implement/test_definition.py`),
> moving the table and comment-parts tests out of `test_failure_reporting.py`.
> Behaviour stays unchanged.

## WHERE

- New: `src/mcp_coder/workflows/implement/definition.py`
- Modified: `src/mcp_coder/workflows/implement/blocked.py` (receives `append_detail`),
  `failure_reporting.py` (loses the tables, `_comment_parts`, `append_detail`),
  `check_loop.py`, `task_processing.py`, `core.py` (imports only)
- New: `tests/workflows/implement/test_definition.py`
- Modified: `tests/workflows/implement/test_failure_reporting.py` (drop moved tests, fix imports,
  patch `definition.get_diff_stat` instead of `failure_reporting.get_diff_stat`),
  `tests/workflows/implement/test_core_safety_net.py` (same patch-target change),
  `tests/workflows/implement/test_core_auth.py` (same patch-target change: its
  `patch(f"{_REPORTING}.get_diff_stat")` goes through the `_REPORTING` alias; point it at
  `definition.get_diff_stat`, since `failure_reporting` no longer imports `get_diff_stat`),
  `tests/workflows/implement/test_task_processing_blocked.py` (receives `TestAppendDetail`)

## WHAT

`definition.py`:

```python
FAILURE_LABELS: dict[str, str]          # moved unchanged, comments included
CATEGORY_DISPLAY: dict[str, str]        # moved unchanged; stays public (#1889 may share it)

@dataclass(frozen=True)
class ImplementResult:
    completed: int                      # tasks completed in this run

def success_label(project_dir: Path) -> str:
    """'code_review_bot' when repo flag auto_review_implementation is set, else 'code_review'."""

def comment_parts(reason: str, project_dir: Path) -> tuple[list[CommentField], str]:
    """Today's _comment_parts, unchanged: Category (CATEGORY_DISPLAY, fallback general),
    Progress 'done/total tasks completed' from get_task_counts (None when total is 0 or the
    tracker is unreadable), and the always-present '### Uncommitted Changes' section."""

def failed_parts(run: RunContext, reason: str) -> CommentParts:
    return comment_parts(reason, run.project_dir)

def crashed_parts(run: RunContext) -> CommentParts:
    return comment_parts("general", run.project_dir)

def end_line(result: object, elapsed: float) -> str:
    """'Implement workflow completed successfully! Processed N task(s) in <t>.' when
    completed > 0, else 'No incomplete implementation tasks found - workflow complete in <t>.'"""

IMPLEMENT = WorkflowDefinition(
    display_name="Implementation",
    busy_label_id="implementing",
    failure_labels=FAILURE_LABELS,
    step_texts={
        "final_checks": f"{IMPLEMENT_LABEL}: final checks",
        "ci_check": f"{IMPLEMENT_LABEL}: CI check",
    },
    success_label_id=success_label,
    failed_parts=failed_parts,
    crashed_parts=crashed_parts,
    end_line=end_line,
)
```

`blocked.py`: `append_detail(message: str, detail: str) -> str` moved unchanged.

## HOW

- `definition.py` imports: `get_repo_flag` (`mcp_coder.utils.repo_config`), `format_elapsed_time`,
  `get_diff_stat`, `CommentField` (`workflow_utils.failure_handling`), `get_task_counts`
  (`workflow_utils.task_tracker`), `CommentParts`, `RunContext`, `WorkflowDefinition`
  (`workflow_utils.runtime`), `IMPLEMENT_LABEL`, `PR_INFO_DIR` (`.constants`).
- `end_line` narrows for mypy without an assert:
  `completed = result.completed if isinstance(result, ImplementResult) else 0`.
- `failure_reporting._fail` uses `comment_parts` and `FAILURE_LABELS` from `.definition`;
  `core.build_comment` returns `comment_parts("general", project_dir)`.
- `check_loop.py`, `task_processing.py`, `core.py` import `append_detail` from `.blocked`.
- Use the refactoring tools (`move_symbol`) where they fit, then fix the imports.

## ALGORITHM (`end_line`)

```
completed = result.completed if isinstance(result, ImplementResult) else 0
elapsed_text = format_elapsed_time(elapsed)
if completed > 0: return f"Implement workflow completed successfully! Processed {completed} task(s) in {elapsed_text}."
return f"No incomplete implementation tasks found - workflow complete in {elapsed_text}."
```

## DATA

- `comment_parts` → `([("Category", str), ("Progress", str | None)], section: str)`.
- `IMPLEMENT`: frozen `WorkflowDefinition`.

## Tests (write first) — `test_definition.py`

- Moved from `test_failure_reporting.py`: `TestFailureLabels`, `TestCommentParts`
  (rename `_comment_parts` → `comment_parts`; patch `definition.get_diff_stat`).
- `success_label`: flag set → `code_review_bot`; unset → `code_review` (patch `definition.get_repo_flag`).
- `end_line`: `ImplementResult(1)` with 65 s → `"Implement workflow completed successfully! Processed 1 task(s) in 1m 5s."`;
  `ImplementResult(0)` → `"No incomplete implementation tasks found - workflow complete in 1m 5s."`.
- `failed_parts` / `crashed_parts` call `comment_parts` with the reason / `"general"`.
- `IMPLEMENT`: display name, busy label, `failure_labels is FAILURE_LABELS`, both step texts match
  `SECTION_PATTERN` (`tests/section_pattern.py`).
- `TestAppendDetail` moves to `test_task_processing_blocked.py`, importing from `.blocked`.

## Done when

- The new tests and all existing implement tests pass; behaviour unchanged.
