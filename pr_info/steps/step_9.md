# Step 9 — Interactive reconciler: back-off on the timer path, wake on expiry

Phase 3. See `pr_info/steps/summary.md`, section "3. Interactive reconciler".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_9.md`. Implement step 9 only (steps 1–8 are
> done): tests first, then code, then mypy, ruff and the pytest unit tests of the changed modules.
> One commit.

## Goal
The per-issue back-off from step 8 also governs the timer (fallback) path: it skips backed-off issues
and updates the back-off from its own outcomes. An expired back-off makes the cycle due (`due()`
checks back-off expiry), so the retry does not wait for the next fallback interval.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/cycle.py` — `run_launch_cycle(..., skip_issues=...)`.
- `src/mcp_coder/hub/core/cycles/interactive_launch.py` — `skip_issues` on the timer path,
  `_settle_timer_backoff`, `_next_wake`, `wake_at`.
- `src/mcp_coder/hub/core/scheduler.py` — `due(..., wakes=...)`.
- `src/mcp_coder/hub/core/engine_cycles.py` — `start_due` reads the optional `wake_at()`.
- Tests: the `run_launch_cycle` tests under `tests/workflows/vscodeclaude/` (`skip_issues`);
  `tests/hub/core/cycles/test_interactive_launch.py` (timer-path back-off);
  `tests/hub/core/cycles/test_interactive_reconcile.py` (`wake_at` after a failing requested run);
  `tests/hub/core/test_scheduler.py`, `tests/hub/core/test_engine_cycles.py` (wake).

## WHAT
```python
# workflows/vscodeclaude/cycle.py
def run_launch_cycle(..., skip_issues: Collection[tuple[str, int]] = frozenset()) -> LaunchCycleResult
    # (casefolded repo full name, issue number): no restart, no launch for these issues

# interactive_launch.py (InteractiveLaunchCycle)
self._next_wake: datetime | None
def _settle_timer_backoff(self, retried: Mapping[IssueKey, OpKind],
                          outcomes: Sequence[LaunchOutcome], registry, now) -> None  # timer path
def wake_at(self) -> datetime | None   # returns self._next_wake (one attribute read, thread-safe)

# scheduler.py
def due(..., min_gaps=None, wakes: Mapping[str, datetime | None] | None = None) -> list[str]
```

## HOW
- Timer path honours the back-off: it passes `skip_issues={(repo.casefold(), n) for (repo, n), b in
  self._backoff.items() if b.retry_at > now}` to `run_launch_cycle`, which drops those sessions from
  `restart_assessments` and those issues from the issues `_launch_for_repos` sees (a filtered copy of
  the launch cache; assessments, cleanup and housekeeping keep the full cache). Default
  `frozenset()` keeps the CLI call shape unchanged.
- Timer path updates the back-off from its own outcomes, as `_run_op` does
  (`_settle_timer_backoff(retried, outcomes, registry, now)`):
  - `retried` = the keys whose back-off had expired at run start (`retry_at <= now`, so not in
    `skip_issues`) **and** that `plan_ops(rows, ..., backoff={}, now)` plans from the run's
    `STATUS_ROWS` — the retries this run attempts, with their op kind.
  - success: the run's outcomes hold a `started` / `restarted` / `deleted` / `removed_missing`
    outcome for the key (canonical key via the registry) → `self._backoff.pop(key)`.
  - otherwise failure → `self._backoff[key] = next_backoff(self._backoff[key], now)` (failures + 1,
    longer delay) — except a `launch` key when the run recorded a repo-level `at capacity` outcome
    for its repo (capacity is not a failure, as `"capacity"` in `_run_op`; entry kept as is).
  - expired keys that are not planned any more (row gone, issue closed) are popped, so they stop
    waking the cycle.
  On a rate limit (partial run) the back-off is left unchanged.
- Retry of an expired back-off: at the end of every run (both paths) the cycle sets
  `self._next_wake = min(b.retry_at for b in self._backoff.values() if b.retry_at > now)` (else
  `None`). `CycleRunner.start_due` passes `wakes = {name: cycle.wake_at()}` (cycles without
  `wake_at` → `None`) to `due()`; an item whose wake time is `<= now` is due like a request (the gap
  applies, no debounce) and starts as a requested run, so `plan_ops` includes the expired key. A
  back-off that run renews wakes again; one it clears or no longer plans stops waking.

## ALGORITHM
```
# scheduler.due, per item (added to step 3's rule)
wake = (wakes or {}).get(name)
wake_due = wake is not None and wake <= now \
           and (state.last_started is None or now >= state.last_started + gap)
if timer_due or req_due or wake_due: names.append(name)

# InteractiveLaunchCycle timer path
skip = {(repo.casefold(), n) for (repo, n), b in self._backoff.items() if b.retry_at > now}
retried = {op.key: op.kind for op in plan_ops(rows, issues, order, canonical, {}, now)
           if op.key in self._backoff and self._backoff[op.key].retry_at <= now}
result = self._launch(..., skip_issues=skip)
if not rate_limited: self._settle_timer_backoff(retried, outcomes, registry, now)
self._next_wake = earliest future retry_at or None
```

## DATA
- `self._next_wake: datetime | None` — earliest future `retry_at`, recomputed at the end of each run.

## Tests (write first)
- `run_launch_cycle` tests: a session / eligible issue in `skip_issues` is neither restarted nor
  launched; its cleanup and the other issues are unaffected.
- `test_interactive_launch.py`:
  - timer run with no back-off → injected `launch` gets `skip_issues=frozenset()`;
  - timer run skips an issue in back-off: the injected `launch` gets `skip_issues` with that key while
    `retry_at > now`, and without it once expired;
  - an expired key retried by the timer run whose fake `launch` records no success outcome →
    back-off renewed with `failures` + 1 and a later `retry_at`; the same retry with a `started` /
    `restarted` outcome → entry removed; a launch key with a repo-level `at capacity` outcome → entry
    unchanged; an expired key no longer planned → entry removed.
- `test_interactive_reconcile.py`: `wake_at()` is the earliest future `retry_at` after a failing
  requested run, `None` once the back-off is cleared.
- `test_scheduler.py`: a wake time `<= now` makes the item due (gap respected, no debounce); a future
  wake or `None` does not.
- `test_engine_cycles.py`: an expired back-off makes the cycle due — a `FakeCycle` with `wake_at()`
  returning a past time starts a run with `ctx.requested is True`; a future time does not.

## Checks
mypy, ruff, pytest (unit filter) on the changed test files.
