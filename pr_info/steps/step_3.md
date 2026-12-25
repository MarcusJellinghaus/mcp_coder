# Step 3 — No launch after a failed preparation step

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`).
Write the tests first, then change `_prepare_restart`, `_fetch_missing_issue`,
`_restart_session` and `launch_session_window`. Most new tests fail against
step 2's fall-through; `test_rate_limit_in_each_preparation_step_propagates` and
`test_status_is_stored_before_the_branch_check` already pass and pin existing
behaviour. One commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`
- `tests/workflows/vscodeclaude/test_session_restart_prepare.py` (new)

## WHAT

One new function, behaviour changes in four:

```python
def _stored_session(folder: str) -> VSCodeClaudeSession | None           # new: reload, None when absent
def _fetch_missing_issue(session, run: _RestartRun) -> IssueData | None   # catches errors
def _prepare_restart(session, run: _RestartRun) -> str | None             # step-labelled handler
def _restart_session(session, run: _RestartRun) -> _RestartResult         # "not saved" reason
def launch_session_window(session) -> str | None                          # PID error -> "not saved"
```

## HOW

- `_fetch_missing_issue`: wrap the fetch in `try`, covering both the
  `IssueManager(repo_url=...)` construction and the `get_all_cached_issues` call,
  so a constructor failure (e.g. a missing token) gives `issue fetch failed` and
  does not reach `_prepare_restart` as `restart preparation failed: …`; on error
  `raise_if_rate_limited(e)`, `logger.warning("Failed to fetch issue #%d, skipping restart: %s", n, e)`,
  return None (→ `"issue fetch failed"` from `_restart_issue`).
- `_prepare_restart`: one `try` with a `step` label (see ALGORITHM). Above the
  status update, a code comment: the status is stored before the branch check so
  a failed reopen does not leave the session stale (the next cleanup could delete
  the folder); this matters mainly for the user-requested reopen, in a normal
  cycle a changed status already leads to deletion.
- `launch_session_window`: split the `try`: `launch_vscode` error →
  `f"launch failed: {e}"`; `update_session_pid` error →
  `"window opened, session not saved"` (log error with the exception).
- `_stored_session`: `next((s for s in load_sessions()["sessions"] if s["folder"] == folder), None)`.
- `_restart_session`: replace step 2's `next(...)` reload with `_stored_session`;
  a reload error or None → `"window opened, session not saved"` (covers a `False` from
  `update_session_status`, which stays ignored).
- Update the `skip_reasons` paragraph of the `restart_closed_sessions` docstring
  with the new reasons.

## ALGORITHM

```
step = "restart preparation failed"
try:
    issue, status = _restart_issue(...)  (return a str reason as is)
    step = "status update failed";     update_session_status if changed
    step = "branch check failed";      branch = _prepare_restart_branch(..., run.branch_cache(repo), ...)
                                       not should_proceed -> return f"branch check: {reason}"
    step = "session files not updated"; regenerate_session_files(session, issue)
except Exception as e:
    raise_if_rate_limited(e)
    logger.warning("Skipping restart for issue #%d: %s: %s", n, step, e)
    return f"{step}: {e}"
return None
```

## DATA

New skip reasons: `status update failed: {e}`, `branch check failed: {e}`,
`session files not updated: {e}`, `restart preparation failed: {e}`,
`window opened, session not saved`. `issue fetch failed` now also for a fetch error.

## TESTS

New `tests/workflows/vscodeclaude/test_session_restart_prepare.py`. Setup mirrors
`test_session_restart_skip_reasons.py::_setup` (sessions file in `tmp_path`,
`_get_configured_repos`, `regenerate_session_files`, `launch_vscode` as
`MagicMock(return_value=9999)`, `_prepare_restart_branch` returning success,
`patch_branch_cache(monkeypatch, MODULE)`), with the stored session status
differing from the issue status so `update_session_status` runs.

One table drives both parametrized tests. Each row: a patch target, its normal
return value (used by the rate-limit test's first call) and the expected reason:

| id | target that raises | normal value | reason |
|---|---|---|---|
| issue_fetch | `get_all_cached_issues` (repo entries empty in the cache, `IssueManager` patched) | `[issue]` of the session | `issue fetch failed` |
| issue_check | `ignore_reason` | `None` | `restart preparation failed: boom` |
| status_update | `update_session_status` | `True` | `status update failed: boom` |
| branch_cache | `BranchLookupCache.load` (`cache.cache_cls.load`) | the mock cache | `branch check failed: boom` |
| branch_prep | `_prepare_restart_branch` | `BranchPrepResult(True, None, None)` | `branch check failed: boom` |
| file_rewrite | `regenerate_session_files` | a path | `session files not updated: boom` |

A rule of thumb for the row helper: build the patch as
`Mock(side_effect=[normal, error])` for the rate-limit test and
`Mock(side_effect=RuntimeError("boom"))` for the failure test.

1. `test_preparation_failure_skips_without_launch` — target raises
   `RuntimeError("boom")`: `skips == {folder: reason}`, result `[]`, launch not
   called, a WARNING log names the step (for `issue_fetch`, "Failed to fetch issue").
2. `test_rate_limit_in_each_preparation_step_propagates` — two sessions in two
   repos (`owner/a` #100, `owner/b` #101, both configured, both in the store in
   that order); the target returns its normal value on the first call and raises
   the rate-limit `GithubException` on the second. Assert `GitHubRateLimitError`
   is raised, `restarted` holds only #100, launch called once, and the shared
   mock cache's `save` call count equals the number of successful
   `cache_cls.load` calls (`patch_branch_cache` returns one mock for every load):
   2 in the `branch_prep` and `file_rewrite` rows, 1 in the other rows
   (in `branch_cache` the second load raises). Add the expected count as a
   column of the row table.
3. `test_status_is_stored_before_the_branch_check` — `_prepare_restart_branch`
   returns `BranchPrepResult(False, "Dirty", None)`: reason `branch check: Dirty`,
   the stored session status equals the issue's status.
4. `test_restart_pid_failure_reports_session_not_saved` — `update_session_pid`
   raises: reason `window opened, session not saved`, launch called once,
   `restarted` empty.
5. `test_restart_reload_failure_reports_session_not_saved`, parametrized:
   `_stored_session` returns `None` (e.g. `update_session_pid` patched to remove
   the session from the store, as after an ignored `False` from
   `update_session_status`) and `load_sessions` raises on the reload. Both:
   reason `window opened, session not saved`, launch called once, `restarted`
   empty, no `restarted` outcome.

Existing tests in `test_session_restart_skip_reasons.py` and
`test_rate_limit_reraise.py` keep passing unchanged.

Slow / integration tests: none.
