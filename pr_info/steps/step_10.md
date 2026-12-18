# Step 10 — Session tooltip `Decision:` line and delete timing

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_10.md`) only. Write the tests first, then the code. One
commit.

## WHERE
- `src/mcp_coder/hub/core/assess/interactive_session.py`
- `src/mcp_coder/hub/core/columns/session.py`
- `src/mcp_coder/hub/core/assess/next_action.py`
- Tests: `tests/hub/core/assess/test_session_decision.py` (new),
  `tests/hub/core/columns/test_session.py`,
  `tests/hub/core/assess/test_next_action.py` (`would_delete_on`, `stale_on`),
  `tests/hub/core/assess/test_next_action_turn.py`,
  `tests/hub/test_real_data_probe.py` (`_CLOSED_SESSION_TEXTS`: `"folder removed"`),
  `tests/hub/core/assess/next_action_rows.py` (`_assessment` gains keyword
  argument `inactive_seconds: float | None = None`, passed into its
  `Transition`; `is_ineligible` and `unknown` come from step 8; defaults keep
  every existing caller unchanged)

## WHAT
```python
# interactive_session.py
FIVE_MINUTE_RULE = (
    "Closed sessions are removed after 5 min closed, on the next Launch interactive run"
)

_ACTION_WORDS: dict[SessionAction, str] = {
    DELETE: "delete", RESTART: "restart", REMOVE_MISSING: "remove record",
    KEEP_ACTIVE: "keep", HOLD: "keep", SKIP: "keep", INVESTIGATE_ZOMBIE: "investigate",
}

def _delete_reason(state: IssueState) -> str:
    """``issue closed``, ``status moved on``, ``on hold (label: x)``, ``unassigned``,
    joined by ``, ``; ``ineligible`` when none applies.

    ``status moved on`` stands for ``is_open and (is_stale or is_ineligible)``
    (once), so a DELETE with only ``is_ineligible`` set never reads
    ``ineligible``, and a closed issue (whose ``status-99`` label also sets
    ``is_ineligible``) reads ``issue closed`` only."""

def decision_lines(assessment: SessionAssessment) -> tuple[str, ...]:
    """``Decision: <action> — <reason>``, plus ``FIVE_MINUTE_RULE`` for a delete."""

# SessionCell, new field
decision_lines: tuple[str, ...] = ()
"""The sole live session's decision line(s) for the Session tooltip."""

# columns/session.py session_tooltip: lines = [*cell.lines, *cell.decision_lines], then the refusal

# next_action.py
def _removal_text(seconds: float | None) -> str:
    """``folder removed within ~N min`` / ``… after 5 min closed`` / ``… on the next run``."""
```

## ALGORITHM
```
# decision_lines
d = decision_after_wait(a)
if d.action == DELETE:            reason = _delete_reason(a.issue_state)
elif d.action == REMOVE_MISSING:  reason = "folder no longer exists"
elif d.action == SKIP and a.git_status == "Dirty":
    reason = f"local work ({DIRTY_REASON_TEXT[a.dirty_reason]})" if a.dirty_reason else "local work"
else:                             reason = d.reason
line = f"Decision: {_ACTION_WORDS[d.action]} — {reason}"
return (line, FIVE_MINUTE_RULE) if d.action == DELETE else (line,)

# _removal_text (cycle = InteractiveLaunchCycle.interval.total_seconds())
if seconds is None: return "folder removed after 5 min closed"
if seconds >= INACTIVE_CONFIRM_SECONDS: return "folder removed on the next run"
n = math.ceil((INACTIVE_CONFIRM_SECONDS - seconds + cycle) / 60)
return f"folder removed within ~{n} min"
```
In `_session_action`, the `would_delete(a)` + Launch interactive on branch
returns `(_removal_text(a.transition.inactive_seconds), TURN_DONE)`.
`InteractiveSessionContributor` sets
`decision_lines=decision_lines(sole.assessment) if sole else ()`.

## Tests (`test_session_decision.py`)
- Closed issue with `is_ineligible=True` (as a merged `status-99` issue has in
  production), clean, inactive 60 s → exactly
  `("Decision: delete — issue closed", FIVE_MINUTE_RULE)` (no `status moved on`).
- Open, `is_ineligible=True, is_stale=False`, clean → `Decision: delete — status moved on`.
- Open, `is_stale=True` (assigned) → `Decision: delete — status moved on`.
- Open, eligible status, `is_unassigned=True` → `Decision: delete — unassigned`.
- Label hold → `Decision: delete — on hold (label: wait)`.
- Dirty, unpushed → `Decision: keep — local work (unpushed commits)` (use `DIRTY_REASON_TEXT`).
- Missing folder → `Decision: remove record — folder no longer exists`.
- Active session → `Decision: keep — active (…)`.
- Session tooltip contains the decision line after the Folder / Git / VS Code
  lines and before `Not reopenable:`.
- `_removal_text`: `None`, `60` → `~7 min`, `299` → `~4 min`, `300`, `900`.
- Next Action of a closed clean session, Launch interactive on, 60 s →
  `folder removed within ~7 min`, Turn ✓.
