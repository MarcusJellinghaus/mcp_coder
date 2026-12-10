# Step 8 — Interactive reconciler: the requested-run path

Phase 3. See `pr_info/steps/summary.md`, section "3. Interactive reconciler".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`. Implement step 8 only (steps 1–7 are
> done): tests first, then code, then mypy, ruff and the pytest unit tests of the changed modules.
> One commit. Timer-path back-off and the wake on back-off expiry are step 9 — not here.

## Goal
A requested run of `InteractiveLaunchCycle` acts per issue on the planned operations, each
re-assessed under the locks; the timer run stays the full `run_launch_cycle` fallback (housekeeping).
Outcomes accumulate across runs (both paths) and expire; failures back off per issue. In this step
the back-off is applied and updated **on the requested path only** (`plan_ops` skips backed-off
keys); the timer path ignores it until step 9.

## WHERE
- `src/mcp_coder/hub/core/cycles/interactive_launch.py`
- `src/mcp_coder/hub/core/interactive.py` — small `sessions_lock(stop, poll)` context manager;
  `session_change_locks` reuses it (same behaviour).
- New `tests/hub/core/cycles/test_interactive_reconcile.py`;
  `tests/hub/core/cycles/test_interactive_launch.py` (outcome accumulation on the timer path);
  `tests/hub/core/test_interactive.py` (`sessions_lock`).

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

OpResult = Literal["done", "failed", "skipped", "capacity"]
```

## HOW
- `run`: `if not ctx.requested:` today's full path (unchanged apart from `_merge_outcomes`), else
  `_reconcile`. `_carry_over` returns the accumulated facts (expired ones dropped).
- `_reconcile` imports and reuses: `plan_ops`, `next_backoff` (`interactive_plan`);
  `build_assessments`, `stamp_inactive_since`, `append_assessment_audit`, `occupied_count`
  (`workflows.vscodeclaude.assessment`, step 6 — the same grace-aware count the timer path uses);
  `cleanup_session` (`cleanup`); `restart_closed_sessions` (`session_restart`);
  `process_eligible_issues` (`eligible_launch`); `snapshot_cache`, `session_change_locks`,
  `sessions_lock` (`..interactive`); `DETECTION_LOCK`; the `STATUS_ROWS_KEY` from step 4.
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
- `self._backoff: dict[IssueKey, Backoff]` (written by the requested path only in this step).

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
- timer run (`requested=False`) still calls the injected `launch` (full cycle); its outcomes are
  merged into the accumulated facts (`test_interactive_launch.py`).
- `test_interactive.py`: `sessions_lock` yields False once stop is set while another thread holds it.

## Checks
mypy, ruff, pytest (unit filter) on `tests/hub/core/cycles/test_interactive_reconcile.py`,
`tests/hub/core/cycles/test_interactive_launch.py`, `tests/hub/core/test_interactive.py`.
