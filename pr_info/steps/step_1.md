# Step 1 — `no_status_label` flag: the assessment skips a session whose issue has no status label

## LLM prompt

> Read `pr_info/steps/summary.md` (section 2, "New `no_status_label` flag") and this file. Implement step 1 only, test first: write or extend the tests listed under TESTS, then change the code until they pass. Follow decisions 3 and 4 of issue #1995. Don't touch `session_restart.py`, `build_assessments` or `next_action.py` source here. One commit with tests, implementation and passing checks.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py`
- `src/mcp_coder/workflows/vscodeclaude/types.py`
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` (only the `IssueFacts(...)` return of `_issue_facts`)
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`

## WHAT

- `IssueFacts.no_status_label: bool = False`: the issue has no `status-*` label at all.
- `IssueState.no_status_label: bool = False`, in `types.py`, placed after `is_ineligible`.
- `NO_STATUS_LABEL_REASON = "no status label"` in `assessment_layers.py`, next to `UNKNOWN_FACTS_REASON`.
- `assess_issue_state` passes the flag through. `is_eligible` is unchanged: the flag does not disqualify.
- `decide(...)` keeps its signature; it gets one new check (ALGORITHM).
- `_issue_facts` sets `no_status_label=issue is not None and not statuses`. Use `statuses = status_labels(issue["labels"])`, which is already computed. Don't use `only_label_in(...)`: it is also None for several labels or a bot label alone.
- `SessionAssessment._flatten`: add `issue_state["no_status_label"] = True` only when set, like `unknown`.
- `reopen_refusal`: a new last check, `if state.no_status_label: return "no status label"`, after the dependency-blocked check. Closed, ignore label and native blocker keep their texts. The dirty path in `reopen_closed_session` runs after the refusal, so dirty folders are refused too.
- Docstrings:
  - `decide`: the order of the checks is unknown → no status label → guards → HOLD.
  - the field comments of the new `no_status_label` field on `IssueFacts` and `IssueState`. The `unknown` comments are updated in step 2.

## ALGORITHM (`decide`)

```
decision = _decide_unguarded(...)
if decision.action not in (DELETE, RESTART): return decision
if issue_state.unknown: return SKIP(UNKNOWN_FACTS_REASON)
if decision.action == RESTART and issue_state.no_status_label and not issue_state.dependency_blocked:
    return SKIP(NO_STATUS_LABEL_REASON)          # before the time guard, also user_requested
reason = guard_reason(...); if reason: return SKIP(reason)
if RESTART and dependency_blocked: return HOLD(BLOCKED_BY_DEPENDENCY)
return decision
```

`decision_after_wait` and `would_delete` call `decide`, so they pick the new check up without a change.

## DATA

- `Decision(action=SessionAction.SKIP, reason="no status label", destructive=False)`.
- The audit / `--explain` output shows `no_status_label: True` only for flagged sessions. Other sessions' output is unchanged.

## TESTS

- `tests/workflows/vscodeclaude/test_assessment_layers_decide.py`. Use `replace(make_eligible_state(), no_status_label=True)` and check that:
  - a confirmed-inactive clean session gives SKIP / `"no status label"`
  - an unconfirmed one (`make_transition(None)`) gives `"no status label"`, not `CONFIRMING_REASON`
  - `user_requested=True` still gives SKIP
  - with `dependency_blocked=True` the result is HOLD once the guard passes, and the confirming SKIP before that
  - a closed or label-blocked state with the flag stays DELETE
  - `unknown=True` together with the flag gives the unknown reason
  - `decision_after_wait` gives SKIP
- `tests/workflows/vscodeclaude/test_assessment_unknown.py` (`TestFlattenUnknown`, or a sibling class): the flag is absent from audit / explain by default, and shows as `no_status_label: True` when set.
- `tests/workflows/vscodeclaude/test_assessment_issue_facts.py`: an open issue without labels gets `no_status_label=True`. An issue with two status labels, or with an unknown `status-xx:foo`, gets False.
- `tests/workflows/vscodeclaude/test_session_reopen.py`: `reopen_refusal` returns `"no status label"` for a clean and for a dirty closed session. A closed issue without a status label still returns `"issue closed"`. `reopen_closed_session` on a dirty no-status session returns `ok=False` and does not call `launch_session_window`.
- `tests/hub/core/assess/next_action_rows.py`: add a `no_status_label: bool = False` parameter to `_assessment` and pass it to `IssueState`.
- `tests/hub/core/assess/test_next_action.py`: two cases with Launch interactive on, both yellow:
  - clean closed, flag set, decision SKIP "no status label" → `session skipped: no status label`
  - dirty, flag set, decision SKIP "dirty" → `session skipped: dirty`
- Existing assessment tests that expect `RESTART` for an issue without any status label: change them to SKIP / `"no status label"`.
- Integration tests: none.
