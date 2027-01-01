# Step 7: Remove the CLI-only parts of `run_launch_cycle`

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`, then implement step 7.
> Adapt the tests first, then the source. Keep the rate-limit fallback. Add no options
> object or wrapper; replace the kwargs dicts with plain calls.

## TESTS (first)
- `test_cycle.py`: `_run()` supplies cache, `enabled_repos`, `log_level`, `outcomes`;
  remove the `build_cached_issues_by_repo` mock, the cache-build limit test (the
  assessment limit test from step 1 replaces it) and the no-repos test.
- `test_cycle_hub.py`, `test_cycle_outcomes.py`, `test_cycle_audit.py`,
  `test_active_set_invariant.py`, `tests/hub/`: adapt calls; delete tests of removed
  behaviour.

Slow / integration: none.

## WHERE / WHAT
`wf/cycle.py`:
```python
def run_launch_cycle(
    repo_names: list[str],
    vscodeclaude_config: VSCodeClaudeConfig,
    *,
    cleanup: bool,                      # removed in step 8
    cached_issues_by_repo: dict[str, dict[int, IssueData]],
    enabled_repos: list[str],
    log_level: int,
    outcomes: list[LaunchOutcome],
    skip_issues: Collection[tuple[str, int]] = frozenset(),
    restart_skip_reasons: dict[str, str] | None = None,
) -> LaunchCycleResult
```
Remove: the cycle's own `build_cached_issues_by_repo` call, `repo_filter`, `max_sessions`
(read `vscodeclaude_config["max_sessions"]`), `no_repos_configured` and its error branch
(also on `LaunchCycleResult` in `wf/types.py`), `missing_cache_level` (always DEBUG),
the `OUTPUT` summary level (use `log_level`), the "no repo_url" branch in
`_launch_for_repos` (`_split_enabled` already drops such repos), and the `None` defaults
of the private helpers.

`hub/core/cycles/interactive_launch.py`: drop `max_sessions=` and `repo_filter=`.

## ALGORITHM
```
try: assessments = build_assessments(sessions, cache, fetch_missing=False, decision_log_level=log_level)
except: rate limit (else re-raise); cache = {}; assessments = offline build
cleanup -> record HOLD outcomes -> restart (unless limited) -> apply
if rate limited: raise
if cache: launch per enabled repo
```

## DATA
`LaunchCycleResult(restarted, started, current_count, max_sessions, active_folders)`.
`build_cached_issues_by_repo` itself stays; the hub uses it.
