# Step 9: Remove single-issue fetching

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_9.md`, then implement step 9.
> Write or adapt the tests first, then the source.

## TESTS (first)
- `test_assessment_unknown.py`: an issue missing from a non-empty cache gives unknown
  facts, with no GitHub call and an unchanged cache dict.
- `test_assessment_*.py`, `test_status_unknown.py`, `test_cycle*.py`, `tests/hub/`:
  drop `fetch_missing`, delete the fetch tests and patches of
  `assessment.get_all_cached_issues` / `assessment.IssueManager`.

Slow / integration: none.

## WHERE / WHAT
`wf/assessment.py`:
```python
def build_assessments(sessions, cached_issues_by_repo=None, *,
                      decision_log_level=logging.INFO, user_requested=False)
    -> dict[str, SessionAssessment]
```
- Delete `_fetch_issue_individually`, the `fetch_missing` parameter (also on
  `_known_issue`) and unused imports.
- Drop `fetch_missing=False` from `wf/cycle.py`, `hub/core/sources/sessions.py`,
  `hub/core/actions/sessions.py`, `hub/core/cycles/interactive_launch.py`,
  `hub/core/cycles/interactive_ops.py`.

## ALGORITHM (`_known_issue`)
```
if not cache: return None
issue = cache.get(repo, {}).get(number)
if issue is None or issue["number"] == 0 or state not in (open, closed): return None
return issue, cache[repo]
```

## DATA
Return values unchanged. The caller's cache is no longer modified.
