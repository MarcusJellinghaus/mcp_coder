# Step 3 — Engine run requests

Phase 2. See `pr_info/steps/summary.md`, section "2. Engine run requests".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only (steps 1–2 are
> done): tests first, then code, then mypy, ruff and the pytest unit tests of the changed modules.
> One commit.

## Goal
The engine can run a cycle on request: a coalesced, debounced request that honours a fixed minimum
gap, holds on a `None` interval or a rate-limit pause, and is started only by `tick()`. Nothing calls
`request` yet in production code (step 4 does). The fallback timer counts from the last **timer**
run (`last_timer_run`), so requested runs never push the full fallback pass back.

## WHERE
- `src/mcp_coder/hub/core/scheduler.py`
- `src/mcp_coder/hub/core/engine_cycles.py`
- `src/mcp_coder/hub/core/cycles/base.py`
- Tests: `tests/hub/core/test_scheduler.py`, `tests/hub/core/test_engine_cycles.py`

## WHAT
```python
# scheduler.py
DEBOUNCE = timedelta(seconds=15)
"""Wait after the first change before a requested run starts."""

@dataclass
class ItemState:
    ...                                  # existing fields
    requested_at: datetime | None = None # earliest pending run request (cycles only)
    last_timer_run: datetime | None = None # start of the last timer (full) run (cycles only)

def next_due(state, interval, now) -> datetime | None
    # base = state.last_timer_run if set, else state.last_started (sources never set
    # last_timer_run, so their schedule is unchanged); None interval -> None; no base -> now.

def due(states, intervals, now, *, paused=False, github=frozenset(),
        min_gaps: Mapping[str, timedelta] | None = None) -> list[str]

# cycles/base.py
@dataclass(frozen=True)
class CycleContext:
    ...                       # existing fields
    requested: bool = False   # True: started by a request, not by the interval timer

# engine_cycles.py
class CycleRunner:
    def request(self, name: str, now: datetime) -> None
```

## HOW
- `due()`: unchanged rules for the interval timer; additionally an item with `requested_at` is due
  when the request rule holds (see ALGORITHM). `min_gaps.get(name, DEBOUNCE)` is the gap.
- `CycleRunner.start_due`: build `min_gaps = {name: getattr(cycle, "min_gap", DEBOUNCE)}` and pass it
  to `due()`. For each due cycle compute `timer = next_due(item, interval, now) <= now` (interval run)
  before starting; `requested = not timer`. `MakeContext` keeps its signature: after `make_ctx`
  returns a context, the runner uses `dataclasses.replace(ctx, requested=requested)`.
  When the run actually starts (`item.running = True`), also set `item.requested_at = None`; a timer
  run also sets `item.last_timer_run = now`, a requested run sets only `last_started`. A `None`
  context leaves `requested_at` set (request stays pending).
- `next_due` measures the fallback timer from `last_timer_run` (falling back to `last_started` when
  unset), so a stream of requested runs cannot postpone the full fallback pass (`.to_be_deleted`
  retry, orphan warnings, HOLD outcomes). The request gap keeps using `last_started` (any run).
  `tick()`'s source `next_due` calls are unaffected (sources never set `last_timer_run`).
- `CycleRunner.request(name, now)`: under the lock, for a known name set `requested_at = now` only if
  it is `None` (coalesce, keep the earliest). A request while running just stays set → one follow-up
  run after the gap.
- `cycles/base.py` docstring of `CycleContext`: one line on `requested`.

## ALGORITHM
```
# scheduler.due, per item
if running or (paused and name in github): continue
interval = intervals.get(name); if interval is None: continue
when = next_due(state, interval, now)   # from last_timer_run (else last_started)
timer_due = when is not None and when <= now
gap = (min_gaps or {}).get(name, DEBOUNCE)
req_due = state.requested_at is not None and now >= state.requested_at + DEBOUNCE \
          and (state.last_started is None or now >= state.last_started + gap)
if timer_due or req_due: names.append(name)
```

## DATA
- `ItemState.requested_at: datetime | None`.
- `ItemState.last_timer_run: datetime | None` (set by timer runs only).
- `CycleContext.requested: bool` (default `False`, so existing constructions stay valid).

## Tests (write first)
- `test_scheduler.py` (parametrized like `test_due_table`):
  - request younger than `DEBOUNCE` → not due; older → due;
  - request older than `DEBOUNCE` but `last_started` within the gap → not due; `min_gaps` override
    (e.g. 60 s) respected;
  - request with `None` interval → not due; with `paused` and a github item → not due;
  - running item with a request → not due;
  - `next_due`: `last_timer_run` set and `last_started` later → due at `last_timer_run + interval`
    (a requested run does not push the timer); only `last_started` set → unchanged rule (sources).
- `test_engine_cycles.py`:
  - `request` twice keeps the first time (coalesced);
  - requested run gets `ctx.requested is True`, a timer run `False`; when both are due the run is a
    timer run (`requested=False`) and the request is cleared;
  - `make_ctx` returning `None` keeps the request pending; a later `start_due` with a context starts it;
  - a request while the cycle runs → exactly one follow-up run after it finishes and the gap passed;
  - `min_gap` attribute on a cycle is honoured (set it on a `FakeCycle` instance);
  - a timer run sets `last_timer_run`, a requested run does not;
  - fallback not starved: with a fake clock, issue a request every gap for longer than the interval
    → a timer run (`ctx.requested is False`, i.e. the full fallback pass) still starts at
    `last_timer_run + interval`.

## Checks
mypy, ruff, pytest (unit filter) on `tests/hub/core/test_scheduler.py` and
`tests/hub/core/test_engine_cycles.py`.
