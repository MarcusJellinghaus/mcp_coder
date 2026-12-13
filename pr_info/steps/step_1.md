# Step 1 — `ready to merge` constant and the status-99f Next Action

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/core/assess/next_action.py`
- `tests/hub/core/assess/next_action_rows.py` (add the `S99F` label constant)
- `tests/hub/core/assess/test_next_action_status.py`
- `tests/hub/test_real_data_probe.py`
- `docs/hub/data-model.md` (the `next_action` order text in the RowView table, §4.10)

## WHAT

```python
READY_TO_MERGE = "ready to merge"
"""Next action of a row whose PR is merge-ready (status-10 and status-99f)."""

MERGE_FAILED_ID = "merge_failed"
"""``internal_id`` of the ``status-99f`` label."""

MERGE_FAILED_READY_WHY = "last merge failed; the PR is merge-ready now"

def _merge_failed_action(cell: PrCell | None, draft: RowDraft) -> str | None:
    """Return ``READY_TO_MERGE`` for a status-99f row whose PR is merge-ready.

    Returns:
        ``None`` when the PR is not merge-ready, so ``_action`` falls through.
    """
```

## HOW

- `_pr_created_action` returns `READY_TO_MERGE` instead of the literal.
- `_merge_failed_action` sits next to `_pr_created_action`.
- In `_action`, call it right after the status-10 (`PR_CREATED_ID`) branch: after the `held` check (a held row keeps `on hold: …`; a live session text wins earlier), before the merged / bot / launch / assignment texts.
- Module docstring: add a line for `status-99f` → `ready to merge` when the PR is merge-ready.
- Attention is not touched; the label's `dark_red` stays.

## ALGORITHM

```
if status is merge_failed:
    found = draft.cells.get(PR_CELL.name)
    text = _merge_failed_action(found if PrCell else None, draft)
    if text is not None: return text
# _merge_failed_action: if cell is None or not cell.merge_ready -> None
#                       else draft.why.append(MERGE_FAILED_READY_WHY); return READY_TO_MERGE
```

## DATA

- `RowView.next_action == "ready to merge"`, `why` contains `MERGE_FAILED_READY_WHY`, `attention is Attention.DARK_RED`.

## Tests (write first)

In `test_next_action_status.py` (import `READY_TO_MERGE`, `MERGE_FAILED_READY_WHY`; add `S99F = "status-99f:merge-failed"` to `next_action_rows.py`):

- `test_status_10_merge_ready` asserts `READY_TO_MERGE` (constant, not the literal).
- `test_merge_failed_merge_ready`: `_row(_facts((S99F,), pr=PR_GREEN))` → `READY_TO_MERGE`, why-line present, attention `DARK_RED`.
- `test_merge_failed_not_merge_ready_falls_through`: `pr=CONFLICT` (or `None`) → next action is not `READY_TO_MERGE`, no 99f why-line.
- `test_held_merge_failed_keeps_hold_text`: labels `(S99F, "wait")`, `pr=PR_GREEN` → `on hold: label wait`.
- `test_merge_failed_with_one_live_session_keeps_session_text`: `sessions=_sessions(_part())` → `continue in VS Code`.

In `tests/hub/test_real_data_probe.py`: `ALLOWED_NEXT_ACTIONS["create"]` gets `"ready to merge"` (a 99f row has kind `create`).
