# Step 8 — Interactive reconciler: the requested-run path

Phase 3. See `pr_info/steps/summary.md`, section "3. Interactive reconciler".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`. Implement step 8 only (steps 1–7 are
> done): tests first, then code, then mypy, ruff and the pytest unit tests of the changed modules.
> One commit.

## Goal
A requested run of `InteractiveLaunchCycle` acts per issue on the planned operations, each
re-assessed under the locks; the timer run stays the full `run_launch_cycle` fallback (housekeeping).
Outcomes accumulate across runs and expire; failures back off per issue. Both paths honour the
back-off, and an expired back-off makes the cycle due (`due()` checks back-off expiry).

## WHERE
- `src/mcp_coder/hub/core/cycles/interactive_launch.py`
- `src/mcp_coder/hub/core/interactive.py` — small `sessions_lock(stop, poll)` context manager;
  `session_change_locks` reuses it (same behaviour).
- `src/mcp_coder/workflows/vscodeclaude/cycle.py` — `run_launch_cycle(..., skip_issues=...)`.
- `src/mcp_coder/hub/core/scheduler.py` — `due(..., wakes=...)`.
- `src/mcp_coder/hub/core/engine_cycles.py` — `start_due` reads the optional `wake_at()`.
- New `tests/hub/core/cycles/test_interactive_reconcile.py`; `tests/hub/core/cycles/test_interactive_launch.py`
  (outcome accumulation and back-off on the timer path); `tests/hub/core/test_interactive.py`
  (`sessions_lock`); `tests/hub/core/test_scheduler.py`, `tests/hub/core/test_engine_cycles.py`
  (wake); the `run_launch_cycle` tests under `tests/workflows/vscodeclaude/` (`skip_issues`).

## WHAT
```python
# interactive.py
@contextmanager
def sessions_lock(stop: threading.Event | None = None, poll: float = LOCK_POLL) -> Iterator[bool]
    """Hold SESSIONS_LOCK; with stop, wait in poll-second steps and yield False once stop is set."""

# interactive_launch.py (InteractiveLaunchCycle)
OUTCOME_TTL_FACTOR = 2          # outcomes expire after 2 × interval (< STALE_FACTOR 3)
self._outcome_facts: RowFactMap  # replaces _last_facts; accumulated per issue
self._backoff: dict[IssueKey, Backoff]

def run(self, ctx: CycleContext) -> CycleResult           # dispatches on ctx.requested
def _reconcile(self, ctx: CycleContext) -> CycleResult     # requested run
def _run_op(self, op: Op, ctx, config, cache, occupied: int,
            outcomes: list[LaunchOutcome]) -> OpResult     # one operation under the locks
def _merge_outcomes(self, outcomes, registry, now) -> RowFactMap
def _settle_timer_backoff(self, retried: Mapping[IssueKey, OpKind],
                          outcomes: Sequence[LaunchOutcome], registry, now) -> None  # timer path
def wake_at(self) -> datetime | None   # returns self._next_wake (one attribute read, thread-safe)

OpResult = Literal["done", "failed", "skipped", "capacity"]

# workflows/vscodeclaude/cycle.py
def run_launch_cycle(..., skip_issues: Collection[tuple[str, int]] = frozenset()) -> LaunchCycleResult
    # (casefolded repo full name, issue number): no restart, no launch for these issues

