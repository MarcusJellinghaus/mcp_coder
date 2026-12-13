# Step 5 — Optional `wake_at()` for sources in the scheduler

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 6) and this file. Implement
> step 5 only, test first, then make all project checks pass. One commit. No
> source has `wake_at()` yet; step 6 adds it to `PrHealthSource`.

## WHERE

- `src/mcp_coder/hub/core/scheduler.py`
- `src/mcp_coder/hub/core/engine_cycles.py`
- `src/mcp_coder/hub/core/engine_sources.py`
- `tests/hub/core/test_scheduler.py`
- `tests/hub/core/test_engine_sources_wake.py` (new; see
  `tests/hub/core/test_engine_sources.py` / `test_engine_policy.py` for fakes)

## WHAT

```python
# scheduler.py
def wake_time(item: object) -> datetime | None:
    """Return the item's optional ``wake_at()`` time; ``None`` without one."""

# engine_sources.py
class SourceRunner:
    def due_locked(self, intervals, now, *, paused) -> list[str]:  # now passes wakes=
```

## HOW

- Move `engine_cycles._wake_at` into `scheduler.wake_time` (same `getattr`
  body); `CycleRunner.start_due` uses `wake_time`.
- `due_locked` builds `wakes` for every source in `self._sources` whose
  current interval is not `None` and not longer than `source.interval`
  (budget stretch above 1 → wake ignored), and calls
  `due(..., wakes=wakes)`. Default `min_gaps` (`DEBOUNCE`) applies.
- `wake_at()` is called from the tick thread: sources must return a stored
  attribute (documented in the `wake_time` docstring); no `FactSource`
  protocol change.

## ALGORITHM

```
wakes = {}
for name, source in sources:
    interval = intervals.get(name)
    if interval is not None and interval <= source.interval:
        wakes[name] = wake_time(source)
return due(items, intervals, now, paused=paused, github=github, wakes=wakes)
```

## DATA

`due_locked` returns the due source names as before, now including sources
whose wake time has been reached.

## Tests (write first)

- `test_scheduler.py`: `wake_time` returns the value of `wake_at()`, `None`
  for an object without it.
- `test_engine_sources_wake.py` (injected clock, fake sources):
  - a source with `wake_at()` ≤ now and `last_started` ≥ `DEBOUNCE` ago is due
    before its interval elapsed;
  - wake in the future, or within `DEBOUNCE` of the last start → not due;
  - stretched interval (policy returns 2× interval) or paused → wake ignored;
  - a source without `wake_at` behaves as before.
- Existing cycle wake tests keep passing.
