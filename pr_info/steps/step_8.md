# Step 8 — `run_launch_cycle(log_level=...)`

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 8** as described in `pr_info/steps/step_8.md`. Write the tests first, then thread one level through the cycle, `cleanup_stale_sessions` and `process_eligible_issues`. With `log_level=None`, every level stays as today. Run all checks. One commit.

## Goal

The hub runs the cycle every 3 minutes (F1, #1572) and passes `logging.DEBUG`. The decision lines, the four summary lines and the two per-session lines must then be logged at that level.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cycle.py`
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py`
- `src/mcp_coder/workflows/vscodeclaude/session_launch.py`
- `tests/workflows/vscodeclaude/test_cycle_hub.py`, `tests/workflows/vscodeclaude/test_cleanup.py`, `tests/workflows/vscodeclaude/test_session_launch_process_issues.py`

## WHAT

```python
# cycle.py
def run_launch_cycle(..., enabled_repos=None, log_level: int | None = None) -> LaunchCycleResult
def _log_started_sessions(started, level: int = OUTPUT) -> None
def _launch_for_repos(..., missing_cache_level=logging.ERROR, summary_level: int = OUTPUT, log_level: int | None = None) -> None

# cleanup.py
def cleanup_stale_sessions(..., *, exclude_repos=frozenset(), log_level: int | None = None)

# session_launch.py
def process_eligible_issues(..., skip_github_install=False, log_level: int | None = None)
```

## HOW

- In `run_launch_cycle`, set `summary_level = OUTPUT if log_level is None else log_level`. It covers "Restarted: …", "Started N new session(s)" (both call sites of `_log_started_sessions`), the at-capacity line and "No new sessions started (active: N/M)".
- When `log_level is not None`, add `assess_kwargs["decision_log_level"] = log_level`. The CLI path still passes no keyword arguments to `build_assessments`.
- Pass `log_level` to `cleanup_stale_sessions` and, through `_launch_for_repos`, to `process_eligible_issues`, **only when not `None`**. The CLI call shapes stay unchanged.
- In `cleanup_stale_sessions`, the SKIP branch logs `logger.log(logging.WARNING if log_level is None else log_level, "Skipping (%s): %s", ...)`. The `print(...)` lines are unchanged.
- In `process_eligible_issues`, the no-branch skip logs `logger.log(logging.ERROR if log_level is None else log_level, "Issue #%d at %s has no linked branch - skipping", ...)`.

## ALGORITHM

```
summary_level = OUTPUT if log_level is None else log_level
if log_level is not None: assess_kwargs["decision_log_level"] = log_level; extra = {"log_level": log_level} else extra = {}
cleanup_stale_sessions(..., **extra)            # plus exclude_repos when non-empty (step 7)
logger.log(summary_level, "Restarted: ...")     # per restarted session
_launch_for_repos(..., summary_level=summary_level, log_level=log_level) -> process_eligible_issues(..., **extra)
on launch-phase rate limit: _log_started_sessions(total_started, summary_level); raise
```

## Tests (write first)

- `test_cycle_hub.py`, with the collaborators mocked on `cycle`:
  - `log_level=logging.DEBUG`:
    - `build_assessments` receives `decision_log_level=logging.DEBUG`.
    - The "Restarted:", "Started 1 new session(s):", "at capacity" and "No new sessions started" records each have level DEBUG. Use separate runs for the capacity cases.
    - `cleanup_stale_sessions` and `process_eligible_issues` receive `log_level=logging.DEBUG`.
  - `log_level=None`:
    - The same summary records have level `OUTPUT`.
    - `build_assessments` is called without `fetch_missing` / `decision_log_level`.
    - `cleanup_stale_sessions` and `process_eligible_issues` get no `log_level` keyword.
- `test_cleanup.py`: a SKIP session with `log_level=logging.DEBUG` → the "Skipping (" record is DEBUG. Without it, the record is WARNING.
- `test_session_launch_process_issues.py`: a status-07 issue without a linked branch and `log_level=logging.DEBUG` → the "has no linked branch" record is DEBUG. Without it, the record is ERROR. Reuse the file's existing setup (`patch_branch_cache` with `branch=None`).

## DATA

No new data. The return values are unchanged.
