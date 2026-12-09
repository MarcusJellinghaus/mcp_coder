# Step 11 — Stall logger (rule U7)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_11.md`). Implement only this step with TDD: tests first, then code. Run the checks, then commit once.

## WHERE

- New: `src/mcp_coder/hub/ui/stall.py`, `tests/hub/ui/test_stall.py`
- Modify: `src/mcp_coder/hub/ui/app.py` (`run_hub`), `tests/hub/ui/test_app.py`

## WHAT

```python
STALL_LOGGER = "mcp_coder.hub.ui.stall"
WARN_SECONDS = 0.5
DEBUG_SECONDS = 0.2
SLEEP_GAP_SECONDS = 30.0
BEAT_MS = 100
POLL_SECONDS = 0.05
THREAD_NAME = "stall-watch"          # not "hub-*": never samples itself

def sample_stacks(ui_ident: int) -> str
    """Stacks of the UI thread and every ``hub-*`` thread (sys._current_frames)."""

class StallWatch:
    def __init__(self, handlers: Mapping[str, logging.Handler], *,
                 clock: Callable[[], float] = time.monotonic, ui_ident: int | None = None) -> None
    def threshold(self) -> float   # DEBUG_SECONDS if the hub_file / log_buffer handler level <= DEBUG, else WARN_SECONDS
    def beat(self) -> None         # QTimer slot (UI thread): self._last = clock()
    def check(self) -> None        # one watcher pass (thread loop; tests call it directly)
    def start(self) -> None        # QTimer(BEAT_MS) + daemon thread THREAD_NAME
    def stop(self) -> None         # stop the timer, set the stop event, join the thread
```

Handler ids: `HUB_FILE_ID`, `LOG_BUFFER_ID` from `hub/core/log_buffer.py`; read their `.level` at every `check` (runtime: the log dock / `hub.json` `log.level` control it). Not `logger.isEnabledFor(DEBUG)` (also true with `--log-level DEBUG`, console only).

## HOW

- `ui_ident` defaults to `threading.get_ident()` at construction (constructed on the UI thread in `run_hub`).
- `run_hub`: after `engine.start()` and `_apply_saved_log_level`, inside the `try` that owns the event loop: `stall = StallWatch(engine.log_handlers); stall.start()`; in that `finally` (next to `timer.stop()`): `stall.stop()`. `test_app.py` calls `run_hub` many times in one process, so no thread or timer may outlive it. Not a UI extension (`UI_EXTENSIONS` runs per test window).
- Nested event loops (modal dialogs, `QMenu.exec`) keep timers running → not flagged.
- **Known limitation: quit-time stalls are not logged.** `on_quit` runs from `aboutToQuit`, after the event loop has exited, so the heartbeat never resumes. The stall that matters there (`_cycle_runner.stop_all()` joining cycle workers) happens inside `engine.stop()`, which detaches the `hub.log` / log-dock handlers in the same call. Logging it would need a hook inside `engine.stop()` between the joins and the handler detach, which is out of scope. `stop()` therefore drops a stall still in progress, and a docstring note on `StallWatch.stop` says so.
- `sys._current_frames` is a private API: `# pylint: disable=protected-access` with a one-line reason.

## ALGORITHM

```text
check():
    now = clock(); last = self._last
    if self._start is None:
        if now - last >= threshold(): self._start = last; self._stacks = sample_stacks(ui_ident)
    elif last > self._start:                       # beat resumed
        duration = last - self._start
        if duration <= SLEEP_GAP_SECONDS:
            log(WARNING if duration >= WARN_SECONDS else DEBUG, "UI stalled %.0f ms\n%s", ms, stacks)
        self._start = None; self._stacks = ""
```

## DATA

One log record per stall on `mcp_coder.hub.ui.stall`; message: duration in ms, then one block per sampled thread (`--- <name> ---` + formatted stack; UI thread labelled `UI`).

## Tests (write first)

`tests/hub/ui/test_stall.py` (fake clock; handlers = plain `logging.Handler` objects with set levels; `caplog`):
- Beat at 0, check at 0.6 (sample taken), beat at 0.7, check → one WARNING with ~700 ms and the stacks text.
- Handler level INFO: a 0.3 s stall logs nothing; handler level DEBUG: logs a DEBUG record.
- Gap of 40 s → no record.
- `sample_stacks` includes a running thread named `hub-test-0` and the UI ident, excludes `stall-watch`.
- `start()` / `stop()` with `qtbot`: thread `stall-watch` is a daemon while running and gone after `stop()`.

`tests/hub/ui/test_app.py`: after `run_hub` returns, no thread named `stall-watch` is alive.

## Checks

Format, mypy, ruff; `markers=["hub_ui_integration"]` on `tests/hub/ui/test_stall.py tests/hub/ui/test_app.py`; full unit suite. Commit: `feat(hub/ui): stall logger for the UI thread (#1662)`.
