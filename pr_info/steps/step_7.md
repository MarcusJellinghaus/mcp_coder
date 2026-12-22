# Step 7 — `TurnClock` in its own module

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` only.
> Move the pause window and timeout arithmetic of `_ask_agent_stream` into `TurnClock`
> in `_turn_clock.py`, with an injectable time source and unit tests that need no sleeps
> or threads. `_ask_agent_stream` keeps its loop and uses the clock. Register the new
> module in `.importlinter` and `docs/architecture/architecture.md`. One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_turn_clock.py` (new)
- `src/mcp_coder/llm/providers/langchain/_agent_mode.py` — `_ask_agent_stream`
- `tests/llm/providers/langchain/test_turn_clock.py` (new)
- `.importlinter`, `docs/architecture/architecture.md`

## WHAT

```python
class TurnClock:
    """Elapsed time of one agent turn, with human approval pauses deducted."""

    def __init__(
        self,
        overall: float,
        pending: Callable[[], int] | None = None,
        now: Callable[[], float] = time.monotonic,
    ) -> None: ...          # start = now(); paused = 0.0; pause_began = None; epoch = 0

    def begin_wait(self) -> None: ...          # snapshot the epoch before a queue wait
    def sync_pause(self) -> None: ...          # open/close the pause window from pending()
    def inactivity_expired(self) -> bool: ...  # after queue.Empty: sync, then True only if
                                               # no pause is open and none closed during the wait
    def overall_exceeded(self) -> bool: ...    # elapsed() > overall
    def elapsed(self) -> float: ...            # (now - start) - paused - open window
```

The clock knows nothing about queues, cancel events or error texts.

## HOW

- `_sync_pause` and `_elapsed` (the closures in `_ask_agent_stream`) move into the class
  unchanged, with their comments (pause as a timestamped window, not keepalives; real
  wall time; epoch voids the inactivity budget of an overlapped wait).
- `_ask_agent_stream` creates the clock where `start = time.monotonic()` is today —
  before the `try` and before `attach()`:
  ```python
  clock = TurnClock(
      _AGENT_OVERALL_TIMEOUT,
      approval_bridge.pending if approval_bridge is not None else None,
  )
  ```
  `_AGENT_OVERALL_TIMEOUT` stays in `_agent_mode.py` and is read at call time (tests
  patch it).
- Loop in `_ask_agent_stream` (the order is unchanged):
  ```python
  while True:
      clock.begin_wait()
      try:
          event = q.get(timeout=timeout)
      except queue.Empty as exc:
          if not clock.inactivity_expired():
              continue
          cancel.set()
          raise TimeoutError(<unchanged inactivity text>) from exc
      clock.sync_pause()           # after each read, before the yield
      if event is None:
          break                    # sentinel before the overall timeout
      if clock.overall_exceeded():
          cancel.set()
          raise TimeoutError(<unchanged overall text, uses _AGENT_OVERALL_TIMEOUT>)
      yield event
  ```
- `.importlinter`: add `mcp_coder.llm.providers.langchain._turn_clock` to the
  `langchain_model_layer` `forbidden_modules`. Architecture doc: add `_turn_clock` to
  the glue list.
- `_agent_mode.py` no longer needs `import time`.
- C901: remove the `noqa` on `_ask_agent_stream` and check it. If it is at 15 or below,
  it stays removed; otherwise put it back (step 8 removes it).

## ALGORITHM (sync_pause / inactivity_expired)

```
sync_pause: waiting = pending is not None and pending() > 0; t = now()
  waiting and no window      -> pause_began = t
  not waiting and window     -> paused += t - pause_began; pause_began = None; epoch += 1
inactivity_expired: sync_pause()
  return pause_began is None and epoch == epoch_at_wait_start
```

## DATA

`bool` and `float` results only.

## TESTS

- `tests/llm/providers/langchain/test_turn_clock.py` (new), with a list-driven fake
  `now` and a settable `pending` counter:
  - no pending → `elapsed()` follows `now`; `inactivity_expired()` True
  - a pause open during the wait → `inactivity_expired()` False
  - a pause that opened and closed inside one wait → `inactivity_expired()` False; the
    next pause-free wait → True
  - pause time is deducted from `elapsed()`, both closed and still open windows
  - `overall_exceeded()` flips only after the unpaused time passes `overall`
  - `pending=None` never pauses
- Existing tests stay unchanged and must pass: `test_langchain_agent_timeout.py`,
  `test_langchain_streaming_agent.py`, `test_approval_stream_bridge.py` and the other
  `test_approval_*` files.
- Slow or integration tests: none.

## Done when

`_ask_agent_stream` holds no time arithmetic, and the clock tests run without sleeps or
threads.