# scheduler.py
def due(..., min_gaps=None, wakes: Mapping[str, datetime | None] | None = None) -> list[str]
```

## HOW
- `run`: `if not ctx.requested:` today's full path (unchanged apart from `_merge_outcomes`), else
  `_reconcile`. `_carry_over` returns the accumulated facts (expired ones dropped). The timer path
  additionally settles the back-off of the keys it retried (see below).
- `_reconcile` imports and reuses: `plan_ops`, `next_backoff` (`interactive_plan`);
  `build_assessments`, `stamp_inactive_since`, `append_assessment_audit`, `occupied_count`
  (`workflows.vscodeclaude.assessment`, step 6 — the same grace-aware count the timer path uses); `cleanup_session` (`cleanup`); `restart_closed_sessions`
  (`session_restart`); `process_eligible_issues` (`eligible_launch`); `snapshot_cache`,
  `session_change_locks`, `sessions_lock` (`..interactive`); `DETECTION_LOCK`; the `STATUS_ROWS_KEY`
  from step 4.
- Locks: one short `session_change_locks(ctx.stop)` block for the all-sessions assessment + stamping;
  then **per operation** `sessions_lock(ctx.stop)` with `DETECTION_LOCK` only around that operation's
  `build_assessments([session], ...)` — never a lock across the batch, so the sessions poll and the
  hub's reopen don't wait for long batches.
- Per-issue gap: an operation whose fresh assessment is `signals.within_grace` is skipped (not a
  failure) — covers the grace after any launch/restart/reopen, including user actions, because it is
  measured from the record's `started_at` / `restarted_at`.
- Each session operation acts only if the fresh decision still matches (cleanup: DELETE /
  REMOVE_MISSING; restart: RESTART); otherwise `"skipped"`.
- Launch: skip when the store has any session for the key (repo casefold + number); with
  `occupied >= max_sessions` record one repo-level `skipped` outcome `at capacity (n/max)` and stop
  launching (`"capacity"`). Restarts are not capacity-gated but increase `occupied`; a start
  increases it too.
- Failure (`"failed"`): restart not restarted (record `skipped` with `skip_reasons[folder]`), cleanup
  returning `"skipped"`, launch without a `started` outcome (record `skipped` "session not started —
  see hub.log"). → `self._backoff[key] = next_backoff(...)`. `"done"` → `self._backoff.pop(key, None)`.
- Timer path honours the back-off: it passes `skip_issues={(repo.casefold(), n) for (repo, n), b in
  self._backoff.items() if b.retry_at > now}` to `run_launch_cycle`, which drops those sessions from
  `restart_assessments` and those issues from the issues `_launch_for_repos` sees (a filtered copy of
  the launch cache; assessments, cleanup and housekeeping keep the full cache). Default
  `frozenset()` keeps the CLI call shape unchanged.
- Timer path updates the back-off from its own outcomes, as `_run_op` does
  (`_settle_timer_backoff(retried, outcomes, now)`):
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
- Rate limit (`GitHubRateLimitError`) stops the batch; the result carries it with the facts so far.
- Audit: `append_assessment_audit(assessments, store_sessions)` only when stamped or any op was
  `"done"`.
- Every run (both paths) returns `LAUNCH_CAPACITY` stamped `now`; the requested path uses
  `LaunchCapacity(occupied, max_sessions)`.
- `self._log.emit(outcomes, partial=...)` as the timer path does.
- Batch housekeeping (`.to_be_deleted` retry, orphan warnings) stays in the timer path only.

## ALGORITHM
```
delivered = _delivered(ctx); if not delivered: return carry_over
ops = plan_ops(rows(STATUS_ROWS_KEY), ctx.snapshot.issues, order(delivered), registry.canonical_key, self._backoff, now)
with session_change_locks(ctx.stop) as held:          # short: one detection + stamping
    if not held: return carry_over
    store = load_store()["sessions"]; cache = snapshot_cache(snapshot, registry, store)
    assessments = build_assessments(store, cache, fetch_missing=False, decision_log_level=DEBUG)
    stamped = stamp_inactive_since(assessments)
occupied = occupied_count(assessments); done_any = False
for op in ops (stop checked):  r = _run_op(...); update backoff/occupied; break on "capacity" for launches
if stamped or done_any: append_assessment_audit(assessments, store)
return CycleResult(facts=_merge_outcomes(...), global_facts={LAUNCH_CAPACITY: Fact(LaunchCapacity(occupied, max), now)})
```

## DATA
- `self._outcome_facts: dict[IssueKey, Fact[tuple[LaunchOutcome, ...]]]` — new outcomes of a key
  replace its fact (stamped `now`); facts older than `OUTCOME_TTL_FACTOR * self.interval` are dropped.
- `self._backoff: dict[IssueKey, Backoff]`.
- `self._next_wake: datetime | None` — earliest future `retry_at`, recomputed at the end of each run.

## Tests (write first) — `test_interactive_reconcile.py`, vscodeclaude calls monkeypatched
- no delivered repos / locks not taken → carry-over;
- cleanup op: fresh DELETE → `cleanup_session` called; fresh decision now SKIP → not called;
- restart op: within grace → skipped, no back-off; success → backoff cleared; skip reason → `skipped`
  outcome + back-off; backed-off key not planned until `retry_at`;
- launch op: capacity reached (counting a within-grace session) → no launch, `at capacity` outcome;
  existing session in store for the key → no launch; success increments occupied for the next launch;
- `DETECTION_LOCK` is not held while `process_eligible_issues` / `restart_closed_sessions` run
  (assert `DETECTION_LOCK.locked()` is False inside the fakes); `SESSIONS_LOCK` is held;
- audit appended only when stamped or acted;
- rate limit in an op → result has `rate_limit`, later ops not run;
- outcomes accumulate across two runs and expire after `2 × interval` (fake clock via
  monkeypatched `datetime` or injected `now` helper);
- timer run (`requested=False`) still calls the injected `launch` (full cycle); with no back-off it
  gets `skip_issues=frozenset()`;
- timer run skips an issue in back-off: the injected `launch` gets `skip_issues` with that key while
  `retry_at > now`, and without it once expired;
- timer-path back-off update: an expired key retried by the timer run whose fake `launch` records no
  success outcome → back-off renewed with `failures` + 1 and a later `retry_at`; the same retry with
  a `started` / `restarted` outcome → entry removed; a launch key with a repo-level `at capacity`
  outcome → entry unchanged; an expired key no longer planned → entry removed;
- `wake_at()` is the earliest future `retry_at` after a failing run, `None` once the back-off is
  cleared.
- `run_launch_cycle` tests: a session / eligible issue in `skip_issues` is neither restarted nor
  launched; its cleanup and the other issues are unaffected.
- `test_scheduler.py`: a wake time `<= now` makes the item due (gap respected, no debounce); a future
  wake or `None` does not.
- `test_engine_cycles.py`: an expired back-off makes the cycle due — a `FakeCycle` with `wake_at()`
  returning a past time starts a run with `ctx.requested is True`; a future time does not.
- `test_interactive.py`: `sessions_lock` yields False once stop is set while another thread holds it.

## Checks
mypy, ruff, pytest (unit filter) on the changed/new test files.
