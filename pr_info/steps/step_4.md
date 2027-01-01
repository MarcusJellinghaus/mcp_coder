# Step 4: Remove status / explain data helpers

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`, then implement step 4.
> Adapt the tests first, then the source.

## TESTS (first)
- Delete `tests/workflows/vscodeclaude/test_explain.py` (its checks moved in step 1).
- `test_cycle.py`: delete `TestCollectStatus`.
- `test_status_untrusted.py`: drop the `repo_filter` argument and its case.
- `tests/hub/core/sources/test_issue_cache.py`: adapt the expected finder call.
- Any other test of `build_active_session_set`: delete or switch to `build_assessments`.

Slow / integration: none.

## WHERE / WHAT
- `wf/cycle.py`: delete `StatusData`, `collect_status` (so `with_launch_preview`).
- `wf/assessment.py`: delete `render_explain`, `build_active_session_set`.
- `wf/issues.py`:
  ```python
  def find_untrusted_launch_keys(eligible_issues, sessions, issues_without_branch)
      -> set[tuple[str, int]]
  ```
- `hub/core/sources/issue_cache.py`: drop `repo_filter=None`.
- `wf/__init__.py`: drop the exports.
- Comments naming `--explain` (`wf/audit.py`, `wf/types.py`): say "Next Action tooltip".

## HOW / ALGORITHM / DATA
`to_explain()` stays. `rate_limit_or_raise` stays (`cycle.py`, `intervention.py`).
