# Step 5 — Hold `dispatch_delay_seconds` after the last dispatch

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_5.md`). TDD: update / write the tests first, then the code. Run
> `run_format_code`, pylint, mypy and the fast pytest run; all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/coordinator/cycle.py` — modify the dispatch loop of `run_dispatch_cycle`
- `tests/cli/commands/coordinator/test_commands_capacity_gate.py` — update
- `tests/workflows/coordinator/test_cycle.py` — add hold tests
- `docs/repository-setup/jenkins.md` — "Delay between starts"

## WHAT

No new functions. `run_dispatch_cycle` keeps its signature and return type.

## HOW

- Replace the early `return DispatchCycleResult(started=started, failed=True)` of the
  `STARTED_LABEL_RATE_LIMITED` branch by `failed = True; pending = repo; break`
  (`started` is still not incremented for it; no cache update, as today).
- After the `try/finally` (not inside `finally`), one tail line:
  `if pending is not None: _wait(delay, stop)`.
- `_wait` returns at once when `stop` is set → no wait when stopping. An exception
  propagating skips the tail.
- Fail-fast `except` (a `dispatch_workflow` error that is not a rate limit): replace its
  `return DispatchCycleResult(started=started, failed=True)` by
  `failed = True; pending = repo; break` after the existing ERROR log. `dispatch_workflow`
  can raise after `start_job` succeeded (a `get_job_status` failure, a label-swap error
  that is not a rate limit), so a Jenkins job may have started; the cycle cannot tell,
  so it holds the delay. (Before this dispatch `pending` was None — the re-check of the
  previous start had run — so `pending = repo` refers only to this attempt.)
- Reword the loop comment "so none after the last dispatch" → the delay before the next
  attempt; after the last start the tail holds the delay so the next cycle (same or other
  driver) sees the build after Jenkins' quiet period.
- Final return: `DispatchCycleResult(started=started, failed=failed, stopped=stopped)`.

## ALGORITHM

```
failed = False
try: for issue, repo in work: ... (unchanged, except:)
       if result is STARTED_LABEL_RATE_LIMITED: failed = True; pending = repo; break
     except Exception as e (fail-fast): raise_if_rate_limited(e); ERROR log; failed = True; pending = repo; break
finally: _log_skipped_issues(skipped)
if pending is not None: _wait(delay, stop)     # hold after the last start
return DispatchCycleResult(started, failed, stopped)
```

`pending` is reset after each re-check, so the tail waits only if no delay has run since
the last start.

## DATA

Unchanged `DispatchCycleResult`.

## Tests

`test_commands_capacity_gate.py` (events from the `env` fixture):

- Rename `test_one_sleep_between_two_starts_none_after_last` →
  `test_sleep_between_starts_and_after_last`; expect a trailing `("sleep", 15)`.
- Add the trailing `("sleep", 15)` where the last event is a started dispatch:
  `test_recheck_uses_previous_job_then_dispatches_other_job`,
  `test_blocked_job_skipped_without_taking_pending_delay`,
  `test_recheck_runs_before_trust_gate_of_untrusted_issue`.
- Unchanged: `test_recheck_finds_waiting_build_blocks_rest_of_job`,
  `test_not_started_sets_no_delay` (no job started last → no hold).
- `TestDelayConfig.test_configured_delay_is_slept`: `call_args_list == [call(30), call(30)]`.
- Run all coordinator tests; update only further sleep assertions that fail (fail-fast
  tests now see the hold after the failing dispatch), and list them in the commit message.

`test_cycle.py` (`TestHold`, `_no_dispatch_sleep` fixture, `delay=15` via a run
parameter):

- One started dispatch → `sleep` called once with 15, after `dispatch_workflow`.
- `STARTED_LABEL_RATE_LIMITED` → `failed is True`, `sleep(15)` called once, no cache update.
- Only `NOT_STARTED` → no sleep.
- `stop` set during a started dispatch: two work items, a real `threading.Event` set in
  the `dispatch` side effect of the first; `cycle._wait` patched with a side effect that
  calls the real `_wait` and records its return value → `_wait` called exactly once,
  with `(15, stop)`, and that call returned True (a set
  event returns at once, no 15 s wait); `sleep` not called; `stopped is True`,
  `started == 1`, the second item not dispatched. Fails if the tail is missing, waits
  without `stop`, or waits twice.
- Fail-fast after a possible start: `dispatch_workflow` raises `RuntimeError` (not a rate
  limit) → `failed is True`, the ERROR line `Failed processing issue #N` is logged,
  `sleep(15)` called once after it (the hold), no further dispatch.
- `dispatch_workflow` raises `GitHubRateLimitError` after an earlier start (propagating)
  → no trailing sleep (only the inter-dispatch one).

## Docs (`jenkins.md`, "Delay between starts")

Replace "There is no delay after the last dispatch." with: after the last started build
the coordinator also waits the delay before it ends, so the next run — of either driver — sees that build after the quiet
period; this includes a dispatch that failed after it may have started a build. No wait
when no build was started.
