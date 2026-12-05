# Step 6 — `run_launch_cycle(cached_issues_by_repo=...)`

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 6** as described in `pr_info/steps/step_6.md`. Write the tests in `tests/workflows/vscodeclaude/test_cycle_hub.py` first, then add the keyword to `run_launch_cycle`. The CLI path (keyword left at `None`) must behave exactly as before. Run all checks. One commit.

## Goal

The hub supplies its own issue cache. The cycle must then not build one, must not fetch missing issues, and must not leave ERROR lines that only make sense on the CLI.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cycle.py`
- `tests/workflows/vscodeclaude/test_cycle_hub.py`: new

## WHAT

```python
def run_launch_cycle(
    repo_names, vscodeclaude_config, *, max_sessions, cleanup, repo_filter, skip_github_install,
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
) -> LaunchCycleResult

def _launch_for_repos(..., missing_cache_level: int = logging.ERROR) -> None
```

## HOW

- Assemble `assess_kwargs: dict[str, Any]` once: `{"fetch_missing": False}` when a cache is supplied, else `{}`. Pass it to both `build_assessments` calls, so the CLI calls stay `build_assessments(sessions_list, cache)` and `build_assessments(sessions_list, None)`.
- A supplied cache gets `cache = dict(cached_issues_by_repo)` (shallow copy: `restart_closed_sessions` replaces top-level entries) and no `build_cached_issues_by_repo` call.
- `_launch_for_repos` logs its "No cached issues available for repo %s ..." line with `logger.log(missing_cache_level, ...)`. The cycle passes `logging.DEBUG` when a cache is supplied.
- A supplied cache that is empty: after the "No repositories configured" check, log `logger.debug("No cached issues supplied, skipping launch")` and return the result without calling `_launch_for_repos`.

## ALGORITHM

```
supplied = cached_issues_by_repo is not None; assess_kwargs = {"fetch_missing": False} if supplied else {}
try: cache = dict(cached_issues_by_repo) if supplied else build_cached_issues_by_repo(repo_names, sessions_list)[0]
     assessments = build_assessments(sessions_list, cache, **assess_kwargs)
except: rate limit -> cache = {}; assessments = build_assessments(sessions_list, None, **assess_kwargs)
... cleanup / restart(cache) / apply / raise / no-repos check unchanged
if supplied and not cache: logger.debug(...); return LaunchCycleResult(restarted, [], count, max_sessions, active, False)
_launch_for_repos(..., missing_cache_level=logging.DEBUG if supplied else logging.ERROR)
```

## Tests (write first)

`test_cycle_hub.py`: patch the collaborators on `mcp_coder.workflows.vscodeclaude.cycle` (`load_sessions`, `build_cached_issues_by_repo`, `build_assessments`, `cleanup_stale_sessions`, `restart_closed_sessions`, `apply_assessments`, `load_repo_config`, `process_eligible_issues`) with `MagicMock`s. Use a small fixture like `launch_mocks`.

- A supplied cache → `build_cached_issues_by_repo` is not called, and `build_assessments` is called with `(sessions, <copy>, fetch_missing=False)`.
- The caller's dict is unchanged after `restart_closed_sessions` writes into the dict it receives (side effect: `kwargs["cached_issues_by_repo"]["x/y"] = {}`), and the dict restart receives is not the caller's object.
- `build_assessments` first raises `GitHubRateLimitError`, then returns `{}` → the second call is `build_assessments(sessions, None, fetch_missing=False)`, and the cycle raises `GitHubRateLimitError`.
- Supplied `{}` → `process_eligible_issues` is not called, no ERROR record, and a DEBUG record "No cached issues supplied" is logged.
- A supplied cache lacking `owner/repo2` (two configured repos) → the "No cached issues available for repo repo2" record has level DEBUG.
- The CLI path (`cached_issues_by_repo` omitted) → `build_assessments` is called with exactly `(sessions, cache)` and no keyword arguments, and a missing repo still logs at ERROR.

## DATA

`LaunchCycleResult`, unchanged.
