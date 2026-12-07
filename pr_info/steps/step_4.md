# Step 4 — Log dock `hub/ui/log_view.py` + `DOCKS` registration

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only. Steps 1–3 are done.
> TDD: write `tests/hub/ui/test_log_view.py` first, then `src/mcp_coder/hub/ui/log_view.py` and the one `DOCKS` line in `src/mcp_coder/hub/ui/extensions/__init__.py`.
> Do not edit `main_window.py`, `ui_registry.py`, `engine.py` or `tests/hub/conftest.py`. If any of them seems needed, write one line to `pr_info/.blocked.txt` and stop.
> If the `hub_ui_integration` run reports `test_log_view.py` as skipped because PySide6 or pytest-qt is missing, write one line to `pr_info/.blocked.txt` and stop.
> Run the checks listed in the summary, including `markers=["hub_ui_integration"]`; all existing window tests must still pass with the real dock registered. Then commit with message
> `feat(hub): add log dock with level filter, copy and runtime log level (#1579)`.

## WHERE

- New: `src/mcp_coder/hub/ui/log_view.py`.
  - It imports `..core.log_buffer`, `.base.HubEngineLike`, `.adapter.QtSnapshotBridge` and `.desktop.open_path`.
  - `HubMainWindow` is imported only under `TYPE_CHECKING`.
  - It never imports `extensions`.
- `src/mcp_coder/hub/ui/extensions/__init__.py`: import `make_log_dock` and register it:
  `DOCKS: list[DockSpec] = [DockSpec("log", "Log", 10, make_log_dock, default_visible=False)]`.
- New: `tests/hub/ui/test_log_view.py`, marked `hub_ui_integration`, with module-level `importorskip` as in the other UI tests. Fixtures live in this module.
- `vulture_whitelist.py`: whitelist the new fixtures from `test_log_view.py` — the autouse root-level fixture and the `log_engine` and `log_dock` fixtures (their `fixture_*` function names when registered with `@pytest.fixture(name=...)`), with a comment line naming the file, following the pattern at `vulture_whitelist.py:679-741`.

## WHAT

```python
LAUNCH_LOGGERS = frozenset({"mcp_coder.hub.launch", "mcp_coder.hub.bot"})

def format_line(line: LogLine) -> str:
    """'HH:MM:SS LEVEL logger: message' — one line, used for display and Copy."""

class LogListModel(QAbstractListModel):
    def rowCount(self, parent=QModelIndex()) -> int
    def data(self, index, role=Qt.ItemDataRole.DisplayRole) -> object
        # Display: format_line; Foreground: WARNING darkYellow, >=ERROR red; ToolTip: exc_text
    def line(self, row: int) -> LogLine
    def reset_lines(self, lines: list[LogLine]) -> None      # beginResetModel/endResetModel
    def append_lines(self, lines: list[LogLine]) -> None     # beginInsertRows at the end
    def drop_before(self, seq: int) -> None                  # beginRemoveRows(0, n-1) for leading rows with seq < seq

class _DrainGate:
    """Qt-free: pending/closed flags under one lock; the buffer's subscriber."""
    def __init__(self, buffer: RingBufferHandler, wake: Callable[[], None]) -> None
    def on_new_lines(self) -> None   # subscriber, called from emit on any thread
    def take(self) -> bool           # UI thread: clear pending; False once closed
    def close(self, *_args: object) -> None  # set closed, unsubscribe; idempotent; `destroyed` passes the object

class LogDock(QWidget):
    def __init__(self, engine: HubEngineLike, bridge: QtSnapshotBridge, parent: QWidget | None = None) -> None
    # public attrs for tests: model, view, level_combo, min_level_combo, text_filter,
    # launches_only, copy_action, open_file_action, open_folder_action
    def drain(self) -> None
    def copy_selection(self) -> None
    def open_log_file(self) -> None
    def open_log_folder(self) -> None

def make_log_dock(window: HubMainWindow, bridge: QtSnapshotBridge) -> QWidget:
    return LogDock(window.engine, bridge, window)
```

## HOW

- **Handlers:**
  - `buffer = handlers.get(LOG_BUFFER_ID)` counts only if it is a `RingBufferHandler`;
  - `file = handlers.get(HUB_FILE_ID)` counts only if it is a `logging.FileHandler`.
