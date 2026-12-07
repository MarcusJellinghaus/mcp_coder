# Summary — Hub: log view with level filter and runtime log level (#1579, epic #1561 step F6)

## Goal

The hub window shows its recent log lines in a dock. The user can filter them by level, text and "launches only", copy a selection, open `hub.log` or its folder, and change the log level at runtime. The level is saved as `log.level` in `hub.json` and applied again at the next start.

Covers R-81 (recent lines, level filter, copy, Open log file) and R-82 (log level changed at runtime).

## Architectural / design changes

### Qt-free ring buffer in `hub.core` (N-03, front-end agnostic)

New module `hub/core/log_buffer.py`:

- `LogLine(seq, time, level, logger, message, exc_text)`: a frozen dataclass.
  - `seq` is a monotonic sequence number.
  - `exc_text` holds the formatted exception text, or `None`.
- `RingBufferHandler(logging.Handler)` keeps the last 2000 lines in a `deque(maxlen=2000)`.
  - `snapshot_since(seq)` returns the newer lines. It copies the deque with `list(deque)` under the handler lock.
  - `subscribe(cb)` / `unsubscribe(cb)` register a "new lines pending" callback, not a per-record payload.
  - `emit` calls each subscriber inside `try/except`, so a failing subscriber never breaks logging.
- `parse_log_level(value) -> int | None` accepts exactly `DEBUG`, `INFO`, `WARNING` or `ERROR`. Anything else (`"OUTPUT"`, a non-string, a lower-case name) returns `None`.
- `set_log_level(handlers, level)` is the level rule:
  - it sets the levels of the `"hub_file"` and `"log_buffer"` handlers to `level`;
  - it sets the root logger level to `min(level, console level)`;
  - the console level is the lowest level among root handlers that are not in `handlers`, or `level` when there is none.

  Levels are set on the handlers because loggers with an explicit level ignore the root level. F4 pins four loggers at WARNING.

### Handler registration and start level

- `hub/core/log_handlers.py` gets a second `LogHandlerSpec`, `"log_buffer"` (order 20), placed after `"hub_file"` (order 10).
- Each factory sets its own handler's level from `settings.get("log.level")`, falling back to INFO without a warning. A factory never calls `set_log_level`: `build_engine` runs in many tests without `start()`.
- Imports go one way only: `log_handlers.py` imports `log_buffer.py`. The handler ids `HUB_FILE_ID` and `LOG_BUFFER_ID` therefore live in `log_buffer.py`.
- Lifecycle (unchanged, already in `HubEngine`):
  - `build_engine` builds the handlers;
  - `start()` attaches them to the root logger;
  - `stop()` detaches and closes them and restores the root level from before the hub started.
- `engine.py` is not touched.

### Saved level

- `settings.DEFAULTS` gains `"log": {"level": "INFO"}`.
- `run_hub` (`hub/ui/app.py`) applies the saved level right after `engine.start()`, via `set_log_level(engine.log_handlers, level)`. An invalid saved value means INFO plus exactly one warning; `run_hub` is the only place that warns.
- The saved `log.level` always wins for `hub.log` and the buffer. `--log-level` affects the console only, so `main.py` and `HubOptions` do not change.

### Log dock (Qt)

New module `hub/ui/log_view.py`, registered with one line in `DOCKS` (`hub/ui/extensions/__init__.py`): `id="log"`, hidden by default. H1b already provides the View menu toggle and the saved dock state (matched by `objectName`). `main_window.py` and `MENU_ENTRIES` do not change.

- `LogListModel(QAbstractListModel)` holds the filtered `LogLine`s.
  - Display text comes from `format_line`.
  - Foreground colour: WARNING dark yellow, ERROR red.
  - The tooltip shows `exc_text`.
  - A filter change resets the model. Otherwise rows are appended, and rows older than the dock's 2000-line window are dropped from the front.
- `LogDock(QWidget)` contains:
  - a toolbar with the level combo, the minimum-level combo (view only), a text filter, a "Launches only" checkbox (`mcp_coder.hub.launch`, `mcp_coder.hub.bot`), Copy (Ctrl+C, scoped to the dock), "Open log file" and "Open log folder";
  - a `QListView` that auto-scrolls unless the user has scrolled up.
