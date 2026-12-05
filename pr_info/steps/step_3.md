# Step 3 — Unknown issue facts, `fetch_missing`, `decision_log_level`

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 3** as described in `pr_info/steps/step_3.md`. Write `tests/workflows/vscodeclaude/test_assessment_unknown.py` first, then change `types.py` and `assessment.py`. Existing assessment, explain and audit tests must pass unchanged. Run all checks, including `check_file_size` (limit 750). One commit.

## Goal

The hub assesses without GitHub fetches. A session issue whose facts are not in the cache gets **unknown** facts, not the all-clear default, and `decide` never deletes or restarts on unknown facts. The hub can also lower the level of the per-session log lines.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/types.py`: `IssueState.unknown`, `_flatten`
- `src/mcp_coder/workflows/vscodeclaude/assessment.py`: `IssueFacts.unknown`, `assess_issue_state`, `decide`, `build_assessments`, `_log_assessment`
- `tests/workflows/vscodeclaude/test_assessment_unknown.py`: new

## WHAT

```python
# types.py — IssueState gains (last field):
unknown: bool = False  # issue facts not available (fetch_missing=False)

# assessment.py
@dataclass(frozen=True)
class IssueFacts: ...; unknown: bool = False

UNKNOWN_FACTS_REASON = "issue facts unknown"
_UNKNOWN_FACTS = IssueFacts(is_closed=False, is_stale=False, is_blocked=False,
                            is_unassigned=False, is_ineligible=False, unknown=True)

def build_assessments(
    sessions: list[VSCodeClaudeSession],
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
    *,
    fetch_missing: bool = True,
    decision_log_level: int = logging.INFO,
) -> dict[str, SessionAssessment]

def _log_assessment(session, signals, assessment, level: int) -> None
```

## HOW

- `assess_issue_state` passes `unknown=issue_facts.unknown` through.
- `decide`: right after `_decide_unguarded`, before `guard_reason`, add:
  ```python
  if decision.action not in (DELETE, RESTART): return decision
  if issue_state.unknown:
      return Decision(action=SessionAction.SKIP, reason=UNKNOWN_FACTS_REASON, destructive=False)
  reason = guard_reason(...)   # unchanged from here
  ```
  HOLD only comes from RESTART, so this covers it. KEEP_ACTIVE, INVESTIGATE_ZOMBIE and REMOVE_MISSING are not affected.
- `SessionAssessment._flatten`: build the `issue_state` dict as today, then `if self.issue_state.unknown: issue_state["unknown"] = True`. Explain and audit output stay byte-identical when the flag is false.
- `_log_assessment`: the decision line and the "flipped active->inactive" line use `logger.log(level, ...)`. The signals line stays at DEBUG.
- Update the `build_assessments` docstring for the two keywords.

## ALGORITHM (`build_assessments` per session)

```
github_username = _github_username() if cached_issues_by_repo else None   # unchanged (cached GET /user stays)
repo_issues = (cached_issues_by_repo or {}).get(session["repo"], {}); cached_issue = repo_issues.get(n)
if not fetch_missing and cached_issue is None: issue_facts = _UNKNOWN_FACTS         # no _issue_facts -> no fetch, no IssueManager
elif cached_issues_by_repo: issue_facts = _issue_facts(...)                         # unchanged
else: issue_facts = all-clear IssueFacts                                            # unchanged (fetch_missing=True, no cache)
... assess_session(...); _log_assessment(session, signals, assessment, decision_log_level)
```

With `fetch_missing=False` and a cached issue, `_issue_facts` gets a non-`None` stale cache, so `is_session_stale` never creates an `IssueManager`.

## Tests (write first)

Patch the same targets as `test_assessment_orchestration.py` (`_SNAP`, `_GATHER`, `_GIT_STATUS`, `_IGNORE`, `_USERNAME`).

- `decide(make_inactive(), IssueState(..., unknown=True), make_transition(False), "Clean", False)` returns SKIP "issue facts unknown" for the RESTART path, and also for a stale (DELETE) state with `unknown=True`.
- With `make_transition(None)` (where `guard_reason` would say "confirming"), the reason is still "issue facts unknown".
- With `dependency_blocked=True` (the HOLD path), the result is SKIP.
- Active (KEEP_ACTIVE), active with "Missing" (INVESTIGATE_ZOMBIE) and inactive with "Missing" (REMOVE_MISSING) are unchanged with `unknown=True`.
- `build_assessments(sessions, {"owner/repo": {}}, fetch_missing=False)`: patch `assessment._fetch_issue_individually` and `status.IssueManager` with mocks, assert neither is called, and check `issue_state.unknown is True`. Same for `cached_issues_by_repo={}` and `None`.
- `build_assessments(..., fetch_missing=False)` with the issue present in the cache gives `unknown is False`.
- `decision_log_level=logging.DEBUG` with a flipping session (prior `last_active=True`, inactive verdict): with `caplog` at INFO, neither the "assess #" line nor the "flipped active->inactive" line appears.
- `_flatten` / `to_explain` contains `unknown: True` only when the flag is set. `make_sample_assessment()` output has no "unknown".

## Precondition

`assessment.py` is about 689 lines. After the change, run `check_file_size(max_lines=750)`. If `assessment.py` is over 750 lines, write one line to `pr_info/.blocked.txt` and stop.

## DATA

`IssueState.unknown: bool`, `IssueFacts.unknown: bool`, and `SessionAction.SKIP` with the reason `"issue facts unknown"`.