- **Enabled state:**
  - the level combo is enabled only when both handlers are present;
  - the open actions are enabled only when `file` is present.
  - With `FakeEngine` (`log_handlers == {}`) the dock is empty and these controls are disabled.
- **Layout:** a `QVBoxLayout` holding a `QToolBar` and a `QListView`.
  - Toolbar: level combo, minimum-level combo, text filter (`QLineEdit`), "Launches only" (`QCheckBox`), then `copy_action`, `open_file_action`, `open_folder_action`.
  - The view uses `ExtendedSelection` and `setUniformItemSizes(True)`.
- **Level combo:**
  - items come from `LOG_LEVELS`;
  - the start value is `engine.settings.get("log.level")` if `parse_log_level` accepts it, else `"INFO"`;
  - fill the combo with `addItems` and set the start value with `setCurrentText` **before** connecting `currentTextChanged` (blocking signals while setting it is also fine). Building the dock therefore never calls `set_log_level` or `settings.update("log.level")` — in `run_hub` the window is built before `engine.start()`, which saves the pre-hub root level;
  - on `currentTextChanged(name)`, call `set_log_level(engine.log_handlers, parse_log_level(name))` and then `engine.settings.update("log.level", lambda _: name, notify=False)`.
- **Minimum-level combo:** items from `LOG_LEVELS`, default `"DEBUG"`. It changes only the view filter, never the handler levels.
- **Filter:**
  ```
  line.level >= min_level
  and (not launches_only or line.logger in LAUNCH_LOGGERS)
  and text.casefold() in format_line(line).casefold()
  ```
  Any filter change calls `model.reset_lines([l for l in self._lines if matches(l)])`.
- **Copy:**
  - `copy_action` uses `QKeySequence.StandardKey.Copy` with `Qt.ShortcutContext.WidgetWithChildrenShortcut`, and is added to the dock (`self.addAction`) and to the toolbar;
  - `copy_selection` takes the selected rows in row order and puts `"\n".join(format_line(...))` on `QApplication.clipboard()`.
- **Open actions:**
  - `path = Path(file.baseFilename)`;
  - Open log file opens `path` if it exists, else `path.parent`; Open log folder opens `path.parent`;
  - call through the module-level name `open_path`, so tests can monkeypatch `log_view.open_path`;
  - on `False`, log `logger.warning("Could not open %s", target)`. This runs on the UI thread, not in `emit`, so logging here is fine.
- **Subscription:**
  - create `self._gate = _DrainGate(buffer, lambda: bridge.invoke.emit(self.drain))` and call `buffer.subscribe(self._gate.on_new_lines)`;
  - call `self.drain()` once, so lines logged before the dock existed show up;
  - `self.destroyed.connect(self._gate.close)`;
  - `QApplication.instance().aboutToQuit.connect(self._on_quit)`, where `_on_quit` calls `self._gate.close()`. The receiver is the dock, so Qt drops this connection when the dock dies; the `QApplication` is shared across tests.

## ALGORITHM

`_DrainGate`:
```
on_new_lines: with lock: wake = not pending and not closed; pending = pending or wake
              if wake: self._wake()            # one bridge invoke per burst
take:         with lock: pending = False; return not closed
close:        with lock: closed = True
              buffer.unsubscribe(on_new_lines)   # after releasing the gate lock, never under it
```

`close` sets `closed` under the gate lock, releases it, and only then calls `buffer.unsubscribe`. Why: `on_new_lines` runs inside `emit` with the handler lock held and then takes the gate lock, so calling `unsubscribe` (handler lock) under the gate lock would deadlock.

`LogDock.drain` (UI thread):
```
if not self._gate.take(): return
new = buffer.snapshot_since(self._last_seq);  if not new: return
self._last_seq = new[-1].seq;  self._lines.extend(new)      # deque(maxlen=2000) trims; covers seq gaps
sb = view.verticalScrollBar(); at_bottom = sb.value() == sb.maximum()
model.drop_before(self._lines[0].seq); model.append_lines([l for l in new if matches(l)])
if at_bottom: view.scrollToBottom()
```

## DATA

- `self._lines: deque[LogLine]` with `maxlen=2000`, and `self._last_seq: int = 0`.
- `LogListModel._rows: list[LogLine]` holds the filtered lines, in `seq` order.