- Missing `"log_buffer"` / `"hub_file"` handlers disable the level combo and the open actions. This is the case for the `FakeEngine` in the existing window tests.
- **Batching:**
  - A small Qt-free `_DrainGate` subscribes to the buffer.
  - Its callback sets a pending flag under its own lock. Only when the flag was clear does it call `bridge.invoke.emit(dock.drain)`, once.
  - `drain` runs on the UI thread. It clears the flag, pulls `snapshot_since(last_seq)` and appends.
  - A sequence gap needs no special case: the dock's own `deque(maxlen=2000)` trims, and the model drops rows older than the deque's first line.
- **Unsubscribe:**
  - `destroyed` is connected to `gate.close`, a plain Python object.
  - `QApplication.aboutToQuit` is connected to a dock method, so Qt drops that connection when the dock dies (the dock acts as context object).
  - A drain still queued after `close` returns at once.
- Open log file calls H1b's `open_path()` on the `"hub_file"` handler's `baseFilename`. If `hub.log` doesn't exist yet (`delay=True`), it opens the folder instead.

### Docs

- `docs/hub/architecture.md`:
  - §3 table: F6 is not a menu-entry user; `start()`, not `build_engine`, attaches the handlers.
  - §6: the level rule, the saved level vs `--log-level`, and F4's pinned loggers.
- `docs/hub/data-inventory/hub-memory-and-settings.md`, row `log.level`: the level is set from the dock combo; the `--log-level` precedence is now decided.

## Files

### Created

| Path | Purpose |
|---|---|
| `src/mcp_coder/hub/core/log_buffer.py` | `LogLine`, `RingBufferHandler`, `parse_log_level`, `set_log_level`, handler ids, `LOG_LEVELS` |
| `src/mcp_coder/hub/ui/log_view.py` | `format_line`, `LogListModel`, `_DrainGate`, `LogDock`, `make_log_dock` |
| `tests/hub/core/test_log_buffer.py` | Unit tests for the buffer, `parse_log_level` and `set_log_level` (no display) |
| `tests/hub/ui/test_log_view.py` | `hub_ui_integration` tests for the dock |

### Modified

| Path | Change |
|---|---|
| `src/mcp_coder/hub/core/log_handlers.py` | `"log_buffer"` spec; both factories set their start level from `log.level` |
| `src/mcp_coder/hub/core/settings.py` | `DEFAULTS["log"] = {"level": "INFO"}` |
| `src/mcp_coder/hub/ui/app.py` | Apply the saved level after `engine.start()` (one warning if invalid) |
| `src/mcp_coder/hub/ui/extensions/__init__.py` | One `DOCKS` entry |
| `tests/hub/core/test_log_file.py` | Factory start-level tests, `"log_buffer"` in `build_engine` |
| `tests/hub/core/test_settings.py` | `log.level` default |
| `tests/hub/ui/test_app.py` | Root-level restore fixture; saved / invalid level tests |
| `vulture_whitelist.py` | The new test fixtures (steps 3 and 4), following the pattern at `vulture_whitelist.py:679-741` |
| `docs/hub/architecture.md` | §3 table rows, §6 |
| `docs/hub/data-inventory/hub-memory-and-settings.md` | `log.level` row |

### Not touched

`hub/core/engine.py`, `hub/ui/main_window.py`, `hub/core/ui_registry.py`, `tests/hub/conftest.py`, `cli/main.py`, `HubOptions`, `pyproject.toml` (no new dependency).

## Steps

1. `log_buffer.py` with its unit tests.
2. Handler registration, factory start level, `log.level` default.
3. `run_hub` applies the saved level.
4. The log dock (`log_view.py` + `DOCKS` line) with its `hub_ui_integration` tests.
5. Docs.

## Rules for every step

- Edits outside the files listed above are not allowed. If a step needs one, write one line to `pr_info/.blocked.txt` and stop.
- Logging is global state. Tests restore the root and handler levels they change, and detach any handler they attach.
- Subscribers never log; `emit` never touches widgets.
- Checks after each step:
  - `mcp__mcp-tools-py__run_format_code`, `run_pylint_check`, `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check` and `run_vulture_check` (CI runs vulture at `--min-confidence 60`);
  - the fast pytest run from `CLAUDE.md`;
  - for steps 3–4, also `run_pytest_check(extra_args=["-n", "auto"], markers=["hub_ui_integration"])`.
