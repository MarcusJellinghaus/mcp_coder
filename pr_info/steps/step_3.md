# Step 3 — `vscodeclaude` status row text for `status-11q`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Steps 1 and 2 are done (`ISSUE_YOUR_TURN_ID` exists in
> `workflows/vscodeclaude/types.py`). Give the no-session row of an `11q` issue
> its own action text, tests first. One commit; all checks pass.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/config.py`
- `src/mcp_coder/workflows/vscodeclaude/status.py`
- `tests/workflows/vscodeclaude/test_status_rows.py`
- `tests/workflows/vscodeclaude/test_config.py`
- `tests/workflows/vscodeclaude/test_issues_eligibility.py`

## WHAT

```python
# workflows/vscodeclaude/config.py
def get_status_internal_id(status: str) -> str | None:
    """Return the ``internal_id`` of the workflow label named ``status``; None if unknown."""

# workflows/vscodeclaude/status.py
YOUR_TURN_ACTION = "(your turn: answer or approve on GitHub)"
"""Action of an ``status-11q`` issue without a session; no session starts for it."""
```

## HOW

- `get_status_internal_id` sits next to `get_vscodeclaude_config` and reads the
  labels the same way (`_load_labels_config()`).
- `status.py` imports `get_status_internal_id` from `.config` and
  `ISSUE_YOUR_TURN_ID` from `.types`.

## ALGORITHM

In the eligible-issues loop of `status.py`, the `not is_status_eligible_for_session(status)` branch:
```
elif not is_status_eligible_for_session(status):
    kind = "awaiting_merge"
    action = (YOUR_TURN_ACTION
              if get_status_internal_id(status) == ISSUE_YOUR_TURN_ID
              else "(awaiting merge)")
```
The row kind stays `awaiting_merge`.

## Tests first

- `test_status_rows.py::TestNoSessionRows`: add an eligible issue at
  `status-11q:issue-your-turn` and expect
  `(n, "awaiting_merge", "(your turn: answer or approve on GitHub)")`; the
  `status-10` row still reads `(awaiting merge)`.
- `tests/workflows/vscodeclaude/test_config.py` (mirrors `vscodeclaude/config.py`):
  `get_status_internal_id("status-11q:issue-your-turn") == "issue_your_turn"`,
  unknown name → `None`.
- `tests/workflows/vscodeclaude/test_issues_eligibility.py`:
  `is_status_eligible_for_session("status-11q:issue-your-turn") is False`
  (an issue handed back to the author opens no VS Code session).

## DATA

`StatusRow(kind="awaiting_merge", action=YOUR_TURN_ACTION, ...)` for `11q`;
other rows unchanged.
