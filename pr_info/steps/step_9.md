# Step 9 — Folder gone

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_9.md`) only. Write the tests first, then the code. One
commit. `_session_action` sits at the C901 limit (15) and must gain no `if`:
its existing `if a.git_status == "Missing":` branch calls the new helper
`_folder_gone_action`, which holds the `not on` and the eligible checks. No
`# noqa: C901`.

## WHERE
- `src/mcp_coder/hub/core/assess/interactive_session.py`
- `src/mcp_coder/hub/core/assess/next_action.py` — new `_folder_gone_action`;
  the Missing branch of `_session_action` calls it
- `src/mcp_coder/hub/ui/legend.py`
- Tests: `tests/hub/core/assess/test_interactive_session.py` (the `"missing"`
  cases), `tests/hub/core/assess/test_next_action.py` (`missing_on`,
  `test_missing_why_line`), `tests/hub/core/assess/test_next_action_turn.py`,
  `tests/hub/test_real_data_probe.py` (`ALLOWED_NEXT_ACTIONS[REMOVE_MISSING]`),
  `tests/hub/ui/test_legend.py` if it names the example

## WHAT
```python
# interactive_session.py
SESSION_FOLDER_GONE = "folder gone"
"""Session cell text of a closed session whose folder no longer exists."""
# _session_text: return SESSION_FOLDER_GONE instead of "missing"

# next_action.py — remove MISSING_OFF_WHY
GONE_OFF = "nothing to do — removed when Launch interactive is on"
GONE_RESTART = "new session starts shortly"
GONE_REMOVED = "nothing to do — removed shortly"

def _folder_gone_action(st: IssueState, on: bool) -> Next:
    """Text of a closed session whose folder no longer exists; raises no attention."""
```

## ALGORITHM (no attention raised)
```
# _session_action: the existing Missing branch, no inner `if` any more
if a.git_status == "Missing":
    return _folder_gone_action(st, on)

# _folder_gone_action
if not on: return (GONE_OFF, TURN_DONE)
if st.is_eligible and not st.dependency_blocked and not st.unknown:
    return (GONE_RESTART, TURN_BOT_WAIT)
return (GONE_REMOVED, TURN_DONE)
```
`ui/legend.py` `LEVEL_EXAMPLES[Attention.YELLOW]`: drop `session folder missing`.
Update the `SessionCell.text` docstring (`folder gone` instead of `missing`).

## Tests
- Session cell text `folder gone` for an inactive Missing session.
- Next Action, attention NONE in every case:
  - off → `GONE_OFF`, ✓;
  - on + eligible → `GONE_RESTART`, ⏳;
  - on + eligible + `dependency_blocked` → `GONE_REMOVED`, ✓;
  - on + closed issue → `GONE_REMOVED`, ✓.
- The zombie case (active + Missing) is unchanged.
- `_session_action` stays at C901 15 or below: `run_ruff_check` passes with
  no new `# noqa`.
- Probe test: `REMOVE_MISSING` allows `"nothing to do"` and `GONE_RESTART`.
- Legend yellow examples no longer contain `session folder missing`.