## Tests (`tests/hub/ui/test_log_view.py`)

Fixtures:
- autouse: save and restore `logging.getLogger().level`.
- `log_engine(tmp_path)`:
  - a `FakeEngine(settings_path=tmp_path / "hub.json")` whose `log_handlers` are `{"hub_file": logging.FileHandler(tmp_path / "logs" / "hub.log", delay=True), "log_buffer": RingBufferHandler()}`;
  - `(tmp_path / "logs").mkdir()`;
  - close both handlers at teardown.
- `log_dock(make_hub_window, log_engine)`: `window.docks["log"].widget()`.

Feed records with `buffer.handle(logging.makeLogRecord({...}))`. Never attach the buffer to the root logger.

1. **Registration:** `DOCKS` contains `"log"` with `default_visible=False`, and `window.docks["log"].isHidden()` is true. Persistence across a restart is already covered for any `DockSpec` by `test_persistence.py`.
2. **Worker thread:** a record handled in a `threading.Thread` appears; use `qtbot.waitUntil(lambda: dock.model.rowCount() == 1)`.
   - **Drain on the UI thread** (`emit` never touches widgets): wrap `dock.model.append_lines` (or `dock.drain`) with `monkeypatch` to record `threading.current_thread()`; after the worker-thread record appears, every recorded thread is `threading.main_thread()`.
3. **One invoke per burst:**
   - connect a counting plain function to `window.bridge.invoke`;
   - handle 100 records on the test thread without processing events;
   - the counter is 1;
   - after `qtbot.waitUntil`, the model has 100 rows.
4. **Cap:** after 2050 records, the model has 2000 rows and the first row's seq is 51.
5. **Minimum level:** set to WARNING, an INFO row is hidden and a WARNING row stays. `log_engine.log_handlers["log_buffer"].level` is unchanged.
6. **Text filter and Launches only:** with records from `mcp_coder.hub.launch`, `mcp_coder.hub.bot` and `mcp_coder.other`, Launches only shows the first two.
7. **Colours and tooltip:** the WARNING and ERROR foregrounds differ from the default. A record with `exc_info` has a tooltip containing the exception type.
8. **Copy:** select rows 0 and 2, trigger `copy_action`; the clipboard text is two lines equal to `format_line` of those rows.
9. **Open actions:** monkeypatch `log_view.open_path` with a recorder that returns `True`.
   - Open log file opens the folder while `hub.log` is missing, and the file once it exists;
   - Open log folder opens the folder.
10. **Level combo:**
    - setting it to WARNING sets both handler levels to WARNING;
    - `log_engine.settings.get("log.level") == "WARNING"`;
    - `json.loads(hub.json)["log"]["level"] == "WARNING"`.
10a. **Building the dock changes nothing:** save `log.level` as `"WARNING"`, note the root level, monkeypatch `log_view.set_log_level` with a recorder and wrap `log_engine.settings.update` to record its paths. Building the window (and dock):
    - leaves `logging.getLogger().level` unchanged and the level combo showing `"WARNING"`;
    - never calls `set_log_level`;
    - never writes `hub.json` for the dock: no `settings.update` call with path `"log.level"`, and `json.loads(hub.json)["log"]["level"] == "WARNING"`.
    (Window-state writes by `HubMainWindow` itself are not part of this check.)
11. **Missing handlers:** with the default `hub_window` (`FakeEngine.log_handlers == {}`), the dock exists, the level combo and both open actions are disabled, and the model is empty.
12. **Auto-scroll:**
    - the dock is hidden by default, so first show the window and the dock: `window.show()`, `window.docks["log"].show()`, then `qtbot.waitExposed(window)`;
    - set the view height small and add enough rows, then assert `dock.view.verticalScrollBar().maximum() > 0`;
    - only then: at the bottom, new rows keep the view at the bottom; after `scrollToTop()`, new rows leave the scrollbar value unchanged.
13. **Deleted dock:**
    - handle a record so a drain is queued;
    - delete only the `QDockWidget` `window.docks["log"]`, not the window `qtbot.addWidget` registered: `deleteLater()` + `QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)`. This keeps pytest-qt's teardown from calling `close()` on an already-deleted C++ object;
    - process events with `qtbot.wait(50)`;
    - no exception is raised, and handling another record does not call the closed gate's wake.
