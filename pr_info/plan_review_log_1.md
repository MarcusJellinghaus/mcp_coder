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

## Round 2 — 2026-12-07

**Findings**:

`pr_info/steps/summary.md:117` — high — The plan does not account for `vulture_whitelist.py`. CI runs `vulture src tests vulture_whitelist.py --min-confidence 60`, and the repo whitelists every autouse fixture and every `@pytest.fixture(name=...)` `fixture_*` function (see `vulture_whitelist.py:679-741`). The plan adds several: the autouse `_restore_root_level` in `test_app.py` (step 3), and in `test_log_view.py` (step 4) an autouse root-level fixture plus `log_engine` and `log_dock`. `vulture_whitelist.py` is not among the allowed files, so the needed edit would trip the "write `.blocked.txt` and stop" rule, and vulture is missing from the per-step checks at `summary.md:121`. Fix: add `vulture_whitelist.py` to the Modified files table, add `run_vulture_check` to the per-step checks, and have steps 3 and 4 whitelist their new fixtures.
`pr_info/steps/step_4.md:164` — medium — The auto-scroll test cannot fail as written. The log dock is hidden by default (`default_visible=False`) and the window is never shown, so the hidden `QListView` never lays out and the scrollbar maximum stays 0. Both "stays at bottom" and "value unchanged after `scrollToTop()`" then pass whatever the code does. Fix: show the window and the dock (`window.show()`, `window.docks["log"].show()`, then `qtbot.waitExposed`) and assert `scrollBar().maximum() > 0` before the scroll assertions.
`pr_info/steps/step_4.md:167` — medium — The deleted-dock test deletes a window that `make_hub_window` registered with `qtbot.addWidget`. At teardown pytest-qt's `_close_widgets` calls `close()` / `deleteLater()` on any registered wrapper that is still alive. If a reference cycle keeps the `HubMainWindow` wrapper alive, that raises "Internal C++ object already deleted" as a teardown error. Fix: delete only the `QDockWidget` (`window.docks["log"]`) with `deleteLater()` + `sendPostedEvents(DeferredDelete)`, or build this test's window without `qtbot.addWidget`, as `test_app.py` does.

**Decisions**:

tasks

- In pr_info/steps/summary.md, add vulture_whitelist.py to the Modified files table and add run_vulture_check to the per-step checks (around line 121). In step_3.md, tell the implementer to whitelist the new autouse fixture _restore_root_level from test_app.py in vulture_whitelist.py. In step_4.md, tell them to whitelist the new autouse root-level fixture and the log_engine and log_dock fixtures from test_log_view.py. Follow the existing pattern at vulture_whitelist.py:679-741.
- In pr_info/steps/step_4.md (around line 164), change the auto-scroll test so it can actually fail. Show the window and the log dock (window.show(), window.docks["log"].show(), then qtbot.waitExposed). Then assert scrollBar().maximum() > 0, and only after that make the 'stays at bottom' and 'value unchanged after scrollToTop()' assertions.
- In pr_info/steps/step_4.md (around line 167), change the deleted-dock test so it deletes only the QDockWidget, not the window that qtbot.addWidget registered. Delete window.docks["log"] with deleteLater() and then sendPostedEvents(DeferredDelete), so pytest-qt teardown does not hit an already-deleted C++ object.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
