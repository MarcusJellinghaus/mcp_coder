# Step 2 — Restructure into run / prepare / launch / result (fall-through kept)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`).
Pure restructuring of `restart_closed_sessions`: behaviour stays identical,
including the fall-through to the launch after an unexpected preparation error.
All existing tests must pass unchanged. Remove `noqa: C901`; every function at
complexity 15 or below, no new `noqa: C901`. One commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`

All new helpers stay in this module (tests patch `...session_restart.<name>`).
`_prepare_restart_branch`, `BranchPrepResult`, `_build_cached_issues_by_repo` are unchanged.

## WHAT

```python
@dataclass
class _RestartRun:
    """Run-wide data of one restart_closed_sessions call."""
    configured_repos: set[str]
    labels: LabelCatalogue
    cached_issues_by_repo: dict[str, dict[int, IssueData]]  # the caller's dict, written back into
    branch_caches: dict[str, BranchLookupCache] = field(default_factory=dict)

    def branch_cache(self, repo_full_name: str) -> BranchLookupCache: ...

class _RestartResult(NamedTuple):
    session: VSCodeClaudeSession | None = None  # the restarted session, reloaded from the store
    skip_reason: str = ""

def _skip_non_restart(session, assessment: SessionAssessment | None,
                      outcomes: list[LaunchOutcome] | None) -> bool
def _fetch_missing_issue(session, run: _RestartRun) -> IssueData | None
def _restart_issue(session, run: _RestartRun) -> tuple[IssueData, str] | str
def _prepare_restart(session, run: _RestartRun) -> str | None
def launch_session_window(session: VSCodeClaudeSession) -> str | None
def _restart_session(session, run: _RestartRun) -> _RestartResult
```

Add `launch_session_window` to `__all__`.

## HOW

- `_skip_non_restart`: returns True for no assessment; active (logs the zombie
  warning for `INVESTIGATE_ZOMBIE`); `REMOVE_MISSING` (calls `remove_session`,
  logs, `record_outcome(..., "removed_missing", "folder missing")`); any action
  other than RESTART. Same order and texts as today.
- `_RestartRun.branch_cache`: `BranchLookupCache.load(IssueBranchManager(repo_url=...))`
  on first use per repo, stored in `branch_caches`.
- `_fetch_missing_issue`: today's warning + `IssueManager` + `get_all_cached_issues(...,
  additional_issues=[n])`; replaces the whole `run.cached_issues_by_repo[repo]` entry
  with all fetched issues (`{i["number"]: i for i in fetched}`), also when the
  requested issue is not among them; returns the issue or None. Keep both the
  replace-with-all-fetched behaviour and the write-back on not-found: `cycle.py`'s
  launch phase reads the whole entry. No `try` in this step (same as today).
- `_restart_issue`: issue from the cache, else `_fetch_missing_issue`; then the
  checks in today's order with today's logs and reasons: not fetched →
  `"issue fetch failed"`, number 0 → `"issue fetch failed"`, not open →
  `"issue closed"`, `is_status_eligible_for_session` → `f"status {s} needs no session"`,
  `ignore_reason` → `f"on hold: {reason}"`. Returns `(issue, current_status)` on success.
- `_prepare_restart` (fall-through kept):

  ```
  if repo not in run.configured_repos: log info; return f"repo {repo} not in config"
  try:
      checked = _restart_issue(session, run); if str: return it
      issue, status = checked
      if status != session["status"]: update_session_status(...); log debug
      branch = _prepare_restart_branch(folder_path, status, run.branch_cache(repo), issue)
      if not branch.should_proceed: log warning; return f"branch check: {branch.skip_reason}"
      regenerate_session_files(session, issue)
  except Exception as e:  # pylint: disable=broad-exception-caught
      raise_if_rate_limited(e); logger.warning("Failed to regenerate files for issue #%d: %s", n, e)
  return None
  ```
- `launch_session_window`: workspace file via `get_workspace_file_path(str(folder.parent), folder.name)`;
  missing → warning + `"workspace file missing"`; then in one `try`:
  `launch_vscode(workspace_file, folder)` + `update_session_pid(folder, pid,
  restarted_at=datetime.now(UTC).isoformat())`; on error log error and return
  `f"launch failed: {e}"`. Returns None on success.
- `_restart_session`:

  ```
  reason = _prepare_restart(session, run) or launch_session_window(session)
  if reason: return _RestartResult(skip_reason=reason)
  try: stored = next(s for s in load_sessions()["sessions"] if s["folder"] == folder)
  except Exception as e: log error; return _RestartResult(skip_reason=f"launch failed: {e}")
  log debug "Restarted VSCode ..."; return _RestartResult(session=stored)
  ```
  This keeps today's behaviour exactly (a missing session raises `StopIteration`
  → `"launch failed: "`); step 3 replaces it with `_stored_session`.
- `restart_closed_sessions`: same early returns and cache building as today, then

  ```
  run = _RestartRun(_get_configured_repos(), load_label_catalogue(), cached_issues_by_repo)
  try:
      for session in store["sessions"]:
          if _skip_non_restart(session, assessments.get(session["folder"]), outcomes): continue
          result = _restart_session(session, run)
          if result.session is None: skip_reasons[folder] = result.skip_reason; continue
          restarted.append(result.session); record_outcome(..., "restarted", result.session["status"])
  finally:
      for cache in run.branch_caches.values(): cache.save()
  ```

## DATA

- `_RestartResult(session=..., skip_reason="")` or `_RestartResult(skip_reason="...")`.
- `_restart_issue` → `(IssueData, status)` or a skip-reason `str`.
- `_prepare_restart` / `launch_session_window` → skip reason `str` or `None`.

## TESTS

- No new tests; all existing restart, reopen, cycle and hub tests pass unchanged
  (in particular `test_session_restart_*.py`, `test_rate_limit_reraise.py`,
  `test_session_reopen.py`, `test_cycle*.py`).
- Slow / integration tests: none.
