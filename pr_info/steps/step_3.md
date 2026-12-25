# Step 3 — restart only executes the `RESTART` decision

## LLM prompt

> Read `pr_info/steps/summary.md` (section 3, "Restart only executes") and this file. Implement step 3 only, test first: change the restart tests listed under TESTS, then the code. Follow decisions 6 and 9 of issue #1995 and the constraints on the status, "restart preparation failed" and the shared cache. Steps 1 and 2 are done: the assessment already covers closed, status, ignore label, native blocker, no status label and every unknown case. One commit with tests, implementation and passing checks.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`
- `src/mcp_coder/workflows/vscodeclaude/cycle.py`: the `dict(cached_issues_by_repo)` copy
- `src/mcp_coder/hub/core/cycles/interactive_ops.py`: `_restart`'s `dict(cache)` copy

## WHAT

- Remove from `session_restart.py`:
  - `_build_cached_issues_by_repo`, `_fetch_missing_issue`, `_restart_issue`
  - `_RestartRun.labels`
  - the closed / status / `number == 0` / ignore-reason checks
  - the imports they used: `defaultdict`, `LabelCatalogue`, `load_label_catalogue`, `IssueManager`, `RepoIdentifier`, `get_all_cached_issues`, `get_cache_refresh_minutes`, `ignore_reason`, `is_status_eligible_for_session`
- `_RestartRun`: `configured_repos`, `cached_issues_by_repo` (read only; fix the field comment), `branch_caches`.
- `restart_closed_sessions` gets this signature:
  ```python
  def restart_closed_sessions(
      assessments: dict[str, SessionAssessment],
      cached_issues_by_repo: dict[str, dict[int, IssueData]],
      restarted: list[VSCodeClaudeSession] | None = None,
      outcomes: list[LaunchOutcome] | None = None,
      skip_reasons: dict[str, str] | None = None,
  ) -> list[VSCodeClaudeSession]:
  ```
  The `if cached_issues_by_repo is None` block is removed.
- `_prepare_restart(session, run) -> str | None`: the issue lookup is inlined before the `try`, and the `"restart preparation failed"` step name is gone (ALGORITHM).
- `cycle.py`: `cache = cached_issues_by_repo`, and the "Shallow copy: restart replaces top-level entries." comment is removed.
- `interactive_ops.py`: pass `cache` itself, and remove the "restart replaces top-level entries" comment. On this path the assessment runs with `fetch_missing=False` and restart only reads, so nothing writes to the cache.
- Rewrite the `restart_closed_sessions` docstring:
  - skip reasons: repo not in config, issue data missing, branch check, `status update failed: …`, `branch check failed: …`, `session files not updated: …`, workspace file missing, launch error, window opened but session not saved
  - drop "If provided, avoids API calls"
  - say that the closed / status / hold rules live in the assessment

## ALGORITHM (`_prepare_restart`)

```
if repo not in run.configured_repos: return f"repo {repo} not in config"
issue = run.cached_issues_by_repo.get(repo, {}).get(number)
if issue is None: logger.warning(...); return "issue data missing"
current_status = get_issue_status(issue)
step = "status update failed"
try: if current_status and current_status != session["status"]: update_session_status(...)
     ... branch check, regenerate files as today
```

## DATA

- Skip reason `"issue data missing"` replaces `"issue fetch failed"` (decision 9). Nothing matches on this text.
- Restart never writes to `cached_issues_by_repo`.
- An empty status is never stored.

## TESTS

All in `tests/workflows/vscodeclaude/`.

- Delete `test_session_restart_cache.py`: it tests the removed builder.
- `test_session_restart_skip_reasons.py`:
  - remove the rows for fetch failed, `number=0`, closed, status needing no session and ignore label (step 2's `test_assessment_issue_rules.py` / `test_assessment_unknown.py` cover them)
  - remove `_patch_fetch` and the two `test_issue_missing_from_cache_*` tests
  - add one test: an issue missing from the cache gives `{folder: "issue data missing"}`, and the cache dict is unchanged
- `test_session_restart_issue_status.py`: remove the tests for blocked, closed, bot-stage and pr-created issues (covered by `test_assessment_issue_rules.py`). Keep the others, and pass a cache.
- `test_session_restart_prepare.py`:
  - `_setup` stops patching `IssueManager`
  - drop the "issue fetch" and "issue check" rows (`restart preparation failed` no longer exists)
  - add a test: a cached issue without a status label and a RESTART assessment never call `update_session_status` with `""`
- `test_session_restart_closed_sessions.py`, `test_session_restart_branch_integration.py`, `test_session_restart_lifecycle.py`, `test_closed_issues_integration.py`: drop the patches of `IssueManager` / `_build_cached_issues_by_repo` and pass a cache with the session issues.
- `test_rate_limit_reraise.py`: keep `test_prepare_branch_limit_propagates` and `test_limit_after_restart_keeps_restarted_session`. They still cover rate limits during branch preparation. Only remove their `monkeypatch.setattr(f"{RESTART}.IssueManager", ...)` line: this step deletes that name, so the patch would raise AttributeError. Keep the assessment-side tests as they are.
- `test_cycle_hub.py::TestSuppliedCache`: two tests assert the cache copy and fail once it is removed:
  - `test_no_cache_build_and_no_fetch`: replace `assert passed is not supplied` with `assert passed is supplied` (the supplied dict is passed through as the same object)
  - `test_caller_dict_unchanged_by_restart`: drop the write into the received dict and the `received[0] is not supplied` assertion. Assert instead that restart receives the caller's dict itself (`received[0] is supplied`) and that its contents are unchanged (`supplied == snapshot`): restart does not write to it
- Integration tests: the restart tests marked `git_integration` (e.g. in `test_session_restart_branch_integration.py`). They need only local git, so run them.
