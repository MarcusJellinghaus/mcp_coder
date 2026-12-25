# Step 4 — Wire the skip check and the save into `coordinator --all`

## LLM prompt

> Read `pr_info/steps/summary.md` (Part 2, "CLI wiring stays thin") and this file. Implement step 4 only, test first: add the conftest fixture, write `tests/cli/commands/coordinator/test_commands_budget.py`, see it fail, then change `execute_coordinator_run`. Don't touch `run_dispatch_cycle`. One commit.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/commands.py`
- `tests/cli/commands/coordinator/conftest.py`
- New: `tests/cli/commands/coordinator/test_commands_budget.py` (don't grow `test_commands.py`, which is near the 750-line limit)

## WHAT

```python
# commands.py — new imports
from datetime import UTC, datetime
from ....mcp_workspace_github import get_rate_limit_status
from ....workflows.coordinator.run_budget import (
    budget_state_path, load_budget_state, save_run_budget, skip_until,
)

def _skipped_by_budget(now: datetime) -> bool:
    """Log the skip line and return True when the saved budget says the run is not due."""

def _save_budget(started_at: datetime, rate_limit: GitHubRateLimitError | None) -> None:
    """Save the run's budget state; a failure is only logged."""
```

## HOW

- `started_at = datetime.now(UTC)` as the first statement inside the `try` of `execute_coordinator_run`.
- After the repo list is validated (config errors and an empty repo list still exit 1) and **before** `get_jenkins_credentials()`:
  `if args.all and not args.force_refresh and _skipped_by_budget(started_at): return 0`.
- Wrap only the `run_dispatch_cycle(...)` call:

```python
rate_limit = None
try:
    result = run_dispatch_cycle(...)
except Exception as exc:
    rate_limit = as_rate_limit(exc)
    raise
finally:
    if args.all:
        _save_budget(started_at, rate_limit)
```

```python
def _save_budget(started_at: datetime, rate_limit: GitHubRateLimitError | None) -> None:
    """Save the run's budget state; a failure is only logged."""
    try:
        save_run_budget(budget_state_path(), started_at=started_at,
                        seen=get_rate_limit_status(), rate_limit=rate_limit,
                        now=datetime.now(UTC))
    except Exception as exc:  # pylint: disable=broad-exception-caught  # a failed save must not replace the run's error or exit code
        logger.info("Coordinator budget state not saved: %s", exc)
```

- The broad `except` covers everything in the save, including `get_rate_limit_status()`, `budget_state_path()` and building the JSON, not only the `OSError` that `save_run_budget` already handles. So a failed save changes neither the exit code nor the original error: an exception from `run_dispatch_cycle` still reaches the outer handlers unchanged, and a normal result still decides the exit code.

- The three outer handlers stay unchanged; every rate limit passes the inner `except` first, so each of them gets its `paused_until` saved. `STARTED_LABEL_RATE_LIMITED` returns normally (`result.failed` → exit 1), so its records are saved without a pause.
- `--repo` (`args.all` false) never calls load or save.
- Update the `execute_coordinator_run` docstring: exit 0 also for a run skipped by the budget.

## ALGORITHM

```
_skipped_by_budget(now):
    skip = skip_until(load_budget_state(budget_state_path(), now), now)
    if skip is None: return False
    reason, until = skip
    logger.log(OUTPUT, "%s, coordinator run skipped; next run not before %s", reason, f"{until:%Y-%m-%d %H:%M:%S %Z}")
    return True
```

## DATA

- Exit codes unchanged, plus 0 for a budget skip.
- Skip line, e.g. `GitHub rate limit pause, coordinator run skipped; next run not before 2026-12-25 23:35:00 UTC`.

## TESTS

`conftest.py`: an autouse fixture `_budget_state_in_tmp` that patches `mcp_coder.cli.commands.coordinator.commands.budget_state_path` → `tmp_path / "coordinator_budget.json"` and `...commands.get_rate_limit_status` → `{}`, and yields the path. This works like `_dispatch_lock_in_tmp` and keeps every existing `--all` test off the real `~/.mcp_coder`.

`test_commands_budget.py`: patch config / Jenkins as `test_commands_dispatch_lock.py` does, and patch `commands.run_dispatch_cycle`.

- `run_dispatch_cycle` raises `GitHubRateLimitError(reset_at=now + 10 min)` → exit 0, file has `paused_until`. Second `--all` run → exit 0, one skip line; `get_jenkins_credentials`, `JenkinsClient` and `run_dispatch_cycle` not called, even with full-budget records.
- The same for a `ValueError` wrapping a rate limit (`__cause__`) and for an unexpected `Exception` that is a rate limit.
- A rate limit without a reset time → `paused_until` = now + 5 min (± a few seconds).
- After `paused_until` (file written with a past pause) → normal run.
- Full budget saved by a first run → a second run right after is not skipped.
- Low budget (e.g. `core` 500/5 000) in the file, start just now → skipped; start 4 min ago → runs.
- Missing / broken file → normal run.
- `--repo`: a file with an active pause doesn't skip; after a run with records and a rate limit the file is unchanged / not created.
- `--all --force-refresh` with an active pause → runs; without a rate limit it keeps the old `paused_until` and the unexpired record of an unseen resource.
- A run where `get_rate_limit_status` returns `{}` and no rate limit occurs (e.g. lock skipped) → file untouched.
- `STARTED_LABEL_RATE_LIMITED` (`DispatchCycleResult(started=1, failed=True)` with `core` records) → exit 1, records saved, no `paused_until`.
- Save fails (`save_run_budget`'s target is a directory) → exit code as without the failure.
- `get_rate_limit_status()` raises a non-`OSError` (e.g. `RuntimeError`), parametrized over the run outcome: a normal run → exit 0; `run_dispatch_cycle` raises `GitHubRateLimitError` → exit 0 and the rate-limit stop line, not the `RuntimeError`; `run_dispatch_cycle` raises `JenkinsError` → exit 1 with the Jenkins message. In each case an INFO line says the state was not saved.
- A `JenkinsError` after GitHub records were seen → exit 1, file saved.

Run the whole `tests/cli/commands/coordinator/` folder (unit filter): the existing tests must pass with the new autouse fixture.

Slow / integration tests: none (`tests/cli/commands/coordinator/test_integration.py` needs Jenkins; not about this change).
