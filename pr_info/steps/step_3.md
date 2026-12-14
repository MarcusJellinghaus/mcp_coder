# Step 3 — Lower the GIL switch interval at hub start

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`
> (this file) only. Write the test first, then the code, then make the
> project's checks pass. One commit for this step.

## WHERE

- `src/mcp_coder/hub/ui/app.py` (`run_hub`)
- `docs/hub/architecture.md` (rule U8 from step 2, or its own row if step 2's
  row is absent)
- Test: `tests/hub/ui/test_app.py`

## WHAT

```python
GIL_SWITCH_SECONDS = 0.0005
"""GIL switch interval while the hub runs (Python's default is 0.005).

A Qt → Python call on the UI thread waits up to one interval for the GIL
while a hub worker runs Python; measured on a contended 17-row repaint:
771 ms at the default, 466 ms at 0.5 ms (#1849).
"""
```

## HOW

- In `run_hub`, directly after `levels = _quiet_bot_loggers()` and before the
  outer `try:` whose `finally` restores the logger levels (so before
  `HubMainWindow` / `engine.start()`): save `sys.getswitchinterval()`, call
  `sys.setswitchinterval(GIL_SWITCH_SECONDS)`. Being before the `try`, the
  `finally` only runs once the interval has been set.
- Restore the saved value in that outer `finally`: `run_hub` runs several
  times in one test process, and the interval is process-wide.
- The early `return 1` (another hub holds the lock) happens before the change;
  nothing to restore there.
- Add one sentence to the `run_hub` docstring.

## ALGORITHM

```text
levels = _quiet_bot_loggers()
switch = sys.getswitchinterval()
sys.setswitchinterval(GIL_SWITCH_SECONDS)
try: ... (unchanged)
finally:
    sys.setswitchinterval(switch)
    _restore_levels(levels)
```

## DATA

No return value change.

## Tests (write first)

In `tests/hub/ui/test_app.py`, following `test_stall_watch_runs_with_the_hub_and_stops_with_it`
(`run_engine` fixture, `_quit_after`):

- During the run, `sys.getswitchinterval()` equals `GIL_SWITCH_SECONDS`
  (`pytest.approx`); after `run_hub` returns it equals the value before the call.

## Docs

Append to rule U8 in `docs/hub/architecture.md`: "`run_hub` lowers the GIL
switch interval to 0.5 ms (`GIL_SWITCH_SECONDS`) and restores it on return."
