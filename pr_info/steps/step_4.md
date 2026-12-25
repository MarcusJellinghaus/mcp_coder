# Step 4 — One list of `RestartResult` replaces `restarted` / `outcomes` / `skip_reasons`

Implements item 2 and decisions 1, 3, 4 and 8 of #1996, plus the outdated texts in `cycle.py` and `session_restart.py`.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Steps 1–3 are done: restart no longer removes orphans.
> Write and adapt the tests first, then the code. Keep the change minimal. This step is one commit.

## WHERE

Source:
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`
- `src/mcp_coder/workflows/vscodeclaude/cycle.py`
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- `src/mcp_coder/hub/core/cycles/interactive_ops.py`

Tests: see TESTS.

## WHAT

`session_restart.py`:

```python
class RestartResult(NamedTuple):
    """Result of one session restart_closed_sessions tried."""
    folder: str
    session: VSCodeClaudeSession | None = None  # reloaded from the store when restarted
    skip_reason: str = ""                       # set when skipped

def record_restarted(
    outcomes: list[LaunchOutcome] | None, results: Iterable[RestartResult]
) -> None:
    """Record one ``restarted`` outcome per restarted result (reason: its status)."""

def restart_closed_sessions(
    assessments: dict[str, SessionAssessment],
    cached_issues_by_repo: dict[str, dict[int, IssueData]],
    results: list[RestartResult] | None = None,
) -> list[RestartResult]:
```

- `_RestartResult` is renamed to `RestartResult` and gains `folder`.
- `_restart_session` sets `folder=session["folder"]` on every result.
- Add `RestartResult` and `record_restarted` to `__all__`.
- The `restarted`, `outcomes` and `skip_reasons` parameters go.

`cycle.py`:

```python
def _restart_phase(
    assessments: dict[str, SessionAssessment],
    cache: dict[str, dict[int, IssueData]],
    outcomes: list[LaunchOutcome] | None,
    skip_reasons: dict[str, str] | None,
) -> tuple[list[VSCodeClaudeSession], Exception | None]:
    """Run restart; record outcomes and skip reasons even when it raises."""
```

## HOW

`restart_closed_sessions`:
- It reads no caller lists other than `results`.
- The `finally` that saves the branch caches stays.
- `cycle.py` is the only caller that passes `results`. The hub's `_restart` and the reopen use the return value.

`run_launch_cycle` replaces the restart block (the `restart_kwargs`, the `try` / `except` and the `restarted=` list) with:

```python
restarted: list[VSCodeClaudeSession] = []
if rate_limited is None:
    restarted, error = _restart_phase(restart_assessments, cache, outcomes, restart_skip_reasons)
    if error is not None:
        rate_limited = rate_limit_or_raise(error)
        rate_limit_cause = error
```

- The "Restarted: …" logging loop stays in `run_launch_cycle` unchanged, so the output is identical, including on a non-rate-limit error.
- `run_launch_cycle` keeps its `outcomes` and `restart_skip_reasons` parameters, so `interactive_launch.py` does not change.
- `cleanup_stale_sessions` still gets `outcomes` only when it is set.

`interactive_ops._restart`:

```python
results = restart_closed_sessions({session["folder"]: assessment}, cache)
record_restarted(outcomes, results)
result = next(iter(results), None)
if result is not None and result.session is not None:
    return "done"
record_outcome(outcomes, repo, issue, "skipped", result.skip_reason if result else "not restarted")
return "failed"
```

`session_reopen.reopen_closed_session`, the RESTART path:

```python
results = restart_closed_sessions({folder: assessment}, cached_issues_by_repo)
result = next(iter(results), None)
if result is not None and result.session is not None:
    return ReopenResult(True, f"reopened session for #{issue_number}")
return ReopenResult(False, result.skip_reason if result else "not reopened — see hub.log")
```

The reopen records no outcomes, as today.

Text updates:
- `cycle.py`:
  - the comment block before `build_assessments` that names the legacy `active_set` shape for restart: restart consumes the assessments directly, and `active_set` serves only the capacity message
  - "pass cache for staleness checks" at the restart step
  - "Always runs: dry_run=True shows what would be cleaned" at the cleanup step: a dry run lists stale folders and removes the records of missing folders
  - the `run_launch_cycle` docstring entries `cleanup` (otherwise a dry run lists stale folders; orphans are removed either way) and `restart_skip_reasons` (filled from the restart results: `folder -> reason` for each session restart tried and skipped)
- `session_restart.py`: in the `restart_closed_sessions` docstring, replace the docs of the three removed parameters with the doc of `results`:
  - restarted and skipped results are added as each session is tried, so the caller keeps them when a rate limit raises partway
  - move the list of skip reasons there
  - Returns: ``results`` itself, or a new list.

## ALGORITHM

`restart_closed_sessions`:

```
results = [] if results is None else results
for session in stored sessions:
    if _skip_non_restart(session, assessments.get(folder)): continue
    results.append(_restart_session(session, run))   # restarted or skipped
