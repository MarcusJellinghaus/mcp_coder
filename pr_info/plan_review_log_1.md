# review-plan review log 1

## Round 1 — 2026-12-07

**Findings**:

`pr_info/steps/step_4.md:73` — high — The plan doesn't say to fill the level combo and set its start value before connecting `currentTextChanged`. If the signal is connected first, `addItems` / `setCurrentText` fire it while the dock is being built. In `run_hub` the window is built before `engine.start()`, so `set_log_level` and `settings.update("log.level")` would run before start. `start()` would then save an already-changed root level as the pre-hub level, and `stop()` would restore that wrong level. Every existing window test would also change the global root level and write `hub.json`. Fix: set the start value first, then connect (or block signals while setting it), and add a test that building the dock leaves the root level and `log.level` unchanged.
`pr_info/steps/step_4.md:104` — high — `_DrainGate.close` reads as calling `buffer.unsubscribe` while it holds the gate lock. `on_new_lines` runs inside `emit` with the handler lock held and then takes the gate lock. This is a lock-order inversion: a worker thread logging while the UI thread closes the dock can deadlock. Fix: set `closed` under the gate lock, release it, then call `unsubscribe`.
`pr_info/steps/step_4.md:135` — medium — The acceptance criterion "emit never touches widgets and the drain runs on the UI thread" has no test that checks it. The worker-thread test only checks that the row appears. Fix: record `threading.current_thread()` inside `drain` (or a wrapped model append) and assert it is the main thread.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 73), say that the level combo is filled with addItems and given its start value with setCurrentText before currentTextChanged is connected. Blocking signals while setting it is also fine. Then building the dock does not call set_log_level or settings.update("log.level"). Add a test to the step's test list: building the dock leaves the root logger level and the persisted log.level setting unchanged, and hub.json is not written.
- In pr_info/steps/step_4.md (around line 104), say that _DrainGate.close sets `closed` while it holds the gate lock, releases the lock, and only then calls buffer.unsubscribe. It must never call unsubscribe while holding the gate lock. Add a one-line note on why: on_new_lines runs inside emit with the handler lock held and then takes the gate lock, so calling unsubscribe under the gate lock would deadlock.
- In pr_info/steps/step_4.md (around line 135), add a test for the criterion that emit never touches widgets and the drain runs on the UI thread. The test logs from a worker thread, records threading.current_thread() inside drain (or a wrapped model append), and asserts that it is the main thread.

**Changes**:

applied
applied
applied
applied
