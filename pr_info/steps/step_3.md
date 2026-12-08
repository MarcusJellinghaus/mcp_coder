# Step 3 — Finish core `finish_merge_outcome` → `(rc, label_written)`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`
> exactly. TDD: add the finish-core tests to
> `tests/workflow_steps/test_merge_finish.py` first, then the code. Existing
> tests in that file stay unchanged and green. Run format, pylint, mypy, pytest
> (fast marker set, `-n auto`); commit once when all pass.

## WHERE

- Modify: `src/mcp_coder/workflow_steps/merge.py`
- Extend: `tests/workflow_steps/test_merge_finish.py`

## WHAT

```python
def finish_merge_outcome(
    target: Target,
    outcome: MergeOutcome,
    *,
    from_label_id: str,
    issue_number: int | None,
    update_issue_labels: bool,
    post_issue_comments: bool,
) -> tuple[int, bool]:
    """Write the outcome's label and failure comment; return (rc, label_written)."""

def finish_auto_merge(project_dir: Path, outcome, *, from_label_id, issue_number,
                      update_issue_labels, post_issue_comments) -> int:
    """Unchanged signature and return; delegates to finish_merge_outcome."""
```

Add `finish_merge_outcome` to `__all__`. Import `Target` from
`mcp_coder.workflow_utils.github_target`.

## HOW

Move the body of today's `finish_auto_merge` into `finish_merge_outcome`
unchanged, tracking whether `apply_final_label` returned 0.
`finish_auto_merge` returns `finish_merge_outcome(...)[0]`. Calls to
`apply_final_label`, `build_failure_comment`, `post_issue_comment` keep exactly
their current argument shapes (the existing assertions use `Path("/fake")`).

## ALGORITHM

```
rc, written = 0, False
if update_issue_labels and issue_number is not None:
    rc = apply_final_label(target, from_label_id, outcome.label_id, issue_number)
    written = rc == 0
elif update_issue_labels: warn "Skipping label update: branch not linked"
(comment + "Auto-merge outcome" log line exactly as today)
return rc or (1 if outcome.label_id in _EXIT_1_LABELS else 0), written
```

## DATA

`(rc, label_written)`: `rc` identical to today's `finish_auto_merge` return;
`label_written` True only when the label write succeeded.

## Tests (write first)

- `merged` with label write ok → `(0, True)`; label write fails → `(1, False)`.
- `merge_failed` with label write ok → `(1, True)`.
- `update_issue_labels=False` → `(0, False)` for `merged`, no `apply_final_label` call.
- `issue_number=None` → `label_written` False.
- URL target: `finish_merge_outcome("https://github.com/o/r", MergeOutcome("merge_failed", fields), …)`
  passes the URL unchanged to `apply_final_label`, `build_failure_comment`,
  `post_issue_comment`.
- `finish_auto_merge` still returns an `int` (existing tests cover the rest).