finally: save branch caches
return results
```

`_restart_phase`:

```
results = []
try: restart_closed_sessions(assessments=..., cached_issues_by_repo=cache, results=results)
except Exception as exc: error = exc        # broad: the caller decides via rate_limit_or_raise
record_restarted(outcomes, results)
if skip_reasons is not None: skip_reasons.update({r.folder: r.skip_reason for r in results if r.session is None})
return [r.session for r in results if r.session is not None], error
```

## DATA

- `RestartResult(folder, session, skip_reason)`: a restarted result has `session` (the reloaded stored session); a skipped one has `session=None` and a non-empty `skip_reason`.
- `_restart_phase` returns `(restarted sessions, exception or None)`.

## TESTS

Adapt first. Fakes that wrote to `kwargs["restarted"]`, `kwargs["outcomes"]` or `kwargs["skip_reasons"]` now append `RestartResult(...)` to `kwargs["results"]` and/or return the list.

In `tests/workflows/vscodeclaude/`:
- `test_cycle.py`, `test_cycle_audit.py`: the fakes append restarted results to `kwargs["results"]`.
- `test_cycle_hub.py`:
  - the `restart_skip_reasons` test: the fake appends a skipped result, and the test asserts the sink gets `folder -> reason` and that no `skipped` outcome is recorded
  - the restarted fake
- `test_cycle_outcomes.py`:
  - `TestPassThrough`: restart no longer gets `outcomes`
  - `_restart_records_restarted` becomes a fake that appends results
  - New: restart appends one restarted and one skipped result and then raises `GitHubRateLimitError`. Assert that the `restarted` outcome and the skip reason are recorded and that the cycle raises the rate limit.
  - New: the same with a non-rate-limit error. Outcome and skip reason are recorded, and the error is re-raised.
  - New: restart mocked with `return_value=[]` while it appends to `results`; the cycle reads `results`.
- `test_rate_limit_reraise.py`, `test_session_restart_prepare.py`, `test_session_restart_skip_reasons.py`: assert on the returned or passed `results` (`folder`, `session`, `skip_reason`) instead of `restarted` / `skip_reasons` / `outcomes`. A rate limit partway keeps the results added before it.
- `test_session_restart_closed_sessions.py`:
  - the outcomes class moves to `record_restarted`: one `restarted` outcome per restarted result, none for skipped, `None` records nothing
  - `len(result) == 0` on skipped sessions becomes one skipped result each
  - zombies, holds and other non-restart decisions give no result
- `test_session_restart_lifecycle.py`, `test_session_restart_branch_integration.py`, `test_session_restart_issue_status.py`, `test_closed_issues_integration.py`: assert on `RestartResult` lists.
- `test_cleanup_outcomes.py`: `TestRemoveMissingOnceAcrossCleanupAndRestart` drops `outcomes=` from the restart call; still one `removed_missing` outcome.
- `test_session_reopen.py`:
  - restart mocked to return a restarted result → ok
  - a skipped result → its reason
  - `[]` → `"not reopened — see hub.log"`

Elsewhere:
- `tests/cli/commands/coordinator/test_vscodeclaude_rate_limit.py`: the fake appends to `kwargs["results"]`.
- `tests/hub/core/cycles/test_interactive_reconcile.py`, the `restart_closed_sessions` fake returns a `RestartResult` list. Its test cases:
  - restarted → `"done"` with one `restarted` outcome
  - skipped → `"failed"` with one `skipped` outcome carrying the reason
  - `[]` → `"failed"` with `"not restarted"`

Search `tests/` for `_RestartResult`, `restarted=`, `skip_reasons=` and `kwargs["restarted"]`; none may remain.

Slow or integration tests that exercise this step: none. The `*_integration.py` file names above carry no integration marker that needs external services.
