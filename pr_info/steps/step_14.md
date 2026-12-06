# Step 14 — `run_hub` wiring: window, Ctrl+C, `aboutToQuit`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_14.md`. Implement step 14
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Modify `src/mcp_coder/hub/ui/app.py`
- Modify `tests/hub/ui/test_app.py`

## WHAT

```python
SIGINT_POLL_MS = 200

def run_hub(options: HubOptions) -> int
```

## HOW

- `run_hub` replaces step 1's placeholder window and callback:
  `bridge = QtSnapshotBridge()` (created on the UI thread),
  `engine = build_engine(options, bridge.on_snapshot)`,
  `window = HubMainWindow(engine, bridge, options)`.
- Shutdown: one `on_quit` slot connected to `app.aboutToQuit`: `window.save_state()`
  then `engine.stop()`. Covers quitting while the window is hidden (no close event).
- Ctrl+C: `signal.signal(SIGINT, lambda *_: app.quit())` plus a `QTimer` firing every
  `SIGINT_POLL_MS` with an empty slot, so the interpreter regains control from the
  Qt loop and runs the Python handler.
- `finally`: restore the previous SIGINT handler, stop the timer, disconnect `on_quit`
  (the test `QApplication` is shared across tests).
- Order: engine built → window built → `engine.start()` → `window.show()` → `app.exec()`.

## ALGORITHM

```
app = QApplication.instance() or QApplication(sys.argv[:1])
bridge = QtSnapshotBridge(); engine = build_engine(options, bridge.on_snapshot)
window = HubMainWindow(engine, bridge, options)
app.aboutToQuit.connect(on_quit); previous = signal.signal(SIGINT, quit_handler); timer.start(SIGINT_POLL_MS)
try: engine.start(); window.show(); return app.exec()
finally: signal.signal(SIGINT, previous); timer.stop(); app.aboutToQuit.disconnect(on_quit)
```

## DATA

- Returns `app.exec()`'s exit code (0 on a normal quit).

## Tests (write first, `hub_ui_integration`)

Patch `mcp_coder.hub.ui.app.build_engine` to return a `FakeEngine(settings_path=tmp_path
/ "hub.json")` that records `on_snapshot` (replace step 1's local stub):
- Ctrl+C: `QTimer.singleShot(100, lambda: signal.raise_signal(signal.SIGINT))` →
  `run_hub(HubOptions()) == 0`, `engine.started` and `engine.stopped` True; the
  previous SIGINT handler is restored afterwards.
- Quit while hidden: `QTimer.singleShot(100, ...)` hides the window then calls
  `QApplication.quit()` → `hub.json` contains `window` and `table`, engine stopped.
- A snapshot sent through the engine's `on_snapshot` callback from a worker thread
  renders in the window before quitting.
