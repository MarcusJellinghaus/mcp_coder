# Step 8: Remove the dry run

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`, then implement step 8.
> Adapt the tests first, then the source.

## TESTS (first)
- `test_cleanup*.py`, `test_cycle*.py`, `test_active_set_invariant.py`, `tests/hub/`:
  drop `dry_run` / `cleanup` arguments and the dry-run cases.
- `tests/hub/core/cycles/test_launch_log.py`: drop `would_delete` from the kinds.
- **Check every call that relied on the old `dry_run=True` default:** it now deletes
  folders, retries `.to_be_deleted` and scans for orphans. Use `tmp_path` and an isolated
  sessions file.

Slow / integration: none.

## WHERE / WHAT
- `wf/cleanup.py`:
  ```python
  def cleanup_session(session, assessment, workspace_base, *, log_level=None,
                      outcomes=None, retried=frozenset()) -> CleanupKind | None
  def cleanup_stale_sessions(workspace_base, assessments, *, exclude_repos=frozenset(),
                             log_level=None, outcomes=None, deleted_by_retry=None)
      -> dict[str, list[str]]
  ```
  Remove the `Add --cleanup to delete` print. Other prints stay.
- `wf/types.py`: remove `"would_delete"` from `LaunchOutcomeKind`.
- `wf/cycle.py`: remove `cleanup`.
- `hub/core/cycles/interactive_launch.py`: drop `cleanup=True`. Its direct
  `cleanup_session` call passes no `dry_run`, so it needs no change.

Do not touch `would_delete()` in `assessment_layers.py`: a different thing, still used.

## ALGORITHM
```
retry .to_be_deleted -> warn orphan folders -> act on each stale session
```

## DATA
Return values unchanged.
