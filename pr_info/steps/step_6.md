# Step 6 — merge failure report: `log_failure_banner` + banner in `finish_auto_merge`

## LLM prompt

> Read `pr_info/steps/summary.md` (design section 3) and this file, `pr_info/steps/step_6.md`.
> Steps 1–5 are done. Implement step 6 only: split a banner-only function out of
> `handle_workflow_failure` and log it from `finish_auto_merge` for the two exit-1 outcomes, before the
> label write. Tests first (TDD), then code. Run mypy, ruff and the targeted unit tests below, format,
> commit once.

## WHERE

- `src/mcp_coder/workflow_utils/failure_handling.py` — new `log_failure_banner`, used by `handle_workflow_failure`
- `src/mcp_coder/workflow_steps/merge_finish.py` — `finish_auto_merge` only (not `finish_merge_outcome`: the hub calls it too)
- `tests/workflow_utils/test_failure_handling.py`
- `tests/workflow_steps/test_merge_finish.py`

## WHAT

```python
# failure_handling.py
def log_failure_banner(failure: WorkflowFailure) -> None:
    """Log the shared WORKFLOW FAILED banner (ERROR): Category, Stage, Error."""
```

Not decorated with `log_phase` (it only logs). `handle_workflow_failure` replaces its inline step "1. Log
failure banner" with `log_failure_banner(failure)`; everything else unchanged.

## HOW

`merge_finish.py`: import `WorkflowFailure, log_failure_banner` from
`mcp_coder.workflow_utils.failure_handling` (layer already allowed). Reuse `_EXIT_1_LABELS`.

## ALGORITHM

```
# finish_auto_merge, first lines:
if outcome.label_id in _EXIT_1_LABELS:
    fields = dict(outcome.comment_fields)
    log_failure_banner(WorkflowFailure(
        category=outcome.label_id,
        stage=fields.get("Stage") or "Auto-merge",
        message=fields.get("Error") or fields.get("Reason") or outcome.label_id))
return finish_merge_outcome(...)[0]   # unchanged: label write, comment, "Auto-merge outcome:" line
```

## DATA

Banner (ERROR lines): `====…` / `WORKFLOW FAILED` / `Category: pr_merge_conflict` /
`Stage: Auto-merge rebase` / `Error: rebase stopped on conflicts` / `====…`.
For `merge_failed` the Error is the comment's `Error` field (e.g. the merge refusal `result["message"]`).
The banner fires regardless of `update_issue_labels` / `issue_number`. Return value unchanged.
Update `finish_auto_merge`'s docstring: it logs the failure banner for `pr_merge_conflict` / `merge_failed`.

## Tests (write first)

`tests/workflow_utils/test_failure_handling.py`:
- `log_failure_banner(WorkflowFailure("c", "s", "m"))` logs exactly the six ERROR lines in order.
- Existing `handle_workflow_failure` banner tests still pass.

`tests/workflow_steps/test_merge_finish.py`:
- Fixture `mocks`: add `patch(f"{_MOD}.log_failure_banner", parent.log_failure_banner)` and a
  `log_failure_banner` attribute on `_Mocks`.
- `pr_merge_conflict` and `merge_failed` → `log_failure_banner` called once; `merged`, `pr_created`,
  `failing_ci` → not called.
- Order: in `parent.mock_calls`, `log_failure_banner` comes before `apply_final_label`
  (extend or add next to `test_label_applied_before_comment`).
- Contents: `MergeOutcome("pr_merge_conflict", (("Stage", "Auto-merge rebase"), ("Reason", "rebase stopped on conflicts")))`
  → failure `category == "pr_merge_conflict"`, `stage == "Auto-merge rebase"`,
  `message == "rebase stopped on conflicts"`; `MergeOutcome("merge_failed", _FIELDS)` → `message == "refused"`,
  `stage == "Auto-merge"`; `MergeOutcome("merge_failed")` (no fields) → `stage == "Auto-merge"`,
  `message == "merge_failed"`.
- Banner also fires with `update_issue_labels=False` and with `issue_number=None`.
- `finish_merge_outcome(...)` with a `merge_failed` outcome → `log_failure_banner` not called.

## Checks

Unit filter from the summary; test paths `tests/workflow_utils/test_failure_handling.py`,
`tests/workflow_steps/test_merge_finish.py`, `tests/workflows/fix_ci`, `tests/workflows/fix_conflict`,
`tests/workflows/create_pr`. Then mypy, ruff, format, commit.
