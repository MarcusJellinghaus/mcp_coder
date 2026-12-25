# Step 3 — `run_budget.py`: load, skip decision, save

## LLM prompt

> Read `pr_info/steps/summary.md` (Part 2) and this file. Implement step 3 only, test first: write `tests/workflows/coordinator/test_run_budget.py`, see it fail, then write `src/mcp_coder/workflows/coordinator/run_budget.py`. Do not wire it into the CLI yet (step 4). Use `workflows/coordinator/repo_alerts.py` as the model for the tolerant state file. One commit.

## WHERE

- New: `src/mcp_coder/workflows/coordinator/run_budget.py`
- New: `tests/workflows/coordinator/test_run_budget.py`

## WHAT

```python
STATE_FILE_NAME = "coordinator_budget.json"
MAX_AHEAD = timedelta(minutes=65)         # later reset / paused_until = broken file
BASE_INTERVAL = timedelta(minutes=1)      # schedule of the coordinator job
JITTER = timedelta(seconds=30)            # schedule jitter that must not cost an extra run

class BudgetState(NamedTuple):
    started_at: datetime                   # UTC-aware start of the last saved run
    records: Mapping[str, RateLimitStatus] # only COUNTED_RESOURCES
    paused_until: datetime | None          # UTC-aware

def budget_state_path() -> Path: ...       # get_user_app_data_dir("mcp_coder") / STATE_FILE_NAME
def load_budget_state(path: Path, now: datetime) -> BudgetState | None: ...
def skip_until(state: BudgetState | None, now: datetime) -> tuple[str, datetime] | None: ...
def save_run_budget(
    path: Path,
    *,
    started_at: datetime,
    seen: Mapping[str, RateLimitStatus],
    rate_limit: GitHubRateLimitError | None,
    now: datetime,
) -> None: ...
```

## HOW

- Imports: `COUNTED_RESOURCES`, `RATE_LIMIT_PAUSE`, `as_utc`, `lowest_ratio`, `stretch_factor` from `...workflow_utils.rate_budget` (`as_utc` and `RATE_LIMIT_PAUSE` moved there in step 2, so the hub and the coordinator share one pause rule); `GitHubRateLimitError`, `RateLimitStatus` from `...mcp_workspace_github`; `write_text` from `...utils.fs`; `get_user_app_data_dir` from `...utils.user_app_data`.
- No `argparse`, no `hub` import, no local copy of `as_utc` or `RATE_LIMIT_PAUSE`.
- `as_utc` is used for everything read back and for `rate_limit.reset_at`.
- JSON layout: `{"started_at": iso, "paused_until": iso | null, "records": {"core": {"limit", "remaining", "used", "reset_at", "observed_at"}, ...}}`, written with `write_text`. A half-written file fails `json.loads` and reads as broken.

## ALGORITHM

```
load_budget_state:
    parse JSON; any OSError / ValueError / KeyError / TypeError → None
    records = {name: RateLimitStatus(...)} for name in COUNTED_RESOURCES present
    if any of limit / remaining / used is not an int, or is a bool: return None
        # RateLimitStatus does not validate; a str / float / null would crash skip_until
    if started_at > now or paused_until > now + MAX_AHEAD
       or any record.reset_at > now + MAX_AHEAD: return None
    return BudgetState(...)

skip_until:
    if state is None: return None
    times, reason = [], None
    if paused_until and paused_until > now: times += [paused_until]; reason = "GitHub rate limit pause"
    low = lowest_ratio(state.records, now)        # None: no record known → factor 1, no budget time
    if low is not None:
        name, current = low
        factor = stretch_factor(state.records, now)
        budget_time = None
        if factor is None: budget_time = current.reset_at
        elif factor > 1 and now - started_at < factor * BASE_INTERVAL - JITTER: budget_time = started_at + factor * BASE_INTERVAL
        if budget_time is not None:
            times += [budget_time]
            reason = reason or f"GitHub budget low ({name} {current.remaining}/{current.limit})"
    return (reason, max(times)) if times else None

save_run_budget:
    records = {n: seen[n] for n in COUNTED_RESOURCES if n in seen}
    if not records and rate_limit is None: return            # nothing seen: file untouched
    old = load_budget_state(path, now)
    keep each old record whose name is not in records and whose reset_at > now
    new_pause = None if rate_limit is None else (as_utc(reset_at) if reset_at else now + RATE_LIMIT_PAUSE)
    if old has paused_until > now: new_pause = max(old.paused_until, new_pause or old.paused_until)
    write JSON (mkdir parents); except OSError: logger.info("... not saved to %s: %s")
```

## DATA

- `load_budget_state` → `BudgetState | None` (`None` = normal run).
- `skip_until` → `(reason, next_run_utc)` or `None` (= run). With factor 1 and no active pause it always returns `None`.
- `save_run_budget` → `None`; never raises for file errors.

## TESTS

Write first, in `tests/workflows/coordinator/test_run_budget.py` (paths under `tmp_path`, fixed UTC `NOW`):

- Tiers, parametrized: ≥ 50 % → run right after the last start; ≥ 20 % → skip at +60 s, run at +90 s and +120 s; ≥ 5 % → skip at +180 s, run at +210 s / +240 s; < 5 % → skip until the lowest resource's reset, run after it.
- Jitter: factor 2 run at start + 115 s → run (no extra skipped minute).
- Active `paused_until` with full budget → skip, reason "GitHub rate limit pause", next run = `paused_until`. Expired pause → run.
- Next run is the latest of the times that apply (pause + low budget).
- No record known (`records` empty, or only `limit <= 0` records): no pause → `None` (run); active pause → skip with reason "GitHub rate limit pause", next run = `paused_until`. No exception.
- Load: missing file, invalid JSON, wrong types, truncated JSON → `None`. Wrong field types, parametrized: `"limit": "5000"`, `"remaining": 4000.0`, `"used": null`, `"limit": true` → `None`, and `skip_until(None, now)` runs without an exception. Start in the future, reset or `paused_until` > 65 min ahead → `None`. Times read back UTC-aware.
- Save: nothing seen and no rate limit → file not created / unchanged. Rate limit with `reset_at` → `paused_until` = `reset_at`; without → `now + 5 min`. Old active pause and a run without a rate limit → pause kept. Old and new pause → the later is kept. Unseen resource with an unexpired old record → kept; an expired one → dropped. Unwritable path (e.g. `path` is a directory) → no exception, INFO logged.
- Round trip: save then load gives the same state.

Slow / integration tests: none.
