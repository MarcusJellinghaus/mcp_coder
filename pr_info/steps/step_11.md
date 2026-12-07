# Step 11 — `run_hub --minimized`; Quit / Ctrl+C with the window visible

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_11.md`).
Implement step 11 only: write the tests first, then the code, then run the checks
listed in the summary (incl. the `hub_ui_integration` tests) until all pass. This
step is exactly one commit.

## WHERE
- `src/mcp_coder/hub/ui/app.py` (`run_hub`)
- Tests: `tests/hub/ui/test_app.py`

## WHAT
`run_hub(options)`:
- `from . import tray` (module import, so the tests' patch of
  `tray.tray_available` applies); add `logger = logging.getLogger(__name__)`.
- After `engine.start()`: show the window unless minimized with a tray.
- Docstring: mention `--minimized` and that tray Quit / Ctrl+C go through
  `app.quit()` (the close-to-tray hook hides the window, the quit proceeds).
- Ctrl+C handler unchanged.

## ALGORITHM
```
hidden = options.minimized and tray.tray_available()
if options.minimized and not hidden:
    logger.info("No system tray: --minimized ignored, showing the window")
if not hidden:
    window.show()
```

## DATA
No new data; `hub.json` never gets a `minimized` key.

## Tests (write first)
`test_app.py` (`hub_ui_integration`, existing `run_engine` fixture; request
`fake_tray` where a tray is needed; find the tray with
`window.findChild(tray.HubTray)`):
- `--minimized` with fake tray: during the run the hub window is not visible and
  the fake tray is shown; `run_hub` returns 0 after `QApplication.quit()`;
  engine started and stopped; `hub.json` has no `minimized` text.
- `--minimized` without tray (default fixture): window visible during the run;
  `caplog` has the "No system tray" line exactly once.
- tray Quit with the window visible (close-to-tray on): timer triggers
  `hub_tray.quit_action.trigger()` → `run_hub` returns 0, engine stopped,
  `hub.json` has `window` and `table`.
- Ctrl+C with the window visible and fake tray (close-to-tray on): timer raises
  SIGINT → `run_hub` returns 0, engine stopped.
