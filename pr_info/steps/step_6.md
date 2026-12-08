# Step 6 — Reopen eligibility (`IssueState.is_ineligible`, `reopen_refusal`)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section and fix failures. One commit.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/types.py` (`IssueState`)
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` (`assess_issue_state`)
- New `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- Tests: `tests/workflows/vscodeclaude/test_assessment_layers.py` (or the closest existing `assess_issue_state` test), new `tests/workflows/vscodeclaude/test_session_reopen.py`

## WHAT
- `IssueState.is_ineligible: bool = False` (additive, last field).
- `assess_issue_state`: pass `is_ineligible=issue_facts.is_ineligible`.
- `reopen_refusal(assessment: SessionAssessment, issue_number: int) -> str | None` — pure; `None` = reopenable.

## HOW
- Reads only `verdict`, `git_status` and `issue_state` — never `decision` (the confirmation guard turns every DELETE / RESTART into SKIP "confirming").
- Does not look at `is_stale` / `is_eligible`: stale sessions are reopenable. Does not look at "Dirty": the caller decides the dirty path after this returns `None`, so refusals always come first.

## ALGORITHM
```
if assessment.verdict.active: return "session is already open"
if issue_number == 0: return "issue unknown"
if assessment.git_status == "Missing": return "folder missing"
st = assessment.issue_state
if st.unknown: return "issue facts unknown"
if not st.is_open: return "issue closed"
if st.is_ineligible: return f"status {st.stale_target} needs no session" if st.stale_target else "status needs no session"
if st.is_unassigned: return "unassigned — session will be removed"
if st.is_blocked: return f"on hold: label {st.blocked_label}"
if st.dependency_blocked: return "on hold: blocked by an open issue"
return None
```

## DATA
`str | None`.

## Tests
- `assess_issue_state` copies `is_ineligible`.
- Table-driven `reopen_refusal`: active, #0, missing, unknown, closed, ineligible, unassigned, label hold, native blocker → each reason; stale eligible → `None`; dirty eligible → `None`; dirty + closed → "issue closed"; a `decision` of SKIP "confirming" does not affect the result.

## Commit
`feat(vscodeclaude): reopen eligibility helper and IssueState.is_ineligible`
