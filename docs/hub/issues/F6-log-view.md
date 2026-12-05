<!--
title: Hub: log view with level filter and runtime log level
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, logging]
step: F6
depends_on: [H1b]
blocks: []
-->

**Blocked by** {{H1b}} (and {{H1a}} through it). Part of epic {{EPIC}} (step F6).

## Purpose

A background tool is trusted only if it shows what it did. H1b writes `hub.log`; reading it means opening a file. After this issue the window shows the hub's recent log lines, filters them by level, copies a selection, opens the file, and changes the log level without a restart.

## Scope

- **Ring buffer** `hub/core/log_buffer.py` (no Qt): `RingBufferHandler(logging.Handler)` keeping the last 2000 records (`collections.deque`, thread-safe), each as a frozen `LogLine(time, level, logger, message)`. `subscribe(callback)` notifies on each record; the Qt side forwards through H1b's queued-signal bridge, so records from worker threads never touch widgets directly. Registered in H1a's `LOG_HANDLERS` (one line), so `build_engine` attaches it to the root logger next to H1b's rotating file handler; `execute_hub` stays one call (D-24).
- **Runtime level** `set_log_level(level)` in the same module: sets the root logger and the hub's file / buffer handler levels; the file keeps what was already written (architecture §6). Persisted in `hub.json` key `log` (`{"level": "INFO"}`, owned by this step) and applied at start.
- **View** `hub/ui/log_view.py`: dock widget registered in H1b's `DOCKS` (one line; hidden by default, H1b's View menu entry toggles it); "Set log level" as an H1a `MENU_ENTRIES` entry. No edit to `main_window.py`. `QListView` over a model of `LogLine`, auto-scroll unless the user scrolled up; level filter (minimum level combo); text filter; Copy (selection, one line per record, also Ctrl+C); "Open log file" (`hub.log` with the OS default app); "Open log folder". Level colours: WARNING yellow, ERROR red.
- Launch lines (R-83, `mcp_coder.hub.launch` from F1 / F4) need no special handling: they are ordinary records; a "launches only" quick filter on that logger name is enough.

## Requirements covered

- R-81 — recent lines, level filter, copy, Open log file.
- R-82 — log level changed at runtime.

## Out of scope

The log file and its rotation (H1b); what is logged per launch (F1, F4); Jenkins console logs (stay where they are; F2 links to them) and session launch logs (stay where they are).

## Acceptance criteria

- [ ] Records logged from worker threads appear in the view without freezing the UI; the buffer holds at most 2000.
- [ ] The level filter hides lower levels; changing it does not change what is logged.
- [ ] Changing the log level in the window changes what `hub.log` receives from then on and survives a restart.
- [ ] Copy puts the selected lines on the clipboard; Open log file and Open log folder work.
- [ ] Unit tests for `RingBufferHandler` (cap, threads, subscribe) and `set_log_level` without a display; one `hub_ui_integration` smoke test for the dock.

## Decisions

- Applied: D-95 (log file plus simple view), D-14 (`hub.json`), N-03 (buffer in `hub.core`, front-end agnostic).
- To settle in analysis: dock widget vs. tab; buffer size.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-80..R-83), docs/hub/architecture.md (§4 threads, §6 logging).
- Shim: `mcp_coder.utils.log_utils` (`setup_logging`, `OUTPUT` level name).
- Epic {{EPIC}}; depends on {{H1b}} (dock registry, bridge) and {{H1a}} (`LOG_HANDLERS`).
