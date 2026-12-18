# Step 9 — Folder gone

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_9.md`) only. Write the tests first, then the code. One
commit.

## WHERE
- `src/mcp_coder/hub/core/assess/interactive_session.py`
- `src/mcp_coder/hub/core/assess/next_action.py`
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
```

## ALGORITHM (Missing branch of `_session_action`, no attention raised)
```
if a.git_status == "Missing":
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
- Probe test: `REMOVE_MISSING` allows `"nothing to do"` and `GONE_RESTART`.
- Legend yellow examples no longer contain `session folder missing`.
