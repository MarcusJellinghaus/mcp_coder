# Step 1 — `decision_after_wait` in the assessment layers

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) only. Write the tests first, then the code. One
commit.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py`
- `tests/workflows/vscodeclaude/test_assessment_layers_decide.py`

## WHAT
```python
def decision_after_wait(assessment: SessionAssessment) -> Decision:
    """The decision once the 5-minute time guard has passed.

    Unknown facts, the NO_WINDOW guard and HOLD still apply; only the time
    guard is skipped. The hub's Session tooltip shows it during the wait,
    where ``assessment.decision`` is a SKIP with ``CONFIRMING_REASON``.
    """

def would_delete(assessment: SessionAssessment) -> bool:  # body changed only
```

## ALGORITHM
```
a = assessment
return decide(a.verdict, a.issue_state, a.transition, a.git_status,
              a.signals.directory_empty, user_requested=True)
# would_delete:
return decision_after_wait(assessment).action == SessionAction.DELETE
```

## DATA
Returns a frozen `Decision(action, reason, destructive)`.

## Tests
- A closed, clean session inactive for 60 s: `decision.action` is SKIP with
  `CONFIRMING_REASON`, and `decision_after_wait(...)` is DELETE with the
  ineligibility reason.
- Unknown issue facts → SKIP with `UNKNOWN_FACTS_REASON`.
- NO_WINDOW verdict on a delete candidate → SKIP with `NO_WINDOW_REASON`.
- Eligible + `dependency_blocked` → HOLD.
- The existing `would_delete` tests stay green, unchanged.
