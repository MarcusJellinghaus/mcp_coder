# Step 6 — Issues without a status label

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_6.md`) only. Write the tests first, then the code. One
commit. `_action` must not gain a branch: fold the new text into the
existing `fix status labels` branch via `_label_problem`.

## WHERE
- `src/mcp_coder/hub/core/rows/basic.py`
- `src/mcp_coder/hub/core/assess/status.py`
- `src/mcp_coder/hub/core/assess/next_action.py`
- `src/mcp_coder/hub/core/columns/basic.py`
- `src/mcp_coder/hub/ui/legend.py`
- Tests: `tests/hub/core/rows/test_basic.py`, `tests/hub/core/assess/test_status.py`,
  `tests/hub/core/assess/test_next_action_status.py`,
  `tests/hub/core/assess/test_next_action_turn.py`,
  `tests/hub/core/columns/test_basic.py`, `tests/hub/ui/test_legend.py`

## WHAT
```python
# rows/basic.py — is_active_status: no status label is active
if not labels:
    return True

# status.py
NO_STATUS_REASON = "no status label"
"""Attention reason of an open issue without any status label (yellow)."""
# Must not start with TWO_LABELS_REASON / UNKNOWN_LABEL_REASON.

# next_action.py
NO_STATUS_ACTION = "no status label — add status-01"

def _label_problem(draft: RowDraft) -> Next | None:
    """``fix status labels`` or ``NO_STATUS_ACTION`` (both 👤); else None."""

# columns/basic.py
NO_STATUS = "—"
"""Status cell text of an issue without a status label."""
```

## ALGORITHM
```
# StatusContributor.contribute, after _resolve_status (not for ignore_status):
if (not draft.context and issue["state"] == "open" and not draft.status_labels):
    draft.raise_attention(Attention.YELLOW, NO_STATUS_REASON)
# _label_problem:
if draft.status is None and draft.status_labels: return ("fix status labels", TURN_ME)
if NO_STATUS_REASON in draft.attention_reasons: return (NO_STATUS_ACTION, TURN_ME)
return None
# _action: replace the "fix status labels" branch with
#   if (problem := _label_problem(draft)) is not None: return problem
# _status_text: after the status / ignored checks
#   if NO_STATUS_REASON in row.attention_reasons: return NO_STATUS
```
`ui/legend.py` `LEVEL_EXAMPLES[Attention.YELLOW]`: add `no status label`
(the "session folder missing" example is removed in step 9).

## Tests
- `rows/test_basic.py`: `is_active_status([])` is True; an open issue without
  labels is picked by `select_active`; an open `Epic` issue without a status
  label and not assigned to me is not picked.
- `test_status.py`: an open, active-selected issue without labels → YELLOW,
  reason `no status label`; a context row → no reason; a closed issue → no
  reason; an `ignore_status` issue → no reason.
- `test_next_action_status.py`: next action `no status label — add status-01`,
  attention YELLOW; it wins over a hold (`wait` label).
- `test_next_action_turn.py`: that text → 👤.
- `columns/test_basic.py`: Status cell `—` for that row; `?` still for 2+
  labels; `""` for a PR row.
- `ui/test_legend.py` `test_legend_text`: `no status label` is in the HTML.
